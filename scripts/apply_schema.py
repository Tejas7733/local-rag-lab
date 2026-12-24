"""Apply the local DB schema to the running Postgres container via docker exec psql.

The SQL files are idempotent (IF NOT EXISTS guards), so this script is safe to
re-run. After applying, it prints a verification summary (extensions + tables).

Usage: python scripts/apply_schema.py
"""

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
INIT_DB_DIR = REPO_ROOT / "infra" / "local" / "init-db"
CONTAINER = "raglab-postgres"
DB_USER = "postgres"
DB_NAME = "raglab"
PSQL_BASE = ["docker", "exec", "-i", CONTAINER, "psql", "-U", DB_USER, "-d", DB_NAME]
ORDERED_SQL = ["01-extensions.sql", "02-schema.sql"]
VERIFY_SQL = """
SELECT 'extension: ' || extname FROM pg_extension
WHERE extname IN ('vector', 'pg_trgm', 'uuid-ossp');
SELECT 'table: ' || tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename;
"""


def run_psql(args: list[str], stdin: bytes | None = None) -> str:
    proc = subprocess.run(PSQL_BASE + args, input=stdin, capture_output=True)
    if proc.returncode != 0:
        raise SystemExit(f"psql failed: {proc.stderr.decode('utf-8', errors='replace')}")
    return proc.stdout.decode("utf-8").strip()


def main() -> None:
    for name in ORDERED_SQL:
        path = INIT_DB_DIR / name
        run_psql(["-v", "ON_ERROR_STOP=1", "-q"], stdin=path.read_bytes())
        print(f"applied {name}")
    print("verification:")
    print(run_psql(["-t", "-A", "-c", VERIFY_SQL]))


if __name__ == "__main__":
    main()
