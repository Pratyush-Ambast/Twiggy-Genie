"""Offline unit tests for data/import-scripts/apply_audited_seeds.py (zero cloud SQL executed)."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "data" / "import-scripts" / "apply_audited_seeds.py"

spec = importlib.util.spec_from_file_location("apply_audited_seeds", SCRIPT_PATH)
mod = importlib.util.module_from_spec(spec)
sys.modules["apply_audited_seeds"] = mod
spec.loader.exec_module(mod)


def test_all_seven_audited_seed_checksums_pass():
    verified = mod.verify_seed_files(REPO_ROOT, mod.AUDITED_SEEDS)
    assert len(verified) == 7
    assert [v["rel_path"] for v in verified] == [
        "database/seeds/001_restaurants.sql",
        "database/seeds/002_dishes_part1.sql",
        "database/seeds/002_dishes_part2.sql",
        "database/seeds/002_dishes_part3.sql",
        "database/seeds/002_dishes_part4.sql",
        "database/seeds/002_dishes_part5.sql",
        "database/seeds/002_dishes_part6.sql",
    ]
    assert all(v["matched"] for v in verified)


def test_checksum_mismatch_rejected(tmp_path):
    seed = tmp_path / "database" / "seeds" / "001_restaurants.sql"
    seed.parent.mkdir(parents=True)
    seed.write_text("BEGIN; INSERT INTO public.restaurants VALUES ('R001'); COMMIT;", encoding="utf-8")
    with pytest.raises(mod.SeedValidationError, match="Checksum mismatch"):
        mod.verify_seed_files(tmp_path, (("database/seeds/001_restaurants.sql", "0" * 64),))


def test_forbidden_ddl_statement_rejected(tmp_path):
    import hashlib

    sql = "BEGIN; DROP TABLE public.restaurants; COMMIT;"
    seed = tmp_path / "bad.sql"
    seed.write_text(sql, encoding="utf-8")
    h = hashlib.sha256(seed.read_bytes()).hexdigest()
    with pytest.raises(mod.SeedValidationError, match="Forbidden SQL"):
        mod.verify_seed_files(tmp_path, (("bad.sql", h),))


def test_missing_env_and_missing_database_url_rejected(tmp_path):
    with pytest.raises(mod.SeedValidationError, match="not found"):
        mod.load_database_url_from_env(tmp_path / ".env")

    env_file = tmp_path / ".env"
    env_file.write_text("APP_ENV=development\nDATABASE_URL=\n", encoding="utf-8")
    with pytest.raises(mod.SeedValidationError, match="missing or empty"):
        mod.load_database_url_from_env(env_file)


def test_sqlite_and_non_postgres_rejected():
    with pytest.raises(mod.SeedValidationError, match="SQLite"):
        mod.validate_database_url("sqlite:///./data/processed/twiggy_local.db")
    with pytest.raises(mod.SeedValidationError, match="non-PostgreSQL"):
        mod.validate_database_url("mysql://user:pass@host/db")


def test_wrong_project_ref_rejected():
    with pytest.raises(mod.SeedValidationError, match="does not target Supabase project"):
        mod.validate_database_url("postgresql://postgres:secret@db.wrongprojectref.supabase.co:5432/postgres?sslmode=require")
    with pytest.raises(mod.SeedValidationError, match="does not target Supabase project"):
        mod.validate_database_url("postgresql://postgres.wrongref:secret@aws-0-eu-west-2.pooler.supabase.com:5432/postgres?sslmode=require")


def test_ssl_enforcement_and_valid_urls():
    # Missing or weak SSL rejected
    with pytest.raises(mod.SeedValidationError, match="SSL"):
        mod.validate_database_url("postgresql://postgres:secret@db.zavpwrdenucusbkpnxnw.supabase.co:5432/postgres")
    with pytest.raises(mod.SeedValidationError, match="SSL"):
        mod.validate_database_url("postgresql://postgres:secret@db.zavpwrdenucusbkpnxnw.supabase.co:5432/postgres?sslmode=disable")
    with pytest.raises(mod.SeedValidationError, match="SSL"):
        mod.validate_database_url("postgresql://postgres:secret@db.zavpwrdenucusbkpnxnw.supabase.co:5432/postgres?sslmode=prefer")

    # Malformed password never leaks secret in exception message
    with pytest.raises(mod.SeedValidationError) as exc_info:
        mod.validate_database_url("postgresql://postgres:[SUPERSECRET]@db.zavpwrdenucusbkpnxnw.supabase.co:5432/postgres?sslmode=require")
    assert "SUPERSECRET" not in str(exc_info.value)

    # Valid direct & pooler URLs accepted
    d = mod.validate_database_url("postgresql://postgres:encodedpass@db.zavpwrdenucusbkpnxnw.supabase.co:5432/postgres?sslmode=require")
    assert d == {"scheme": "postgresql", "connection_mode": "direct", "project_ref_verified": True, "sslmode": "require"}
    p = mod.validate_database_url("postgresql://postgres.zavpwrdenucusbkpnxnw:encodedpass@aws-0-eu-west-2.pooler.supabase.com:5432/postgres?sslmode=verify-full")
    assert p == {"scheme": "postgresql", "connection_mode": "pooler", "project_ref_verified": True, "sslmode": "verify-full"}


def test_missing_schema_tables_refused():
    conn = MagicMock()
    cur = conn.cursor.return_value.__enter__.return_value
    cur.fetchall.return_value = [("restaurants",)]  # missing dishes & restaurant_hours
    with pytest.raises(mod.SeedValidationError, match="missing in public schema"):
        mod.check_required_tables(conn)


def test_transaction_rollback_and_halt_on_failure():
    conn = MagicMock()
    cur = conn.cursor.return_value.__enter__.return_value
    cur.fetchall.return_value = [("restaurants",), ("restaurant_hours",), ("dishes",)]

    call_count = {"n": 0}

    def execute_side_effect(sql):
        if "information_schema.tables" in sql:
            return None
        call_count["n"] += 1
        if call_count["n"] == 2:
            raise ValueError("simulated failure with password=DO_NOT_LEAK")

    cur.execute.side_effect = execute_side_effect

    fake_files = [
        {"rel_path": f"seed_{i}.sql", "actual_sha256": f"{i}" * 64, "sql_text": f"BEGIN;\nSELECT {i};\nCOMMIT;"}
        for i in range(1, 5)
    ]
    with pytest.raises(RuntimeError, match="seed_2.sql") as exc_info:
        mod.execute_audited_seeds(conn, fake_files)

    assert "DO_NOT_LEAK" not in str(exc_info.value)
    assert conn.commit.call_count == 1      # only seed_1 committed
    assert conn.rollback.call_count == 1    # seed_2 rolled back
    assert call_count["n"] == 2             # seed_3 & seed_4 NEVER executed


def test_happy_path_order_and_verification_counts():
    conn = MagicMock()
    cur = conn.cursor.return_value.__enter__.return_value
    cur.fetchall.return_value = [("restaurants",), ("restaurant_hours",), ("dishes",)]
    cur.fetchone.return_value = (120, 840, 3000, 768, 9, 8, 0, 0)

    verified = mod.verify_seed_files(REPO_ROOT, mod.AUDITED_SEEDS)
    results = mod.execute_audited_seeds(conn, verified)
    assert len(results) == 7
    assert conn.commit.call_count == 7
    assert conn.rollback.call_count == 0
    assert [r["file"] for r in results] == [f for f, _ in mod.AUDITED_SEEDS]

    report = mod.run_seed_verification_queries(conn)
    assert report["verified"] is True
    assert report["counts"] == mod.EXPECTED_COUNTS
