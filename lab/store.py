"""Database and domain service for a research-only laboratory prototype."""
from __future__ import annotations
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import math
import os
import re
import sqlite3
from urllib.parse import urlsplit
from uuid import uuid4

SAMPLE_STATES = {"received": {"processing", "archived"}, "processing": {"analyzed", "archived"},
                 "analyzed": {"archived"}, "archived": set()}
ASSAY_STATES = {"pending": {"running", "failed"}, "running": {"completed", "failed"},
                "completed": set(), "failed": set()}
SAMPLE_TYPES = {"DNA", "RNA", "Tissue", "Cell culture", "Serum", "Other"}
METHODS = {"qPCR", "RNA-seq", "ELISA", "Western blot", "SDS-PAGE", "Other"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS samples (
 id TEXT PRIMARY KEY, code TEXT NOT NULL UNIQUE, sample_type TEXT NOT NULL,
 project TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('received','processing','analyzed','archived')),
 notes TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS assays (
 id TEXT PRIMARY KEY, sample_id TEXT NOT NULL REFERENCES samples(id), method TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('pending','running','completed','failed')),
 notes TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS analysis_runs (
 id TEXT PRIMARY KEY, dataset TEXT NOT NULL, fingerprint TEXT NOT NULL UNIQUE,
 summary_json TEXT NOT NULL, source_url TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
 id TEXT PRIMARY KEY, event TEXT NOT NULL, entity_id TEXT NOT NULL,
 detail TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_assays_sample_status ON assays(sample_id, status);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_log(created_at);
"""

class LabError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status

def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")

def uid():
    return uuid4().hex

def required(value, label, max_len=120):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > max_len:
        raise LabError(f"{label} is required (max {max_len} characters).")
    return value.strip()

def note(value):
    if not isinstance(value, str) or len(value) > 500:
        raise LabError("Notes must be text of at most 500 characters.")
    return value.strip()

def validate_summary(data):
    if not isinstance(data, dict) or type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise LabError("Unsupported RNA-seq summary schema.")
    out = {k: required(data.get(k), k, 200) for k in ("dataset", "design", "contrast", "scope")}
    out["schema_version"] = 1
    for k in ("samples", "genes_input", "genes_retained", "genes_adjusted", "hits_up", "hits_down"):
        x = data.get(k)
        if type(x) is not int or not 0 <= x <= 2**53 - 1:
            raise LabError(f"{k} must be a nonnegative safe integer.")
        out[k] = x
    if not (out["samples"] > 0 and out["genes_input"] >= out["genes_retained"] >= out["genes_adjusted"] >= out["hits_up"] + out["hits_down"]):
        raise LabError("Gene and sample counts are inconsistent.")
    for k in ("fdr_threshold", "abs_lfc_threshold"):
        x = data.get(k)
        if type(x) not in (float, int) or not 0 < x <= 1000 or not math.isfinite(x):
            raise LabError(f"Invalid {k}.")
        out[k] = float(x)
    if out["fdr_threshold"] > 1:
        raise LabError("FDR threshold must be <= 1.")
    return out

class Store:
    def __init__(self, database=None):
        self.database = str(database or os.getenv("DATABASE_URL", "labflow.sqlite3"))
        self.postgres = self.database.startswith(("postgresql://", "postgres://"))

    @contextmanager
    def connection(self):
        if self.postgres:
            import psycopg
            from psycopg.rows import dict_row
            con = psycopg.connect(self.database, row_factory=dict_row)
        else:
            con = sqlite3.connect(self.database, timeout=10)
            con.row_factory = sqlite3.Row
            con.execute("PRAGMA foreign_keys = ON")
            con.execute("PRAGMA busy_timeout = 10000")
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def sql(self, con, query, params=()):
        return con.execute(query.replace("?", "%s") if self.postgres else query, params)

    def init(self):
        with self.connection() as con:
            for statement in SCHEMA.split(";"):
                if statement.strip():
                    self.sql(con, statement)

    def audit(self, con, event, entity_id, detail):
        self.sql(con, "INSERT INTO audit_log VALUES (?,?,?,?,?)", (uid(), event, entity_id, detail, now()))

    def list_samples(self):
        with self.connection() as con:
            return [dict(x) for x in self.sql(con, "SELECT * FROM samples ORDER BY created_at DESC").fetchall()]

    def create_sample(self, data):
        code = required(data.get("code"), "Sample code", 32).upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{1,31}", code):
            raise LabError("Use a 2–32 character research sample code.")
        kind = data.get("sample_type")
        if not isinstance(kind, str) or kind not in SAMPLE_TYPES:
            raise LabError("Unknown sample type.")
        project = required(data.get("project"), "Project")
        notes = note(data.get("notes", ""))
        record = dict(id=uid(), code=code, sample_type=kind, project=project,
                      status="received", notes=notes, created_at=now())
        with self.connection() as con:
            result = self.sql(con, "INSERT INTO samples VALUES (?,?,?,?,?,?,?) ON CONFLICT (code) DO NOTHING", tuple(record.values()))
            if result.rowcount != 1:
                raise LabError("Sample code already exists.", 409)
            self.audit(con, "sample.created", record["id"], code)
        return record

    def transition(self, table, ident, target, transitions):
        if not isinstance(target, str) or target not in transitions:
            raise LabError("Unknown target status.")
        with self.connection() as con:
            if not self.postgres:
                self.sql(con, "BEGIN IMMEDIATE")
            if table == "assays":
                link = self.sql(con, "SELECT sample_id FROM assays WHERE id=?", (ident,)).fetchone()
                if not link:
                    raise LabError("Record not found.", 404)
                parent = self.sql(con, "SELECT status FROM samples WHERE id=?" + (" FOR UPDATE" if self.postgres else ""), (link["sample_id"],)).fetchone()
                if target == "running" and parent["status"] != "processing":
                    raise LabError("Move the sample to processing before starting an assay.", 409)
            row = self.sql(con, f"SELECT * FROM {table} WHERE id=?" + (" FOR UPDATE" if self.postgres else ""), (ident,)).fetchone()
            if not row:
                raise LabError("Record not found.", 404)
            old = row["status"]
            if target not in transitions[old]:
                raise LabError(f"Cannot change {old} to {target}.", 409)
            if table == "samples" and target in ("archived", "analyzed"):
                active = self.sql(con, "SELECT COUNT(*) AS n FROM assays WHERE sample_id=? AND status IN ('pending','running')", (ident,)).fetchone()["n"]
                if active:
                    raise LabError("Complete or fail active assays first.", 409)
                if target == "analyzed":
                    completed = self.sql(con, "SELECT COUNT(*) AS n FROM assays WHERE sample_id=? AND status='completed'", (ident,)).fetchone()["n"]
                    if not completed:
                        raise LabError("At least one completed assay is required before analysis.", 409)
            changed = self.sql(con, f"UPDATE {table} SET status=? WHERE id=? AND status=?", (target, ident, old))
            if changed.rowcount != 1:
                raise LabError("Record changed concurrently. Reload and retry.", 409)
            self.audit(con, f"{table[:-1]}.status", ident, f"{old} -> {target}")
            record = dict(row)
            record["status"] = target
        return record

    def sample_status(self, ident, target):
        return self.transition("samples", ident, target, SAMPLE_STATES)

    def list_assays(self):
        with self.connection() as con:
            return [dict(x) for x in self.sql(con, "SELECT a.*, s.code AS sample_code FROM assays a JOIN samples s ON a.sample_id=s.id ORDER BY a.created_at DESC").fetchall()]

    def create_assay(self, data):
        sample_id = required(data.get("sample_id"), "Sample ID")
        method = data.get("method")
        if not isinstance(method, str) or method not in METHODS:
            raise LabError("Unknown assay method.")
        record = dict(id=uid(), sample_id=sample_id, method=method, status="pending",
                      notes=note(data.get("notes", "")), created_at=now())
        with self.connection() as con:
            # Serialize assay creation versus sample archival.
            if not self.postgres:
                self.sql(con, "BEGIN IMMEDIATE")
            sample = self.sql(con, "SELECT status FROM samples WHERE id=?" + (" FOR UPDATE" if self.postgres else ""), (sample_id,)).fetchone()
            if not sample:
                raise LabError("Sample not found.", 404)
            if sample["status"] not in ("received", "processing"):
                raise LabError("Only received or processing samples can receive new assays.", 409)
            self.sql(con, "INSERT INTO assays VALUES (?,?,?,?,?,?)", tuple(record.values()))
            self.audit(con, "assay.created", record["id"], method)
        return record

    def assay_status(self, ident, target):
        return self.transition("assays", ident, target, ASSAY_STATES)

    def import_analysis(self, data):
        summary = validate_summary(data.get("summary"))
        source = required(data.get("source_url"), "Source URL", 500)
        try:
            parsed = urlsplit(source)
            if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
                    or any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 or ch == "\\" for ch in source)):
                raise ValueError()
            _ = parsed.port
            if not parsed.netloc:
                raise ValueError()
        except ValueError:
            raise LabError("Provide a valid HTTPS provenance URL (no credentials).")
        canonical = json.dumps(summary, sort_keys=True, separators=(",", ":"))
        fingerprint = hashlib.sha256(canonical.encode()).hexdigest()
        record = dict(id=uid(), dataset=summary["dataset"], fingerprint=fingerprint,
                      summary_json=canonical, source_url=source, created_at=now())
        with self.connection() as con:
            result = self.sql(con, "INSERT INTO analysis_runs VALUES (?,?,?,?,?,?) ON CONFLICT (fingerprint) DO NOTHING", tuple(record.values()))
            if result.rowcount != 1:
                raise LabError("This analysis summary is already imported.", 409)
            self.audit(con, "analysis.imported", record["id"], summary["dataset"])
        record["summary"] = summary
        del record["summary_json"]
        return record

    def list_analyses(self):
        with self.connection() as con:
            rows = [dict(x) for x in self.sql(con, "SELECT * FROM analysis_runs ORDER BY created_at DESC").fetchall()]
        for r in rows:
            r["summary"] = json.loads(r.pop("summary_json"))
        return rows

    def dashboard(self):
        with self.connection() as con:
            samples = {r["status"]: r["n"] for r in self.sql(con, "SELECT status, COUNT(*) AS n FROM samples GROUP BY status").fetchall()}
            assays = {r["status"]: r["n"] for r in self.sql(con, "SELECT status, COUNT(*) AS n FROM assays GROUP BY status").fetchall()}
            analyses = self.sql(con, "SELECT COUNT(*) AS n FROM analysis_runs").fetchone()["n"]
            recent = [dict(x) for x in self.sql(con, "SELECT * FROM audit_log ORDER BY created_at DESC LIMIT 10").fetchall()]
        return {"samples": samples, "assays": assays, "analyses": analyses, "recent_activity": recent}

    def seed(self, summary_path):
        if self.list_samples() or self.list_analyses():
            raise LabError("Seed only an empty demo database.", 409)
        for code, kind, project, state, method in [
            ("DEMO-001","RNA","Expression screening","processing","qPCR"),
            ("DEMO-002","DNA","Genotyping pilot","received","qPCR"),
            ("DEMO-003","Cell culture","Cell response","analyzed","ELISA"),
            ("DEMO-004","RNA","Expression screening","received","RNA-seq"),
            ("DEMO-005","Tissue","Biomaterials research","processing","Western blot"),
            ("DEMO-006","Serum","Assay validation","archived",None),
        ]:
            s = self.create_sample({"code":code,"sample_type":kind,"project":project,"notes":"Synthetic demo record"})
            if state in ("processing","analyzed"):
                self.sample_status(s["id"],"processing")
            if state == "archived":
                self.sample_status(s["id"],"archived")
            if method:
                a = self.create_assay({"sample_id":s["id"],"method":method})
                if state in ("processing","analyzed"):
                    self.assay_status(a["id"],"running")
                if state == "analyzed":
                    self.assay_status(a["id"],"completed")
                    self.sample_status(s["id"],"analyzed")
        self.import_analysis({"summary":json.loads(Path(summary_path).read_text(encoding="utf-8")),
                              "source_url":"https://github.com/ploidi/Airway-RNAseq/actions/runs/51968009221"})
