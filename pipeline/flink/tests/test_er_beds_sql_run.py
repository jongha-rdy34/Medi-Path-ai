"""Run the transform in pipeline/flink/er_beds.sql on local PyFlink (no Kafka, no PostgreSQL).

The Kafka and JDBC tables are swapped for JSON files with the same columns; the INSERT's SELECT is
run as written. Skipped when PyFlink is not installed (CI pipeline job); run locally with
`pip install apache-flink==2.2.1` on Python 3.12 and Java 17+.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import pytest

from flink.tests.test_er_beds_sql import SQL, columns, statements

pyflink = pytest.importorskip("pyflink.table")


def _table(env, name: str, cols: list[str], rows: list[dict], tmp: Path) -> None:
    f = tmp / f"{name}.json"
    f.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", "utf-8")
    schema = ",\n".join(f"`{c}` STRING" for c in cols)
    env.execute_sql(
        f"CREATE TABLE {name} ({schema}) WITH ('connector'='filesystem', 'path'='{f}', "
        "'format'='json')"
    )


def run(tmp_path, lists, beds):
    env = pyflink.TableEnvironment.create(pyflink.EnvironmentSettings.in_batch_mode())
    env.get_config().set("parallelism.default", "1")
    env.get_config().set("table.local-time-zone", "UTC")
    _table(env, "er_list", columns("er_list"), lists, tmp_path)
    _table(env, "er_beds", columns("er_beds"), beds, tmp_path)
    insert = next(s for s in statements() if s.startswith("INSERT INTO emergency_rooms"))
    select = insert[len("INSERT INTO emergency_rooms") :]
    names = columns("emergency_rooms")
    with env.execute_sql(select).collect() as rows:
        return {r[0]: dict(zip(names, r, strict=True)) for r in rows}


LIST = {
    "sido": "서울특별시",
    "collected_at": "2026-12-11T06:00:00+09:00",
    "dutyEmclsName": "권역응급의료센터",
    "dutyAddr": "서울특별시 예시로 1",
    "dutyTel1": "02-000-1000",
    "dutyTel3": "02-000-0001",
    "wgs84Lat": "37.5",
    "wgs84Lon": "127.03",
}
BEDS = {
    "sido": "서울특별시",
    "collected_at": "2026-12-11T14:00:00+09:00",
    "hvec": "14",
    "hvs01": "28",
    "hv28": "3",
    "hvctayn": "Y",
    "hvmriayn": "N1",
    "hvangioayn": "N",
    "hvventiayn": None,
    "hvamyn": "Y",
    "hvidate": "20261211135500",
    "dutyName": "예시센터",
    "dutyTel3": "02-111-0001",
}


@pytest.fixture
def out(tmp_path):
    lists = [
        {"hpid": "E1", "dutyName": "예시센터", **LIST},
        {"hpid": "E2", "dutyName": "과밀센터", **LIST},
        {"hpid": "E3", "dutyName": "병상없음", **LIST, "wgs84Lat": "", "dutyTel3": "02-000-0003"},
        {"hpid": "E4", "dutyName": "만석센터", **LIST},
    ]
    beds = [
        {"hpid": "E1", **BEDS},
        {"hpid": "E2", **BEDS, "hvec": "-39", "hvctayn": ""},
        {"hpid": "E4", **BEDS, "hvec": "0", "hvidate": "bad"},
        {"hpid": "E9", **BEDS},  # beds only, no list row: dropped (no coordinates)
    ]
    return run(tmp_path, lists, beds)


def test_join_keeps_list_rows_and_drops_beds_only(out):
    assert sorted(out) == ["E1", "E2", "E3", "E4"]


def test_numbers_flags_and_status(out):
    e1 = out["E1"]
    assert (e1["beds_available"], e1["beds_total"], e1["pediatric_available"]) == (14, 28, 3)
    assert e1["bed_status"] == "available"
    assert (e1["ct"], e1["mri"], e1["angiography"], e1["ventilator"], e1["ambulance"]) == (
        True, False, False, None, True,
    )  # fmt: skip
    assert (e1["lat"], e1["lng"]) == (37.5, 127.03)
    assert e1["level"] == "권역응급의료센터"
    assert e1["er_phone"] == "02-111-0001"  # the beds feed's ER phone wins
    assert out["E2"]["bed_status"] == "overcrowded" and out["E2"]["beds_available"] == -39
    assert out["E2"]["ct"] is None
    assert out["E4"]["bed_status"] == "full"


def test_no_bed_row_stays_unknown_not_zero(out):
    e3 = out["E3"]
    assert e3["beds_available"] is None and e3["bed_status"] == "unknown"
    assert e3["ct"] is None and e3["bed_updated_at"] is None
    assert e3["lat"] is None  # empty coordinate -> NULL (the API skips it)
    assert e3["er_phone"] == "02-000-0003"


def test_times_become_utc(out):
    assert out["E1"]["bed_updated_at"] == datetime(2026, 12, 11, 4, 55)  # 13:55 KST
    assert out["E1"]["collected_at"] == datetime(2026, 12, 11, 5, 0)  # bed row's 14:00 KST
    assert out["E3"]["collected_at"] == datetime(2026, 12, 10, 21, 0)  # list row's 06:00 KST
    assert out["E4"]["bed_updated_at"] is None  # unparsable hvidate


def test_whole_file_parses_with_placeholders_filled():
    """CREATE TABLE runs (connectors are only loaded when planning the INSERT). SET is SQL-client
    syntax, so it is only checked for its shape here."""
    env = pyflink.TableEnvironment.create(pyflink.EnvironmentSettings.in_streaming_mode())
    filled = re.sub(r"\$\{\w+\}", "x", SQL)
    for s in statements():
        if s.startswith("CREATE"):
            env.execute_sql(re.sub(r"\$\{\w+\}", "x", s))
        elif s.startswith("SET"):
            assert re.fullmatch(r"SET '[\w.-]+' = '[\w.-]+'", s), s
    assert "INSERT INTO emergency_rooms" in filled
    assert set(env.list_tables()) == {"er_list", "er_beds", "emergency_rooms"}
