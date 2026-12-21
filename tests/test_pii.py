"""PII masking (decision 012): nothing original reaches the marts, hashes are keyed by the
salt, the build refuses real data without a salt, and the dbt policy tests catch leaks."""

import csv
import hashlib
from pathlib import Path

import duckdb
import pytest
from dbt.cli.main import dbtRunner

from ecommerce_elt import envfile, pipeline
from ecommerce_elt.settings import PROJECT_ROOT, load_settings
from ecommerce_elt.synthetic import generate

DBT_DIR = str(PROJECT_ROOT / "dbt")
SALT = "test-salt-0123456789abcdef"


def _rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _dbt(tmp: Path, command: str, *extra: str):
    return dbtRunner().invoke([
        command, "--project-dir", DBT_DIR, "--profiles-dir", DBT_DIR,
        "--target-path", str(tmp / "target"), "--log-path", str(tmp / "logs"), *extra,
    ])  # fmt: skip


def _sha(value: str, salt: str = SALT) -> str:
    return hashlib.sha256((salt + value).encode()).hexdigest()


@pytest.fixture
def built(tmp_path, monkeypatch):
    """Synthetic data loaded and built with a known salt."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DUCKDB_PATH", str(tmp_path / "w.duckdb"))
    monkeypatch.setenv("DBT_DUCKDB_PATH", str(tmp_path / "w.duckdb"))
    monkeypatch.setenv("DATA_SOURCE", "synthetic")
    monkeypatch.setenv("PII_SALT", SALT)
    s = load_settings()
    generate(s.source_dir, n_orders=80, seed=51, defects_per_type=0)
    pipeline.main(["ingest"])
    assert _dbt(tmp_path, "build").success
    return s


def _ids(db: Path, sql: str) -> set:
    with duckdb.connect(str(db)) as con:
        return {r[0] for r in con.execute(sql).fetchall()}


def _marts(db: Path) -> dict[str, list[str]]:
    with duckdb.connect(str(db)) as con:
        tables = [r[0] for r in con.execute(
            "select table_name from information_schema.tables where table_schema = 'marts'"
        ).fetchall()]  # fmt: skip
        return {
            t: [str(v) for row in con.execute(f"select * from marts.{t}").fetchall() for v in row]
            for t in tables
        }


def test_no_original_personal_value_reaches_any_mart(built):
    src = built.source_dir
    customers = _rows(src / "olist_customers_dataset.csv")
    reviews = _rows(src / "olist_order_reviews_dataset.csv")
    originals = {c["customer_unique_id"] for c in customers} | {c["customer_id"] for c in customers}
    comments = {r["review_comment_message"] for r in reviews if r["review_comment_message"]}
    sellers = _rows(src / "olist_sellers_dataset.csv")
    zips = {c["customer_zip_code_prefix"].zfill(5) for c in customers}
    zips |= {s["seller_zip_code_prefix"].zfill(5) for s in sellers}
    assert originals and comments and zips  # the sample has something to leak
    values = {v for vals in _marts(built.duckdb_path).values() for v in vals}
    assert not values & originals
    assert not values & comments
    assert not values & zips


def test_hash_is_salted_sha256_and_stable(built, tmp_path):
    customers = _rows(built.source_dir / "olist_customers_dataset.csv")
    db = built.duckdb_path
    dim = _ids(db, "select customer_unique_id from marts.dim_customer")
    zips = _ids(db, "select zip_code_prefix from marts.dim_customer")
    with duckdb.connect(str(db)) as con:
        fct = con.execute("select customer_id, customer_unique_id from marts.fct_orders").fetchall()
        coords = con.execute("select latitude, longitude from marts.dim_customer").fetchall()
    by_id = {c["customer_id"]: c["customer_unique_id"] for c in customers}
    hashed_ids = {_sha(cid): uid for cid, uid in by_id.items()}
    for customer_id, unique_id in fct:  # same person -> same hash, in every table
        assert customer_id in hashed_ids
        assert unique_id == _sha(hashed_ids[customer_id])
        assert unique_id in dim
    assert {len(z) for z in zips} == {3}
    assert all(round(v, 2) == v for pair in coords for v in pair if v is not None)
    assert any(v is not None for pair in coords for v in pair)


def test_other_salt_gives_other_hashes(built, tmp_path, monkeypatch):
    before = _ids(built.duckdb_path, "select customer_unique_id from marts.dim_customer")
    monkeypatch.setenv("PII_SALT", "another-salt-fedcba9876543210")
    # run, not build: the fact tables still hold the old hashes, so the relationship tests
    # between them would (rightly) fail
    assert _dbt(tmp_path, "run", "--select", "dim_customer").success
    after = _ids(built.duckdb_path, "select customer_unique_id from marts.dim_customer")
    assert len(after) == len(before) and not after & before


@pytest.mark.parametrize("salt", ["", "generate-with-make-setup", "short-salt"])
def test_real_data_without_proper_salt_stops_dbt(tmp_path, monkeypatch, salt):
    monkeypatch.setenv("DBT_DUCKDB_PATH", str(tmp_path / "w.duckdb"))
    monkeypatch.setenv("DATA_SOURCE", "olist")
    monkeypatch.setenv("PII_SALT", salt)
    res = _dbt(tmp_path, "compile", "--select", "dim_customer")
    assert not res.success
    assert "PII_SALT" in str(res.exception or res.result)


def test_real_data_without_salt_stops_before_any_model(tmp_path, monkeypatch):
    # stg_customers has no PII policy: only the on-run-start hook can stop it
    monkeypatch.setenv("DBT_DUCKDB_PATH", str(tmp_path / "w.duckdb"))
    monkeypatch.setenv("DATA_SOURCE", "olist")
    monkeypatch.setenv("PII_SALT", "")
    res = _dbt(tmp_path, "run", "--select", "stg_customers")
    assert not res.success
    assert "PII_SALT" in str(res.exception or res.result)
    with duckdb.connect(str(tmp_path / "w.duckdb")) as con:
        built = con.execute("select count(*) from information_schema.tables").fetchone()[0]
    assert built == 0


@pytest.mark.parametrize("salt", ["", "generate-with-make-setup"])
def test_synthetic_data_runs_without_salt(tmp_path, monkeypatch, salt):
    monkeypatch.setenv("DBT_DUCKDB_PATH", str(tmp_path / "w.duckdb"))
    monkeypatch.setenv("DATA_SOURCE", "synthetic")
    monkeypatch.setenv("PII_SALT", salt)
    assert _dbt(tmp_path, "compile", "--select", "dim_customer").success


@pytest.mark.parametrize(
    ("sql", "failing_test"),
    [
        # an original id instead of its hash
        ("update marts.dim_customer set customer_unique_id = (select customer_unique_id "
         "from intermediate.int_customers limit 1) where rowid = 0", "pii_policy_dim_customer"),
        ("update marts.dim_customer set customer_unique_id = (select customer_unique_id "
         "from intermediate.int_customers limit 1) where rowid = 0", "not_in_relation"),
        # the full zip prefix
        ("update marts.dim_seller set zip_code_prefix = '01310'", "pii_policy_dim_seller"),
        # precise coordinates
        ("update marts.dim_customer set latitude = latitude + 0.001234", "pii_policy_dim_customer"),
        # the dropped free text is back
        ("alter table marts.fct_orders add column review_comment_message varchar",
         "pii_policy_fct_orders"),
    ],
)  # fmt: skip
def test_dbt_pii_tests_catch_a_leak(built, tmp_path, sql, failing_test):
    with duckdb.connect(str(built.duckdb_path)) as con:
        con.execute(sql)
    res = _dbt(tmp_path, "test", "--select", "marts")
    failed = {r.node.name for r in res.result if r.status in ("fail", "error")}
    assert any(name.startswith(failing_test) for name in failed), failed


# ---- make setup: .env and its salt ---------------------------------------------------------


def test_setup_creates_env_with_random_salt(tmp_path):
    example = tmp_path / ".env.example"
    example.write_text("DATA_SOURCE=synthetic\nPII_SALT=generate-with-make-setup\n")
    env = tmp_path / ".env"
    assert envfile.ensure_pii_salt(env, example) == "created"
    first = env.read_text()
    salt = [x for x in first.splitlines() if x.startswith("PII_SALT=")][0].split("=", 1)[1]
    assert len(salt) == 64 and salt != envfile.PLACEHOLDER
    assert "DATA_SOURCE=synthetic" in first
    other = tmp_path / "other.env"
    envfile.ensure_pii_salt(other, example)
    assert other.read_text() != first  # random, not a fixed value


def test_setup_keeps_an_existing_salt(tmp_path):
    env = tmp_path / ".env"
    env.write_text("PII_SALT=my-own-salt-1234567890\n")
    assert envfile.ensure_pii_salt(env, tmp_path / "missing.example") == "kept"
    assert env.read_text() == "PII_SALT=my-own-salt-1234567890\n"


@pytest.mark.parametrize("content", ["DATA_SOURCE=olist\n", "PII_SALT=\nX=1\n"])
def test_setup_fills_missing_or_empty_salt(tmp_path, content):
    env = tmp_path / ".env"
    env.write_text(content)
    assert envfile.ensure_pii_salt(env, tmp_path / "missing.example") == "generated"
    salts = [x for x in env.read_text().splitlines() if x.startswith("PII_SALT=")]
    assert len(salts) == 1 and len(salts[0]) == len("PII_SALT=") + 64
