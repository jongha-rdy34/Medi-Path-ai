"""T50 data: AI Hub '증상' answers -> masked text + HIRA department label, split by disease."""

import json

from build_symptom_texts import (
    MASK,
    build_examples,
    group_split,
    mask_disease,
    name_variants,
)


def answer(kor, eng, departments, intention="증상", intro="", body=""):
    return {
        "disease_name": {"kor": kor, "eng": eng},
        "disease_category": "x",
        "department": departments,
        "intention": intention,
        "answer": {"intro": intro, "body": body, "conclusion": "결론 문장"},
    }


def test_disease_names_and_common_variants_are_masked():
    text = (
        "심근경색증은 가슴이 아픕니다. 심근 경색 증상으로 식은땀이 납니다. "
        "Myocardial infarction(MI)에서는 myocardial infarction 환자가 많습니다. 심근경색이 의심되면"
    )

    masked = mask_disease(text, "심근경색증", "Myocardial infarction")

    for v in name_variants("심근경색증", "Myocardial infarction"):
        assert v.lower() not in masked.lower(), v
    assert "가슴이 아픕니다" in masked and masked.count(MASK) >= 4


def test_parenthesised_names_are_masked_both_ways():
    masked = mask_disease("치핵은 흔합니다. 치질도 같은 말입니다.", "치핵(치질)", "Hemorrhoids")

    assert "치핵" not in masked and "치질" not in masked


def test_examples_keep_only_symptom_answers_with_mappable_departments(tmp_path):
    hira = {"순환기내과": "01", "피부과": "14"}
    docs = [
        answer("고혈압", "Hypertension", ["순환기내과"], intro="고혈압은", body="두통이 있습니다"),
        answer("고혈압", "Hypertension", ["순환기내과"], intention="치료"),
        answer(
            "여드름", "Acne", ["한방피부과", "피부과"], body="여드름이 납니다"
        ),  # first unmapped
        answer("이상한병", "Odd", ["알수없는과"], body="증상"),
    ]
    for i, d in enumerate(docs):
        (tmp_path / f"{i}.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")

    examples, stats = build_examples(tmp_path, hira)

    assert [(e["disease"], e["label"]) for e in examples] == [("고혈압", "01"), ("여드름", "14")]
    assert examples[0]["text"] == f"{MASK}은 두통이 있습니다"
    assert "결론" not in examples[0]["text"]  # conclusion is optional and off by default
    assert stats["not_symptom"] == 1 and stats["unmapped_department"] == 1


def test_split_keeps_each_disease_on_one_side_and_is_seeded():
    examples = [
        {"disease": f"d{i}", "label": "01" if i < 6 else "14", "text": "t"}
        for i in range(10)
        for _ in range(3)
    ]

    train, val, info = group_split(examples, seed=42, val_share=0.2, min_diseases=2)
    again = group_split(examples, seed=42, val_share=0.2, min_diseases=2)

    assert {e["disease"] for e in train}.isdisjoint({e["disease"] for e in val})
    assert {e["label"] for e in val} == {"01", "14"}  # every kept label is in validation
    assert (train, val) == again[:2]
    assert info["kept_labels"] == ["01", "14"]


def test_labels_with_too_few_diseases_are_dropped_and_reported():
    examples = [{"disease": "only", "label": "12", "text": "t"}] * 5 + [
        {"disease": f"d{i}", "label": "01", "text": "t"} for i in range(4)
    ]

    train, val, info = group_split(examples, seed=1, val_share=0.25, min_diseases=2)

    assert all(e["label"] == "01" for e in train + val)
    assert info["dropped_labels"] == {"12": {"diseases": 1, "examples": 5}}


def test_examples_from_split_zip_parts_match_the_folder(tmp_path):
    import zipfile

    hira = {"순환기내과": "01", "피부과": "14"}
    docs = [
        answer("고혈압", "Hypertension", ["순환기내과"], intro="고혈압은", body="두통이 있습니다"),
        answer("여드름", "Acne", ["피부과"], body="여드름이 납니다"),
        answer("여드름", "Acne", ["피부과"], intention="치료"),
    ]
    folder = tmp_path / "folder"
    folder.mkdir()
    whole = tmp_path / "VL.zip"
    with zipfile.ZipFile(whole, "w", zipfile.ZIP_DEFLATED) as zf:
        for i, d in enumerate(docs):
            text = json.dumps(d, ensure_ascii=False)
            (folder / f"{i}.json").write_text(text, encoding="utf-8")
            zf.writestr(f"VL/{i}.json", text)
    data = whole.read_bytes()
    size = -(-len(data) // 3)
    for i in range(3):
        (tmp_path / f"VL.zip.part{i}").write_bytes(data[i * size : (i + 1) * size])

    assert build_examples(tmp_path / "VL.zip.part0", hira) == build_examples(folder, hira)
