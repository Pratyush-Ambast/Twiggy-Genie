"""Strict, checksum-verified runner for the 7 audited Twiggy + Genie SQL seed files.

Executes database/seeds/001_restaurants.sql through 002_dishes_part6.sql verbatim
against Supabase project `zavpwrdenucusbkpnxnw` ONLY, enforcing:
  - Full SHA-256 checksum verification before any DB connection or execution
  - DATABASE_URL loaded from root .env (never falls back to SQLite)
  - Project reference check (zavpwrdenucusbkpnxnw)
  - Strict SSL enforcement (sslmode in require, verify-ca, verify-full)
  - Zero DDL/destructive statements (no CREATE/ALTER/DROP/TRUNCATE/DELETE)
  - Verification that expected schema tables already exist
  - One transaction per file with explicit rollback & immediate stop on error
  - Zero secret/password/connection-string output even on parse or driver errors
"""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = REPO_ROOT / ".env"
EXPECTED_PROJECT_REF = "zavpwrdenucusbkpnxnw"
REQUIRED_SSL_MODES = frozenset({"require", "verify-ca", "verify-full"})
REQUIRED_TABLES = ("restaurants", "restaurant_hours", "dishes")

# Exact audited SQL seed files in strict execution order with full SHA-256 checksums.
AUDITED_SEEDS: tuple[tuple[str, str], ...] = (
    ("database/seeds/001_restaurants.sql", "5f5ec25a5f2f98e23a136a4f93bc7087e8d3911d04ca9d91cd21ea8bc9232c9a"),
    ("database/seeds/002_dishes_part1.sql", "52838b55945ed86ea0d641f18f38fc0e387305d2a141b03f64dcd9f1bc92b0bc"),
    ("database/seeds/002_dishes_part2.sql", "f7328ac88646ed15b350db7ceca436dbeff6d26d47d1d56ae263d33bf947da42"),
    ("database/seeds/002_dishes_part3.sql", "a7024f2a3262d5b9efdb36b9b64d776bf346202d03aac142ad92c717382a4f07"),
    ("database/seeds/002_dishes_part4.sql", "44a0945311fefd67000e3d255668262a3ab7cbecc132b9908f9de9d33de29d0b"),
    ("database/seeds/002_dishes_part5.sql", "f3672c3526086dfffd341b72917208a416917003758fb309175654a6da8325a9"),
    ("database/seeds/002_dishes_part6.sql", "0d8caedff8286193866f1bbd089d8570733efbe0e96fe48223d51608f5420bb3"),
)

EXPECTED_COUNTS: dict[str, int] = {
    "restaurants": 120,
    "restaurant_hours": 840,
    "dishes": 3000,
    "jain_dishes": 768,
    "closed_restaurants": 9,
    "prompt_injection_flagged": 8,
    "orphan_dishes": 0,
    "orphan_restaurant_hours": 0,
}

# Reject any DDL or destructive SQL statement before executing a seed file.
_FORBIDDEN_SQL_RE = re.compile(
    r"\b(CREATE|ALTER|DROP|TRUNCATE|DELETE|GRANT|REVOKE|COPY)\b",
    re.IGNORECASE,
)


class SeedValidationError(RuntimeError):
    """Raised when pre-flight validation fails before execution."""


def compute_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_seed_files(
    repo_root: Path = REPO_ROOT,
    seeds: tuple[tuple[str, str], ...] = AUDITED_SEEDS,
) -> list[dict[str, Any]]:
    """Verify presence, full SHA-256 checksum, and absence of forbidden DDL/destructive SQL."""
    verified: list[dict[str, Any]] = []
    for rel_path, expected_hash in seeds:
        full_path = repo_root / rel_path
        if not full_path.is_file():
            raise SeedValidationError(f"Missing audited seed file: {rel_path}")
        actual_hash = compute_sha256(full_path)
        if actual_hash != expected_hash:
            raise SeedValidationError(
                f"Checksum mismatch for {rel_path}: expected {expected_hash}, got {actual_hash}"
            )
        sql_text = full_path.read_text(encoding="utf-8")
        # Strip SQL line comments and string literals before scanning for forbidden SQL keywords
        stripped = re.sub(r"--[^\n]*", "", sql_text)
        stripped = re.sub(r"'(?:''|[^'])*'", "''", stripped)
        bad = _FORBIDDEN_SQL_RE.findall(stripped)
        if bad:
            unique_bad = sorted({b.upper() for b in bad})
            raise SeedValidationError(f"Forbidden SQL keyword(s) in {rel_path}: {unique_bad}")
        verified.append({
            "rel_path": rel_path,
            "path": full_path,
            "expected_sha256": expected_hash,
            "actual_sha256": actual_hash,
            "matched": True,
            "size_bytes": full_path.stat().st_size,
            "sql_text": sql_text,
        })
    return verified


def load_database_url_from_env(env_path: Path = ENV_PATH) -> str:
    """Read DATABASE_URL directly from root .env without printing or mutating it."""
    if not env_path.is_file():
        raise SeedValidationError("Root .env file not found. DATABASE_URL must be configured in .env.")
    raw_value = ""
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("DATABASE_URL="):
            raw_value = stripped.split("=", 1)[1].strip()
            if (raw_value.startswith('"') and raw_value.endswith('"')) or (
                raw_value.startswith("'") and raw_value.endswith("'")
            ):
                raw_value = raw_value[1:-1].strip()
            break
    if not raw_value:
        raise SeedValidationError("DATABASE_URL is missing or empty in root .env.")
    return raw_value


def validate_database_url(database_url: str, expected_ref: str = EXPECTED_PROJECT_REF) -> dict[str, Any]:
    """Validate Postgres scheme, Supabase project ref, and strict SSL without exposing credentials."""
    if not database_url or not database_url.strip():
        raise SeedValidationError("DATABASE_URL is missing or empty.")

    raw = database_url.strip()
    lower = raw.lower()
    if lower.startswith("sqlite"):
        raise SeedValidationError("Refusing to run against SQLite. A Supabase PostgreSQL DATABASE_URL is required.")
    if not (lower.startswith("postgresql://") or lower.startswith("postgres://")):
        raise SeedValidationError("Refusing non-PostgreSQL DATABASE_URL. Expected postgresql:// or postgres:// scheme.")

    try:
        parsed = urlparse(raw)
        # Access port property explicitly so malformed bracket/password characters fail safely here
        _ = parsed.port
    except ValueError as exc:
        raise SeedValidationError(
            "DATABASE_URL could not be parsed cleanly. Check that brackets around the password are removed "
            "and special characters in the password (such as '@', spaces, '#', ':') are URL-encoded."
        ) from None

    host = (parsed.hostname or "").lower()
    username = (parsed.username or "").lower()
    ref_lower = expected_ref.lower()

    is_direct_supabase = host == f"db.{ref_lower}.supabase.co"
    is_pooler_supabase = host.endswith(".pooler.supabase.com") and ref_lower in username
    if not (is_direct_supabase or is_pooler_supabase):
        raise SeedValidationError(
            f"DATABASE_URL does not target Supabase project '{expected_ref}'. "
            "Expected direct host db.<ref>.supabase.co or pooler host *.pooler.supabase.com with username containing <ref>."
        )

    query_params = parse_qs(parsed.query)
    ssl_values = [v.strip().lower() for v in query_params.get("sslmode", [])]
    if not ssl_values or ssl_values[0] not in REQUIRED_SSL_MODES:
        raise SeedValidationError(
            "DATABASE_URL must explicitly require SSL (e.g., '?sslmode=require', 'verify-ca', or 'verify-full')."
        )

    return {
        "scheme": parsed.scheme,
        "connection_mode": "direct" if is_direct_supabase else "pooler",
        "project_ref_verified": True,
        "sslmode": ssl_values[0],
    }


def _strip_outer_transaction(sql_text: str) -> str:
    """Execute each file verbatim inside the caller's explicit transaction context."""
    # Note: Do NOT alter the SQL file on disk. Strip only leading BEGIN;/trailing COMMIT;
    # lines in memory when running under psycopg2 explicit autocommit=False control so
    # explicit rollback on failure is strictly guaranteed by Python.
    lines = sql_text.splitlines()
    if lines and lines[0].strip().startswith("--"):
        # preserve comment lines; locate first non-comment BEGIN;
        for idx, line in enumerate(lines):
            st = line.strip()
            if not st or st.startswith("--"):
                continue
            if st.upper() == "BEGIN;":
                lines[idx] = ""
            break
    elif lines and lines[0].strip().upper() == "BEGIN;":
        lines[0] = ""
    for idx in range(len(lines) - 1, -1, -1):
        st = lines[idx].strip()
        if not st or st.startswith("--"):
            continue
        if st.upper() == "COMMIT;":
            lines[idx] = ""
        break
    return "\n".join(lines)


def check_required_tables(conn: Any, required_tables: tuple[str, ...] = REQUIRED_TABLES) -> list[str]:
    """Refuse to run if expected schema tables are missing (never runs DDL)."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_type = 'BASE TABLE';"
        )
        present = {row[0] for row in cur.fetchall()}
    missing = [t for t in required_tables if t not in present]
    if missing:
        raise SeedValidationError(f"Expected schema table(s) missing in public schema: {missing}")
    return sorted(required_tables)


def run_seed_verification_queries(conn: Any) -> dict[str, Any]:
    """Run read-only verification queries for all 6 counts plus orphan integrity checks."""
    sql = """
    SELECT
      (SELECT count(*) FROM public.restaurants) AS restaurants,
      (SELECT count(*) FROM public.restaurant_hours) AS restaurant_hours,
      (SELECT count(*) FROM public.dishes) AS dishes,
      (SELECT count(*) FROM public.dishes WHERE jain_friendly = TRUE) AS jain_dishes,
      (SELECT count(*) FROM public.restaurants WHERE is_open = FALSE) AS closed_restaurants,
      (SELECT count(*) FROM public.restaurants WHERE has_prompt_injection_flag = TRUE) AS prompt_injection_flagged,
      (SELECT count(*) FROM public.dishes d LEFT JOIN public.restaurants r ON r.id = d.restaurant_id WHERE r.id IS NULL) AS orphan_dishes,
      (SELECT count(*) FROM public.restaurant_hours h LEFT JOIN public.restaurants r ON r.id = h.restaurant_id WHERE r.id IS NULL) AS orphan_restaurant_hours;
    """
    with conn.cursor() as cur:
        cur.execute(sql)
        row = cur.fetchone()
    actual = {
        "restaurants": int(row[0]),
        "restaurant_hours": int(row[1]),
        "dishes": int(row[2]),
        "jain_dishes": int(row[3]),
        "closed_restaurants": int(row[4]),
        "prompt_injection_flagged": int(row[5]),
        "orphan_dishes": int(row[6]),
        "orphan_restaurant_hours": int(row[7]),
    }
    mismatches = {
        k: {"expected": exp, "actual": actual[k]}
        for k, exp in EXPECTED_COUNTS.items()
        if actual[k] != exp
    }
    return {
        "verified": len(mismatches) == 0,
        "counts": actual,
        "mismatches": mismatches,
    }


def execute_audited_seeds(conn: Any, verified_files: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Execute each seed file in order, each in its own transaction with rollback & stop on error."""
    check_required_tables(conn)
    results: list[dict[str, Any]] = []
    for item in verified_files:
        rel_path = item["rel_path"]
        # Read SQL verbatim without altering files on disk; manage transaction explicitly.
        sql_body = _strip_outer_transaction(item["sql_text"])
        try:
            with conn.cursor() as cur:
                cur.execute(sql_body)
            conn.commit()
            results.append({"file": rel_path, "status": "committed", "sha256": item["actual_sha256"]})
        except Exception as exc:
            conn.rollback()
            # Never print raw driver details that might leak URLs/passwords; report class name & file.
            raise RuntimeError(
                f"Seed file '{rel_path}' failed ({type(exc).__name__}); transaction rolled back and import halted."
            ) from None
    return results


def _connect_postgres(database_url: str) -> Any:
    import psycopg2

    conn = psycopg2.connect(database_url)
    conn.autocommit = False
    return conn


def main() -> int:
    # 1. Pre-flight: verify all 7 files and checksums BEFORE touching any network/DB
    verified_files = verify_seed_files(REPO_ROOT, AUDITED_SEEDS)

    # 2. Load & validate DATABASE_URL from root .env (never prints credentials)
    database_url = load_database_url_from_env(ENV_PATH)
    url_meta = validate_database_url(database_url, EXPECTED_PROJECT_REF)

    # 3. Connect with explicit transaction control (no SQLite fallback, no init_db())
    conn = None
    try:
        conn = _connect_postgres(database_url)
        seed_results = execute_audited_seeds(conn, verified_files)
        verification = run_seed_verification_queries(conn)
    finally:
        if conn is not None:
            conn.close()

    import json

    print(
        json.dumps(
            {
                "target": url_meta,
                "executed_files": seed_results,
                "verification": verification,
            },
            indent=2,
        )
    )
    return 0 if verification["verified"] else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SeedValidationError as exc:
        print(f"VALIDATION_ERROR: {exc}", file=sys.stderr)
        sys.exit(2)
    except RuntimeError as exc:
        print(f"EXECUTION_ERROR: {exc}", file=sys.stderr)
        sys.exit(3)
