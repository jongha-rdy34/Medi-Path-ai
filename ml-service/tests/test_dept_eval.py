"""v1.2 department evaluation collector (G1·G2): fake Gemini client only, never the real API."""

import hashlib
import json
import zipfile
from types import SimpleNamespace

import pytest
from google.genai import errors

from llm.dept_eval import cases as cases_mod
from llm.dept_eval import collect, direct
from llm.gemini import GeminiProvider

VOCAB = {"high_fever": "고열", "cough": "기침", "headache": "두통"}
CASES = [
    {"id": "X1", "field": "내과", "text": "열이 나고 기침해요", "primary": "01", "allowed": ["23"],
     "emergency": False},
    {"id": "X2", "field": "신경과", "text": "머리가 아파요", "primary": "02", "allowed": [],
     "emergency": False},
]  # fmt: skip

EXTRACT_REPLY = json.dumps(
    {
        "symptoms": [{"symptom_id": "high_fever", "evidence": "열이 나고"}],
        "emergency_suspected": False,
    }
)
DIRECT_REPLY = json.dumps({"primary": "01", "alternatives": ["23"], "emergency": False})


class FakeModels:
    """Replies in order; a reply may be an exception or a callable(model) -> text."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def generate_content(self, model, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        reply = self.replies.pop(0) if self.replies else EXTRACT_REPLY
        if isinstance(reply, Exception):
            raise reply
        usage = SimpleNamespace(prompt_token_count=10, candidates_token_count=5)
        return SimpleNamespace(text=reply, usage_metadata=usage)


def limited():
    return errors.ClientError(429, {"error": {"code": 429, "message": "quota"}})


def overloaded():
    return errors.ServerError(503, {"error": {"code": 503, "message": "busy"}})


class Clock:
    def __init__(self):
        self.now = 0.0
        self.slept = []

    def time(self):
        return self.now

    def sleep(self, s):
        self.slept.append(s)
        self.now += s


def make(replies, fallback="fake-fallback"):
    fake = FakeModels(replies)
    provider = GeminiProvider(
        client=SimpleNamespace(models=fake),
        model="fake-primary",
        fallback_model=fallback,
        vocab=VOCAB,
        max_retries=1,
        retry_sleep=0,
    )
    return provider, fake


def run(tmp_path, arm, replies, *, cases=CASES, reps=3, max_calls=300, redact=False, **kw):
    provider, fake = make(replies, **{k: kw.pop(k) for k in ("fallback",) if k in kw})
    clock = Clock()
    summary = collect.collect(
        provider,
        arm=arm,
        cases=cases,
        reps=reps,
        out=tmp_path,
        max_calls=max_calls,
        sleep_s=4.5,
        redact=redact,
        clock=clock.time,
        sleep=clock.sleep,
        **kw,
    )
    return summary, fake, clock


def records(tmp_path):
    return [
        json.loads(line)
        for line in (tmp_path / "responses.jsonl").read_text(encoding="utf-8").splitlines()
    ]


def test_every_case_is_asked_once_per_repeat_and_the_repeat_is_part_of_the_key(tmp_path):
    summary, fake, _ = run(tmp_path, "e0", [EXTRACT_REPLY] * 6)

    assert len(fake.calls) == 6  # 2 cases x 3 repeats, same text never served from a cache
    rows = records(tmp_path)
    assert sorted((r["case_id"], r["rep"]) for r in rows) == [
        ("X1", 1), ("X1", 2), ("X1", 3), ("X2", 1), ("X2", 2), ("X2", 3)
    ]  # fmt: skip
    assert len({r["key"] for r in rows}) == 6
    assert summary["done"] == 6 and summary["calls_this_run"] == 6


def test_repeats_run_in_order_so_a_stopped_run_has_whole_rounds(tmp_path):
    run(tmp_path, "e0", [EXTRACT_REPLY] * 6)

    assert [(r["rep"], r["case_id"]) for r in records(tmp_path)][:3] == [
        (1, "X1"), (1, "X2"), (2, "X1")
    ]  # fmt: skip


def test_a_second_run_resumes_and_calls_nothing_for_finished_items(tmp_path, capsys):
    run(tmp_path, "e0", [EXTRACT_REPLY] * 2, reps=1)
    summary, fake, _ = run(tmp_path, "e0", [EXTRACT_REPLY] * 4, reps=3)

    assert len(fake.calls) == 4  # repeats 2 and 3 only
    assert "planned API calls: 4" in capsys.readouterr().out
    assert summary["done"] == 6


def test_planned_calls_are_printed_before_any_call(tmp_path, capsys):
    provider, fake = make([])
    planned = collect.plan(provider, "e1", CASES, reps=3, out=tmp_path)

    assert planned == 6 and fake.calls == []


def test_the_record_keeps_the_model_that_answered_and_counts_fallbacks(tmp_path):
    # X1 r1: primary 429 -> fallback answers; the rest: primary answers.
    summary, _, _ = run(tmp_path, "e1", [limited(), DIRECT_REPLY, DIRECT_REPLY], reps=1)

    rows = records(tmp_path)
    assert [r["served_model"] for r in rows] == ["fake-fallback", "fake-primary"]
    assert summary["fallback_responses"] == 1
    assert summary["calls_this_run"] == 3  # the failed 429 attempt counts as a call


def test_max_calls_counts_retries_and_stops_the_run(tmp_path):
    # 503, its retry, then the fallback: 3 calls for the first item; a cap of 4 leaves the third undone.
    summary, fake, _ = run(
        tmp_path, "e0", [overloaded(), overloaded(), EXTRACT_REPLY, EXTRACT_REPLY], reps=2,
        max_calls=4,
    )  # fmt: skip

    assert len(fake.calls) == 4
    assert summary["stopped"] == "max_calls"
    assert summary["done"] == 2


def test_the_call_count_is_kept_across_runs_in_the_same_folder(tmp_path):
    run(tmp_path, "e0", [EXTRACT_REPLY] * 2, reps=1, max_calls=3)
    summary, fake, _ = run(tmp_path, "e1", [DIRECT_REPLY] * 2, reps=1, max_calls=3)

    assert len(fake.calls) == 1 and summary["stopped"] == "max_calls"
    assert json.loads((tmp_path / "calls.json").read_text())["calls"] == 3


def test_repeated_429_stops_the_run(tmp_path):
    summary, fake, _ = run(tmp_path, "e0", [limited()] * 10, reps=3)

    assert summary["stopped"] == "429_streak"
    assert len(fake.calls) == collect.MAX_429_STREAK
    assert summary["done"] == 0


def test_calls_are_at_least_four_seconds_apart(tmp_path):
    _, _, clock = run(tmp_path, "e0", [EXTRACT_REPLY] * 4, reps=2)

    assert clock.slept and min(clock.slept) >= collect.MIN_SLEEP_S


def test_sleep_below_four_seconds_is_raised_to_four(tmp_path):
    provider, _ = make([EXTRACT_REPLY] * 2)
    clock = Clock()
    collect.collect(
        provider, arm="e0", cases=CASES, reps=1, out=tmp_path, max_calls=10, sleep_s=1.0,
        redact=False, clock=clock.time, sleep=clock.sleep,
    )  # fmt: skip

    assert clock.slept == [collect.MIN_SLEEP_S]


def test_a_failed_item_is_recorded_without_text_and_retried_next_time(tmp_path):
    bad = errors.ClientError(400, {"error": {"code": 400, "message": "bad"}})
    summary, _, _ = run(tmp_path, "e0", [bad, EXTRACT_REPLY], reps=1, fallback=None)

    assert summary["errors"] == 1 and summary["done"] == 1
    summary2, fake2, _ = run(tmp_path, "e0", [EXTRACT_REPLY], reps=1)
    assert len(fake2.calls) == 1 and summary2["done"] == 2


def test_e0_uses_the_service_extraction_and_keeps_the_response(tmp_path):
    run(tmp_path, "e0", [EXTRACT_REPLY], cases=CASES[:1], reps=1)

    row = records(tmp_path)[0]
    assert row["response"]["symptoms"] == [{"symptom_id": "high_fever", "evidence": "열이 나고"}]
    assert row["response"]["emergency_suspected"] is False
    assert row["raw"]["symptoms"][0]["symptom_id"] == "high_fever"


def test_e1_sends_the_sentence_and_the_code_table_at_temperature_zero(tmp_path):
    _, fake, _ = run(tmp_path, "e1", [DIRECT_REPLY], cases=CASES[:1], reps=1)

    call = fake.calls[0]
    assert call["contents"] == CASES[0]["text"]
    assert call["config"].temperature == 0
    assert "49 치과" in call["config"].system_instruction
    assert records(tmp_path)[0]["response"] == {
        "primary": "01", "alternatives": ["23"], "emergency": False, "parsed": True
    }  # fmt: skip


def test_e1_prompt_is_frozen():
    # Fixed before G2 (2026-12-23). Changing it means a new arm, not an edit after results.
    digest = hashlib.sha256(direct.DIRECT_INSTRUCTION.encode("utf-8")).hexdigest()

    assert digest == direct.DIRECT_INSTRUCTION_SHA256


@pytest.mark.parametrize(
    ("text", "want"),
    [
        (DIRECT_REPLY, {"primary": "01", "alternatives": ["23"], "emergency": False}),
        # unknown and duplicate alternatives dropped, the primary never repeated, at most two
        ('{"primary":"05","alternatives":["05","99","21","21","09","11"],"emergency":false}',
         {"primary": "05", "alternatives": ["21", "09"], "emergency": False}),
        ('{"primary":"5","alternatives":[],"emergency":true}',
         {"primary": "05", "alternatives": [], "emergency": True}),
        ('{"primary":"77","alternatives":["01"],"emergency":false}',
         {"primary": None, "alternatives": ["01"], "emergency": False}),
        ("not json", {"primary": None, "alternatives": [], "emergency": False}),
    ],
)  # fmt: skip
def test_e1_answer_parsing(text, want):
    got = direct.parse(text, direct.department_codes())

    assert {k: got[k] for k in want} == want
    assert got["parsed"] is (text != "not json")


def test_redacted_runs_keep_no_text_anywhere(tmp_path, capsys):
    run(tmp_path, "e0", [EXTRACT_REPLY] * 2, reps=1, redact=True)
    run(tmp_path, "e1", ["not json: 열이 나고"] * 2, reps=1, redact=True)

    written = "".join(p.read_text(encoding="utf-8") for p in tmp_path.iterdir())
    printed = capsys.readouterr().out
    for case in CASES:
        for chunk in (case["text"], case["text"][:4]):
            assert chunk not in written and chunk not in printed
    assert "열이 나고" not in written  # the evidence span
    assert all(r["redacted"] for r in json.loads((tmp_path / "run.json").read_text()))


def test_dev_set_file():
    rows = cases_mod.load(cases_mod.DEV_CASES)

    assert len(rows) == 50 and len({r["id"] for r in rows}) == 50
    assert len({r["field"] for r in rows}) == 12
    assert sum(r["emergency"] for r in rows) == 6
    assert all(r["primary"] == "24" for r in rows if r["emergency"])
    codes = direct.department_codes()
    assert all(r["primary"] in codes and set(r["allowed"]) <= codes for r in rows)


def _xlsx(path, rows):
    """Minimal workbook: one sheet named 잠금용100, inline strings."""

    def cell(ref, v):
        return f'<c r="{ref}" t="inlineStr"><is><t>{v}</t></is></c>'

    body = "".join(
        f'<row r="{i}">' + "".join(cell(f"{col}{i}", v) for col, v in r.items()) + "</row>"
        for i, r in enumerate(rows, 1)
    )
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(
            "xl/workbook.xml",
            f'<workbook {ns} {rel}><sheets><sheet name="잠금용100" sheetId="1" r:id="rId1"/>'
            "</sheets></workbook>",
        )
        z.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Target="worksheets/sheet1.xml" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet"/>'
            "</Relationships>",
        )
        z.writestr(
            "xl/worksheets/sheet1.xml", f"<worksheet {ns}><sheetData>{body}</sheetData></worksheet>"
        )


def test_xlsx_sheet_converts_to_cases_without_printing_text(tmp_path, capsys):
    header = {"A": "번호", "B": "분야", "C": "문장", "D": "1순위 코드", "F": "허용 코드",
              "G": "위급(Y/N)"}  # fmt: skip
    src = tmp_path / "locked.xlsx"
    _xlsx(
        src,
        [
            header,
            {"A": "T001", "B": "내과", "C": "배가 살살 아파요", "D": "1", "F": "23, 4",
             "G": "N"},
            {"A": "T002", "B": "외과·외상", "C": "피가 안 멈춰요", "D": "24", "G": "y"},
            {"A": "T003", "B": "내과"},  # not written yet: skipped
        ],
    )  # fmt: skip
    out = tmp_path / "locked.jsonl"

    cases_mod.convert(src, "잠금용100", out)

    rows = cases_mod.load(out)
    assert rows == [
        {"id": "T001", "field": "내과", "text": "배가 살살 아파요", "primary": "01",
         "allowed": ["23", "04"], "emergency": False},
        {"id": "T002", "field": "외과·외상", "text": "피가 안 멈춰요", "primary": "24",
         "allowed": [], "emergency": True},
    ]  # fmt: skip
    printed = capsys.readouterr().out
    assert "2" in printed and "배가" not in printed and "피가" not in printed


def test_xlsx_rejects_unknown_codes(tmp_path):
    src = tmp_path / "bad.xlsx"
    _xlsx(
        src,
        [
            {"A": "번호", "B": "분야", "C": "문장", "D": "1순위 코드", "F": "허용 코드",
             "G": "위급(Y/N)"},
            {"A": "T001", "B": "내과", "C": "x", "D": "77", "G": "N"},
        ],
    )  # fmt: skip

    with pytest.raises(SystemExit, match="T001"):
        cases_mod.convert(src, "잠금용100", tmp_path / "o.jsonl")


def test_env_file_sets_only_llm_names_and_never_overrides(tmp_path, monkeypatch, capsys):
    env = tmp_path / ".env"
    env.write_text(
        "GEMINI_API_KEY='secret-value'\nGOOGLE_GEMINI_BASE_URL=https://proxy.example\n"
        "POSTGRES_PASSWORD=pw\nGEMINI_MODEL=keep-me\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_GEMINI_BASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)
    monkeypatch.setenv("GEMINI_MODEL", "from-shell")

    loaded = collect.load_env_file(env)

    import os

    assert os.environ["GEMINI_API_KEY"] == "secret-value"
    assert os.environ["GEMINI_MODEL"] == "from-shell"
    assert "POSTGRES_PASSWORD" not in os.environ
    assert loaded == ["GEMINI_API_KEY", "GOOGLE_GEMINI_BASE_URL"]
    assert "secret-value" not in capsys.readouterr().out


def test_a_second_run_on_the_same_folder_is_refused_while_one_is_running(tmp_path):
    # G1 and G2 run at once in two terminals each kept their own call count (2026-12-23).
    (tmp_path / collect.LOCK).write_text("busy")

    with pytest.raises(SystemExit, match="already running"):
        run(tmp_path, "e0", [EXTRACT_REPLY] * 2, reps=1)


def test_the_lock_is_removed_when_a_run_ends(tmp_path):
    run(tmp_path, "e0", [EXTRACT_REPLY] * 2, reps=1)

    assert not (tmp_path / collect.LOCK).exists()
