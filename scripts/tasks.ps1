# Pengganti Makefile — Windows tidak punya `make` secara default.
param([Parameter(Position = 0)][string]$Task = "help")

switch ($Task) {
    "init"      { python scripts/init_db.py }
    "ingest"    { python scripts/load_all.py --competition 43 --season 106
                  python scripts/load_all.py --competition 11 --season 90 }
    "xg"        { python -m src.models.xg }
    "xt"        { python -m src.models.xt }
    "cluster"   { python -m src.models.clustering }
    "models"    { python -m src.models.xg
                  python -m src.models.xt
                  python -m src.models.clustering }
    "queries"   { python scripts/run_queries.py }
    "api"       { python -m uvicorn src.api.main:app --reload --port 8000 }
    "dashboard" { streamlit run app/dashboard.py }
    "test"      { pytest -q }
    default     { "Targets: init | ingest | models | xg | xt | cluster | queries | api | dashboard | test" }
}
