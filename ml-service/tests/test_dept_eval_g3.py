"""v1.2 G3: extraction with the expanded dictionary draft, and its report (no real API)."""

import json
from types import SimpleNamespace

import pytest

from llm import provider as provider_mod
from llm.dept_eval import collect, extract_report
from llm.gemini import GeminiProvider

DRAFT = (
    "symptom_id,name_ko,synonyms_ko,source,kaggle_columns,note\n"
    "headache,두통,머리가 아픔,v1.1,headache,\n"
    "family_history,가족력,,v1.1,,\n"
    "ringing_in_ear,이명,귀에서 삐 소리,kaggle773,ringing in ear,\n"
)


def provider(**kw):
    return GeminiProvider(
        client=SimpleNamespace(models=None),
        model="m",
        fallback_model="f",
        vocab={"headache": "두통"},
        **kw,
    )


def test_use_vocab_loads_the_draft_without_risk_factors_and_records_the_source(tmp_path):
    path = tmp_path / "draft.csv"
    path.write_text(DRAFT, encoding="utf-8")
    p = provider()
    collect.use_vocab(p, path)
    assert set(p.vocab) == {"headache", "ringing_in_ear"}
    assert p.vocab["ringing_in_ear"] == "이명 (귀에서 삐 소리)"
    assert p.vocab_source == path


def test_the_dictionary_in_use_is_part_of_the_version(tmp_path):
    path = tmp_path / "draft.csv"
    path.write_text(DRAFT, encoding="utf-8")
    base = provider(candidate_k=30)
    service = collect.arm_version(base, "e0")
    expanded = provider(candidate_k=30)
    collect.use_vocab(expanded, path)
    assert collect.arm_version(expanded, "e0") != service

    # Without an override the service dictionary is hashed, as before (G1 keys stay valid).
    explicit = provider(candidate_k=30)
    explicit.vocab_source = provider_mod.SYMPTOMS_CSV
    assert collect.arm_version(explicit, "e0") == service

    k50 = provider(candidate_k=50)
    collect.use_vocab(k50, path)
    assert collect.arm_version(k50, "e0") != collect.arm_version(expanded, "e0")


def write_run(folder, rows, k=30):
    folder.mkdir(parents=True)
    header = {"arm": "e0", "version": "v", "model": "m", "candidate_k": k, "vocab": "draft"}
    (folder / "run.json").write_text(json.dumps([header]), encoding="utf-8")
    with (folder / "responses.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({"arm": "e0", "version": "v", "status": "ok", **r}) + "\n")


def answer(case, rep, symptoms, dropped=None, suspected=False, model="m", latency=1.0):
    return {
        "case_id": case,
        "rep": rep,
        "served_model": model,
        "latency_s": latency,
        "response": {
            "symptoms": [{"symptom_id": s} for s in symptoms],
            "emergency_suspected": suspected,
            "dropped": dropped or {},
        },
    }


CASES = [
    {"id": "A", "field": "내과", "text": "-", "primary": "01", "allowed": [], "emergency": False},
    {"id": "B", "field": "응급", "text": "-", "primary": "24", "allowed": [], "emergency": True},
]


def test_report_metrics(tmp_path):
    rows = [
        answer("A", 1, ["headache", "ringing_in_ear"], {"evidence_not_in_input": 1}),
        answer("A", 2, ["headache", "ringing_in_ear"]),
        answer("A", 3, [], {"evidence_missing": 2}, model="f"),
        answer("B", 1, ["chest_pain"]),
        answer("B", 2, [], suspected=True),
        answer("B", 3, []),
    ]
    write_run(tmp_path / "g3", rows)
    out = extract_report.summarize(tmp_path / "g3", CASES, base_ids={"headache", "chest_pain"})
    assert out["answers"] == 6
    assert out["zero_symptom_rate"] == pytest.approx(3 / 6)
    assert out["mean_symptoms"] == pytest.approx(5 / 6)
    # kept 5, dropped for evidence 3
    assert out["evidence_pass_rate"] == pytest.approx(5 / 8)
    assert out["new_id_share"] == pytest.approx(2 / 5)
    assert out["fallback_answers"] == 1
    assert out["same_set_all_reps"] == pytest.approx(0 / 2)
    # B: rules fire in 1 of 3 answers (chest_pain), rules OR LLM in 2 of 3
    assert out["emergency"]["rule_hit_answers"] == "1/3"
    assert out["emergency"]["rule_or_llm_majority"] == "1/1"
    assert out["emergency"]["over_answers"] == "0/3"
    assert out["candidate_k"] == 30


def test_report_writes_ids_and_numbers_only(tmp_path):
    write_run(tmp_path / "g3", [answer("A", 1, ["headache"])])
    extract_report.main(["--cases", str(tmp_path / "c.jsonl"), str(tmp_path / "g3"),
                         "--out", str(tmp_path / "rep")], cases=CASES)  # fmt: skip
    md = (tmp_path / "rep" / "extract.md").read_text(encoding="utf-8")
    data = json.loads((tmp_path / "rep" / "extract.json").read_text(encoding="utf-8"))
    assert "g3" in md and data[0]["answers"] == 1
    assert "evidence" not in json.dumps(data).replace("evidence_pass_rate", "")
