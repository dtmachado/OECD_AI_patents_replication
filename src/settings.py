"""Run settings, overridable with environment variables (see config.example.env)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Folder with PATSTAT Global tables as parquet, one file per table (tls201_appln.parquet, ...)
PATSTAT_DIR = os.environ.get('PATSTAT_DIR', '/path/to/patstat_parquet').rstrip('/') + '/'
WORK_DIR = Path(os.environ.get('WORK_DIR', ROOT / 'work'))
OUT_DIR = Path(os.environ.get('OUT_DIR', ROOT / 'output'))
N_PROCS = int(os.environ.get('N_PROCS', os.cpu_count() or 4))
DUCKDB_MEMORY = os.environ.get('DUCKDB_MEMORY', '60GB')
