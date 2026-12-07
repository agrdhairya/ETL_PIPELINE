# Intelligent Ingestion Engine — Dynamic ETL

A Streamlit dashboard for extracting fragments from uploaded files, inferring a schema, inspecting records, tracking schema versions, searching text, and exporting data for downstream use.

## Run locally

Python 3.11 or 3.12 is recommended. No external API keys, database accounts, or cloud services are required.

From the repository root on Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:ETL_STORAGE_MODE = "local"
.\.venv\Scripts\python.exe -m streamlit run dynamic-etl/backend/streamlit_app.py --server.address 127.0.0.1
```

On macOS/Linux:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
ETL_STORAGE_MODE=local .venv/bin/python -m streamlit run dynamic-etl/backend/streamlit_app.py --server.address 127.0.0.1
```

Open http://localhost:8501. Choose a source ID and upload a UTF-8 TXT, Markdown, CSV, JSON, HTML or a text-based PDF (maximum 10 MB). PDF OCR is not implemented.

## Storage modes

| Setting | Behavior |
| --- | --- |
| `ETL_STORAGE_MODE=session` (default) | Separates uploads by Streamlit browser session. Data is not retained after the session ends. Use for demonstrations. |
| `ETL_STORAGE_MODE=local` | SQLite persistence across sessions/restarts; intended for trusted single-user operation bound to localhost. Do not expose this mode publicly. |
| `ETL_DB_PATH` | Optional path to the private SQLite database when local mode is enabled. Default: `dynamic-etl/backend/data/etl_data.db`. |

The app creates its storage directory and database automatically. Upload, records and schema writes commit together. In local mode, a fresh session restores all schema versions and the latest records for each source. Back up your database separately; never commit it.

## Deployment

For a hosted Streamlit demo, select this repository and branch `main`, with the main file `dynamic-etl/backend/streamlit_app.py`. Dependencies are declared under the backend and at the repository root. Use the default session mode; do not enable shared local SQLite on a publicly accessible application. A persistent hosted multi-user service needs authentication, per-user data isolation and a durable storage service, which are not implemented in this project.

The PostgreSQL/MySQL/Snowflake DDL and MongoDB schema outputs are *generated artifacts only*. This app does not connect to external databases or execute SQL. Keyword searches match uploaded fragment text; they do not use an external AI or LLM.

## Test

```bash
python -m unittest discover -s tests -v
```

The tests exercise upload validation, schema inference, keyword search, atomic persistence, and restoration. The optional Streamlit startup test runs if the app dependency is installed.

## Layout

- `dynamic-etl/backend/streamlit_app.py` — active dashboard
- `dynamic-etl/backend/pipeline.py` — upload processing and query helpers
- `dynamic-etl/backend/phase0_validation.py` — file validation
- `dynamic-etl/backend/phase1_parsing.py` — fragment extraction
- `dynamic-etl/backend/phase2_schema.py` — schema inference and export generation
- `dynamic-etl/backend/local_storage.py` — SQLite storage and file exports
- `dynamic-etl/frontend/` — legacy HTML/JS prototype. Its original FastAPI service is no longer present; do not use this directory as the current app.
- `tests/` — automated checks

Older implementation notes are historical; the instructions in this README take precedence.
