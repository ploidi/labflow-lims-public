# Architecture and verification

## Existing LabFlow review

The baseline is the original LabFlow research LIMS implementation. Its shared Python `Store` defines the sample and assay lifecycles, SQL schema, input validation and transactions across SQLite and PostgreSQL. The FastAPI application and standard-library HTTP demo use the same route dispatcher and serve the same browser application. The existing PostgreSQL Compose stack runs the FastAPI adapter.

| Concern | Existing implementation | Django decision |
| --- | --- | --- |
| Persistence | SQL in `lab/store.py`, four domain tables, schema initialized at runtime | Independent Django models and a versioned initial migration |
| State transitions | State dictionaries, sample lock before assay lock on PostgreSQL, immediate writes on SQLite | Reuse the existing state and vocabulary constants. Apply the rules through ORM commands and verify the same parent-before-child lock order. |
| Transport | `lab/routes.py` dispatch and FastAPI endpoints with local HTTP guards | Dedicated authenticated DRF routes under `/api/v1/`, versioned separately |
| Browser UI | Static JS, HTML and CSS served by both existing HTTP adapters | A server-rendered workflow dashboard, browsable API forms and Django Admin |
| Audit | A transactional activity table with event and detail text | A structured event row with actor FK, historical username, sample/assay FKs, states and timestamp |
| Bioinformatics | Versioned RNA-seq summary import with deduplication and an HTTPS source URL | Preserve the existing importer and the current BioFlow integration. This Django iteration covers sample and assay operations. |
| Tests | Store validation, race tests, FastAPI HTTP, PostgreSQL roundtrip and a browser workflow | Keep the original suite. Add tests for the Django API, role permissions, CSRF, admin, transactions, constraints and PostgreSQL races. |

The original dependencies remain defined in root `requirements.txt`. The Django prototype installs Django 5.2 LTS, Django REST Framework and the PostgreSQL psycopg driver through `django_lims/requirements.txt`. Django provides sessions, user groups, templates, migrations and Admin. DRF provides the browsable API, request validation and pagination. A separate frontend framework, queue and identity service would add operations work beyond this case.

## Boundaries and workflow rules

The Django database defaults to `labflow-django.sqlite3`. Its PostgreSQL alternative has a dedicated database and Compose volume. The only dependency on the existing application at runtime is the constants imported from `lab.store`. The prototype never creates a legacy `Store`. Separate persistence makes each app independently runnable. A future cutover needs a reviewed export and import, identifier mapping, trial migration, record-count reconciliation and a rollback plan.

```mermaid
flowchart LR
  Operator --> API[DRF write endpoints]
  API --> Workflow[Transactional workflow commands]
  Workflow --> Tables[(Sample, assay and audit tables)]
  Tables --> Dashboard[Django template]
  Tables --> Admin[Read-only domain admin]
  Auditor --> Admin
```

- A sample starts as received. Its progression is received → processing → analyzed → archived, with early archival permitted when the current state and assay records allow it.
- An assay starts as pending. It can run only when its parent sample is processing, and it ends as completed or failed.
- A sample needs at least one completed assay and zero active assays to advance to analyzed. Pending and running assays block archival. Analyzed and archived samples cannot receive new assays.
- The database enforces unique normalized sample codes and valid statuses. Validation in serializers handles input shape, choices, length and identifier format. The command layer owns cross-record state rules.
- Every successful write and its event share one transaction. PostgreSQL workflows lock the sample row before any assay row. Assay registration and archival therefore serialize on the same row. SQLite uses short immediate transactions for local use and has no equivalent row locks. [Django transaction documentation](https://docs.djangoproject.com/en/5.2/topics/db/transactions/) · [Django database documentation](https://docs.djangoproject.com/en/5.2/ref/databases/)
- Authorization uses whole-model permissions and Django groups. The UI and HTTP service deny unauthorized entry points. Direct SQL or privileged ORM operations can still bypass the command layer. Audit rows are read-only through the app and Admin. Database administrators can alter them.

## Local verification evidence

| Check | Result |
| --- | --- |
| Existing LabFlow suite with PostgreSQL and the existing Chromium workflow | 12 passed, including the original FastAPI HTTP and browser tests |
| Django with SQLite | 10 passed, 2 PostgreSQL locking cases skipped |
| Django with PostgreSQL 16.11 | 12 passed, including the archive/create race and concurrent assay-start race |
| Django check, migration drift and dependency check | Passed |
| Real-browser Django walkthrough | Verified separately using Chrome and a temporary SQLite database with synthetic accounts |
| Compose and CI YAML | Parsed locally. The Docker engine was unavailable on this Mac, so the image and Compose execution remain unverified here. A separate CI definition includes a Docker smoke test. |

The local run used Python 3.14.6, Django 5.2.20, DRF 3.18.3 and psycopg 3.3.11. The existing browser test used installed macOS Chrome through Playwright without changes to the original test file. The public snapshot includes a separate CI workflow that also exercises the Compose stack. Consult the public Actions tab for its actual results.

## Scope and next decisions

This prototype handles synthetic research data, session-based authentication, global model permissions and an application-level audit log. It has no lab/project-level authorization, production identity integration, regulatory controls, background jobs, central object storage integration or automatic legacy-data migration. A future project should establish ownership, authorization boundaries and reconciliation criteria before replacing an existing workflow.

This AI-assisted portfolio prototype demonstrates Django/PostgreSQL modernization, REST interfaces and automated tests in a research-use sample and assay workflow. It is not a production or clinical deployment.
