# LabFlow | Research LIMS

[![Tests](https://github.com/ploidi/labflow-lims-public/actions/workflows/test.yml/badge.svg)](https://github.com/ploidi/labflow-lims-public/actions/workflows/test.yml)

Public portfolio snapshot; original development history remains private.

A research-only laboratory information management prototype connecting sample and assay tracking with reproducible bioinformatics output. Synthetic laboratory records are deliberately distinct from the public-data RNA-seq analysis.

## Features

- Register sample IDs and types, track valid lifecycle transitions, search and filter.
- Register assays, enforce status transitions, and prevent sample archival while assays remain active. A sample must be processing before assays start; analysis requires at least one completed assay and no active assays. Analyzed/archived samples cannot receive new assays.
- Track activity in a transactional database audit log (not an immutable regulatory audit trail).
- Import schema-validated RNA-seq summary JSON with HTTPS provenance; SHA-256 deduplication.
- Dashboard with sample/assay counts and real imported RNA-seq metrics.
- Python domain service, SQLite local demo, FastAPI REST adapter, PostgreSQL option, responsive browser UI.
- Automated domain, concurrency, HTTP integration, PostgreSQL and real-browser workflow checks.

## Run locally (Python 3.10+; no installation required)

    python demo.py --seed

Open http://127.0.0.1:8765. The SQLite database is created locally and is excluded from version control. Seed only an empty database. Use a different filename for a fresh demo.

## FastAPI with PostgreSQL

    docker compose up --build -d
    docker compose exec api python seed.py

Open http://127.0.0.1:8000 and /docs for the OpenAPI interface. The default database password is for isolated local demo use only. Set LABFLOW_DB_PASSWORD for your own local configuration.

## Django prototype (independent implementation)

This portfolio branch includes a separate Django 5.2 LTS and Django REST Framework sample/assay workflow with a dedicated SQLite or PostgreSQL database, Django ORM migrations, session authentication, model-level group permissions and transactional audit events. It does not replace the existing FastAPI app or migrate its records. See the [setup guide](django_lims/README.md) and [architecture notes](django_lims/docs/architecture.md). Automated tests and a Docker Compose smoke check are defined in the [Django workflow](.github/workflows/django-lims.yml).

## Tests

    python -m unittest discover -s tests -v
    node --check web/app.js

Install requirements.txt to run the FastAPI integration test; set TEST_POSTGRES_URL to an isolated disposable PostgreSQL test database to run its smoke test. CI tests both adapters. To run the real Chromium workflow locally, install Playwright, run python -m playwright install chromium, then set RUN_BROWSER_TESTS=1 before running the browser test. The CI browser artifact contains dashboard, RNA-seq and mobile screenshots.

## Bioinformatics integration

The example JSON is from the verified original Airway-RNAseq workflow run (51968009221): public GSE52778 count data, DESeq2 design ~ cell + dex, 8 samples, 63,677 input gene rows; 16,139 retained and 15,826 adjusted; 490 up and 461 down at FDR < 0.05 and absolute log2 fold change ≥ 1. Results are exploratory, not clinical conclusions. The [public analysis repository](https://github.com/ploidi/airway-rnaseq-public) contains the reproducible workflow and baseline. The original source URL is retained in the imported record for historical accuracy. The source URL is stored as provenance, not independently fetched or authenticated by LabFlow.

## Local security boundaries and validation

The demo refuses unexpected Host headers, cross-origin writes, unsupported request content types and overly large declared request bodies. The browser dashboard uses restrictive content security and frame protection headers. These are limited local-demo safeguards, not authentication, authorization or a production security guarantee. The UI preserves table filters on refresh and displays sample notes.

## Limitations

Portfolio prototype, not clinical software or production-ready LIMS. The original FastAPI demo has no user authentication or RBAC; the separate Django prototype has session authentication and global model permissions, not project-level authorization. Neither is claimed to provide encryption-at-rest configuration, patient data handling, regulatory compliance, instrument interfaces, production deployment or an immutable audit trail. Do not enter real patient or identifiable information. AI-assisted implementation; claims should reflect demonstrated functionality, not employment or clinical experience.
