"""v1.2 caution guidance draft: every guidance key the reviewed mapping uses has text."""

import csv
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
DRAFT = REPO / "ml-service/safety/guidance_draft.yaml"


def test_every_guidance_key_in_the_mapping_has_steps_and_an_er_line():
    doc = yaml.safe_load(DRAFT.read_text(encoding="utf-8"))
    with (REPO / "data/v12/disease_department_reviewed.csv").open(encoding="utf-8") as f:
        keys = {r["guidance"] for r in csv.DictReader(f) if r["guidance"]}
    assert keys and keys <= set(doc["guidance"])
    for key in keys:
        g = doc["guidance"][key]
        assert g["steps_ko"] and g["go_er_ko"] and g["review_status"] in {"draft", "reviewed"}
    assert doc["common"]["caution"]["body_ko"] and doc["common"]["name_notice"]["body_ko"]
