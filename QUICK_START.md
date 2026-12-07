# Quick start

See [README.md](README.md) for the current setup commands and supported formats.

1. Install Python 3.11 or 3.12 and the requirements in a virtual environment.
2. For private local persistent storage, set `ETL_STORAGE_MODE=local`.
3. From the repository root, run `python -m streamlit run dynamic-etl/backend/streamlit_app.py --server.address 127.0.0.1`.
4. Open http://localhost:8501, upload a file, inspect the inferred schema and records, and export JSON, CSV or schema artifacts.

By default the dashboard uses session-only storage for safe demos. In local mode the SQLite database is created in the backend's ignored `data/` directory unless `ETL_DB_PATH` points elsewhere. Back up that database separately. The static HTML frontend is historical; follow the Streamlit instructions instead.
