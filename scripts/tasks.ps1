# Pengganti Makefile — Windows tidak punya `make` secara default.
param([Parameter(Position = 0)][string]$Task = "help")

switch ($Task) {
    "init"      { python scripts/init_db.py }
    "api"       { python -m src.api }
    "dashboard" { python -m streamlit run app/dashboard.py }
    "test"      { pytest -q }
    default     { "Targets: init | api | dashboard | test" }
}
