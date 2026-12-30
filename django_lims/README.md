# LabFlow Django research prototype

An independent Django 5.2 LTS implementation of a LabFlow research-sample workflow. It covers registering a synthetic RNA sample, scheduling an assay, progressing both records through controlled states, and inspecting the attributed audit history. The existing FastAPI and standalone demo continue to own their data and API.

## Run locally with SQLite

Run these commands from the repository root with Python 3.12 or later.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r django_lims/requirements.txt
python manage.py migrate
python manage.py setup_lims_roles
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8085
```

Sign in to the [research dashboard](http://127.0.0.1:8085/). Use [Django Admin](http://127.0.0.1:8085/admin/) to create test users and assign a group. Set **Staff status** for an auditor who should also use Admin. An operator can work from the dashboard and browsable API with a regular account.

| Group | Access |
| --- | --- |
| Lab Operators | Browse, register and transition samples and assays |
| Lab Auditors | Browse samples, assays and audit events |
| Administrators | Manage Django accounts and groups. Domain records and audit history are read-only in Admin. |

To load an example, run `python manage.py seed_lims_demo --actor <operator-username>` against an empty Django database. It creates one analyzed sample and one processing sample with a pending assay. Use the name of an existing operator or superuser.

## Walk through a synthetic workflow

1. In **Samples API**, register `DEMO-RNA-003`, select RNA, and enter a synthetic project.
2. Open the dashboard’s **Change status** link for the sample and submit `processing`.
3. In **Assays API**, use the sample UUID with method `RNA-seq`. The assay starts as `pending`.
4. Try to move the sample to `analyzed`. The API returns 409 because the assay is still active.
5. Move the assay to `running` and then `completed`. Move the sample to `analyzed` and optionally `archived`.
6. Sign in as an auditor. Inspect the record history in **Audit API** or Admin. Audit entries identify the actor, record, timestamp and transition.

Use a new sample code each time. The project is a local prototype for synthetic research records.

## API

Authenticate through the Django session login. The browsable API uses the same session and CSRF protection as browser form writes.

| Method and path | Purpose |
| --- | --- |
| `GET /api/v1/samples/` and `GET /api/v1/samples/{uuid}/` | List and inspect samples |
| `POST /api/v1/samples/` | Register with `code`, `sample_type`, `project` and optional `notes` |
| `GET /api/v1/assays/` and `GET /api/v1/assays/{uuid}/` | List and inspect assays |
| `POST /api/v1/assays/` | Register with `sample_id`, `method` and optional `notes` |
| `POST /api/v1/samples/{uuid}/transition/` | Submit a new `status` for a sample |
| `POST /api/v1/assays/{uuid}/transition/` | Submit a new `status` for an assay |
| `GET /api/v1/audit-events/` | List attributed events with audit permission |

Validation errors return 400, unauthorized calls return 403 under session authentication, missing records return 404, and conflicts with current state or a duplicate sample code return 409. Lists are paginated.

## Run with PostgreSQL and Docker Compose

Requires Docker with the Compose plugin. The Django stack exposes port 8085 on loopback and uses a dedicated PostgreSQL database and volume.

```sh
export LABFLOW_DJANGO_PG_PASSWORD="$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"
export LABFLOW_DJANGO_SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
docker compose -f compose.django.yaml up --build -d
docker compose -f compose.django.yaml exec django python manage.py createsuperuser
```

Keep the same database password for repeated starts against the same Compose volume. To use an existing local PostgreSQL installation without Docker, set `LABFLOW_DJANGO_PG_HOST`, and if needed `LABFLOW_DJANGO_PG_PORT`, `LABFLOW_DJANGO_PG_DATABASE`, `LABFLOW_DJANGO_PG_USER` and `LABFLOW_DJANGO_PG_PASSWORD`. Use a dedicated Django database. The default PostgreSQL database and user are both `labflow_django`. Then run the migration, role and server commands above.

The settings and container use Django’s development server. When running SQLite locally, use `LABFLOW_DJANGO_SQLITE` to choose a different file and `LABFLOW_DJANGO_SECRET_KEY` to preserve sessions across server restarts.

## Verify

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test django_lims.workflow -v 2
```

Repeat the Django test command with the dedicated PostgreSQL settings to exercise row-locking tests. The test runner creates and removes a test database, so the test role needs database creation privileges on the test cluster. The existing app retains its own command, `python -m unittest discover -s tests -v`.

- [Architecture, prior-system review and test evidence](docs/architecture.md)


AI-assisted portfolio implementation; see the automated checks and architecture notes for demonstrated scope and limitations.
