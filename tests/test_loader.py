"""Loader: robust reading, nothing lost, idempotent replace, atomic failure."""

import duckdb
import pytest

from ecommerce_elt import loader
from ecommerce_elt.sources.olist import TABLE_BY_NAME

SELLERS = TABLE_BY_NAME["sellers"]
HEADER = ",".join(SELLERS.columns)


@pytest.fixture
def con():
    c = duckdb.connect()
    loader.ensure_schema(c)
    yield c
    c.close()


def _write(tmp_path, text: str, encoding="utf-8", name="sellers.csv"):
    path = tmp_path / name
    path.write_bytes(text.encode(encoding))
    return path


def _raw(con, cols="seller_id, seller_city"):
    return con.execute(f"select {cols} from raw.sellers order by _row_number").fetchall()


def _rejected(con):
    return con.execute(
        "select _row_number, reason, raw_line from raw._rejected order by _row_number"
    ).fetchall()


def test_utf8_comma(con, tmp_path):
    p = _write(tmp_path, f"{HEADER}\ns1,01001,sao paulo,SP\ns2,20000,rio,RJ\n")
    r = loader.load_file(con, p, "sellers", "b1")
    assert (r.status, r.rows_read, r.rows_loaded, r.rows_rejected) == ("loaded", 2, 2, 0)
    assert _raw(con) == [("s1", "sao paulo"), ("s2", "rio")]


def test_semicolon_and_latin1_and_bom(con, tmp_path):
    text = "\ufeff" + HEADER.replace(",", ";") + "\ns1;01001;São Paulo;SP\n"
    p = _write(tmp_path, text.replace("\ufeff", ""), encoding="latin-1")
    r = loader.load_file(con, p, "sellers", "b1")
    assert r.rows_loaded == 1
    assert _raw(con) == [("s1", "São Paulo")]
    log = con.execute("select encoding, delimiter, message from audit.load_log").fetchone()
    assert log[:2] == ("latin-1", ";")
    assert "Latin-1" in log[2]  # a non-UTF-8 file is never decoded silently
    p2 = _write(tmp_path, text, name="bom.csv")  # UTF-8 with BOM
    loader.load_file(con, p2, "sellers", "b2")
    assert con.execute("select seller_city from raw.sellers where _batch_id='b2'").fetchone() == (
        "São Paulo",
    )


def test_values_are_kept_as_text_and_empty_becomes_null(con, tmp_path):
    p = _write(tmp_path, f'{HEADER}\ns1,01001,,SP\ns2,"0,50","a, b",RJ\n')
    loader.load_file(con, p, "sellers", "b1")
    assert _raw(con, "seller_zip_code_prefix, seller_city") == [("01001", None), ("0,50", "a, b")]


def test_multiline_quoted_field_is_preserved(con, tmp_path):
    p = _write(tmp_path, f'{HEADER}\ns1,01001,"linha 1\nlinha 2",SP\n')
    loader.load_file(con, p, "sellers", "b1")
    assert _raw(con) == [("s1", "linha 1\nlinha 2")]


def test_broken_rows_go_to_rejected_with_reason(con, tmp_path):
    p = _write(tmp_path, f"{HEADER}\ns1,01001,x,SP\ns2,01001,SP\n\ns3,1,y,SP,extra\ns4,2,z,RJ\n")
    r = loader.load_file(con, p, "sellers", "b1")
    assert (r.rows_read, r.rows_loaded, r.rows_rejected) == (4, 2, 2)
    assert _rejected(con) == [
        (2, "wrong_field_count: got 3, expected 4", "s2,01001,SP"),
        (3, "wrong_field_count: got 5, expected 4", "s3,1,y,SP,extra"),
    ]
    assert con.execute("select blank_lines from audit.load_log").fetchone() == (1,)
    assert [
        n for (n,) in con.execute("select _row_number from raw.sellers order by 1").fetchall()
    ] == [1, 4]


def test_header_mismatch_rejects_every_row(con, tmp_path):
    p = _write(tmp_path, "id,zip,city,uf\ns1,01001,x,SP\ns2,2,y,RJ\n")
    r = loader.load_file(con, p, "sellers", "b1")
    assert (r.rows_loaded, r.rows_rejected) == (0, 2)
    assert all(reason.startswith("header_mismatch") for _, reason, _ in _rejected(con))


@pytest.mark.parametrize("text", ["", f"{HEADER}\n"])
def test_empty_and_header_only(con, tmp_path, text):
    r = loader.load_file(con, _write(tmp_path, text), "sellers", "b1")
    assert (r.status, r.rows_read, r.rows_loaded) == ("loaded", 0, 0)
    assert (r.message is not None) == (text == "")


def test_same_file_twice_is_unchanged_and_not_duplicated(con, tmp_path):
    p = _write(tmp_path, f"{HEADER}\ns1,01001,x,SP\n")
    loader.load_file(con, p, "sellers", "b1")
    r = loader.load_file(con, p, "sellers", "b1")
    assert r.status == "unchanged"
    assert len(_raw(con)) == 1


def test_changed_file_replaces_the_batch(con, tmp_path):
    p = _write(tmp_path, f"{HEADER}\ns1,01001,x,SP\ns2,bad\n")
    loader.load_file(con, p, "sellers", "b1")
    loader.load_file(con, _write(tmp_path, f"{HEADER}\ns9,9,z,RJ\n", name="other.csv"),
                     "sellers", "b2")  # fmt: skip
    p = _write(tmp_path, f"{HEADER}\ns1,01001,x,SP\ns2,02002,y,RJ\ns3,3,w,MG\n")
    r = loader.load_file(con, p, "sellers", "b1")
    assert (r.status, r.rows_replaced, r.rows_loaded) == ("loaded", 1, 3)
    assert sorted(_raw(con, "seller_id")) == [("s1",), ("s2",), ("s3",), ("s9",)]
    assert _rejected(con) == []  # old rejects of b1 were replaced too


def test_force_reloads_unchanged_file(con, tmp_path):
    p = _write(tmp_path, f"{HEADER}\ns1,01001,x,SP\n")
    loader.load_file(con, p, "sellers", "b1")
    r = loader.load_file(con, p, "sellers", "b1", force=True)
    assert (r.status, r.rows_replaced) == ("loaded", 1)
    assert len(_raw(con)) == 1


def test_failure_rolls_back_and_is_logged(con, tmp_path, monkeypatch):
    loader.load_file(con, _write(tmp_path, f"{HEADER}\ns1,01001,x,SP\n"), "sellers", "b1")
    monkeypatch.setattr(loader, "_insert_rows", lambda *a: None)  # loses the rows
    p = _write(tmp_path, f"{HEADER}\ns7,1,a,SP\ns8,2,b,RJ\n", name="new.csv")
    with pytest.raises(RuntimeError, match="count mismatch"):
        loader.load_file(con, p, "sellers", "b1")
    assert _raw(con, "seller_id") == [("s1",)]  # previous load untouched
    log = con.execute("select status from audit.load_log order by loaded_at").fetchall()
    assert [s for (s,) in log] == ["loaded", "failed"]


def test_audit_columns(con, tmp_path):
    p = _write(tmp_path, f"{HEADER}\ns1,01001,x,SP\ns2,2,y,RJ\n")
    r = loader.load_file(con, p, "sellers", "2018-01-02")
    rows = con.execute(
        "select _batch_id, _load_id, _source_file, length(_file_sha256), _row_number "
        "from raw.sellers order by _row_number"
    ).fetchall()
    assert rows == [("2018-01-02", r.load_id, "sellers.csv", 64, 1),
                    ("2018-01-02", r.load_id, "sellers.csv", 64, 2)]  # fmt: skip
