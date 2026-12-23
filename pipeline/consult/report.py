"""Markdown summary of one day. Wording follows AGENTS.md: "가능성 있는 질환", "권장 진료과"."""

from __future__ import annotations

import csv
from datetime import date

from consult import config


def load_names() -> dict[str, dict[str, str]]:
    def read(name, key, value):
        with open(config.MAPPINGS / name, encoding="utf-8") as f:
            return {r[key]: r[value] for r in csv.DictReader(f)}

    return {
        "departments": read("departments.csv", "code", "name_ko"),
        "diseases": read("disease_department.csv", "disease_id", "disease_name_ko"),
        "symptoms": read("symptoms.csv", "symptom_id", "name_ko"),
    }


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def _label(names: dict, code: str | None) -> str:
    if not code:
        return "(없음)"
    return f"{names[code]} ({code})" if code in names else code


def render(
    day: date,
    stats: dict,
    errors: dict,
    opinions: dict,
    review_count: int,
    names: dict | None = None,
) -> str:
    names = names or load_names()
    dept, dis, sym = names["departments"], names["diseases"], names["symptoms"]
    em_r = stats["emergency"].get("reasons") or {
        "rule": 0,
        "llm_only": 0,
        "rules": [],
        "llm_only_symptoms": [],
    }
    total = stats["total"]
    src = ", ".join(f"{k} {v}" for k, v in sorted(stats.get("by_source", {}).items())) or "-"
    rt = stats["response_ms"]
    fb = stats["feedback"]
    em = stats["emergency"]
    ns = stats.get("no_symptom", {"count": 0, "ratio": 0.0})
    lines = [
        f"# 상담 기록 일일 리포트 {day.isoformat()}",
        "",
        "서비스 개선용 통계입니다. 원문 입력·좌표·IP는 포함하지 않으며, 근거 표현은 마스킹된 "
        "30자 이내 조각입니다.",
        "",
        "## 요약",
        "",
        "| 항목 | 값 |",
        "|---|---|",
        f"| 상담 수 | {total} ({src}) |",
        f"| 응급 의심 | {em['count']}건, {_pct(em['ratio'])} |",
        f"| 증상 0개로 끝난 상담 | {ns['count']}건, {_pct(ns['ratio'])} |",
        f"| 피드백 | {fb['count']}건, 응답률 {_pct(fb['ratio'])} |",
        f"| 도움 안 됨(1~2점) / 도움 됨(4~5점) | {fb['not_helpful']} / {fb['helpful']} |",
        f"| 실제 방문 진료과 입력 | {fb.get('visited_department', 0)}건 |",
        f"| 응답 시간 p50 / p95 | {rt['p50']} ms / {rt['p95']} ms |",
        "",
        "점수 분포: " + (", ".join(f"{k}점 {v}" for k, v in fb["ratings"].items()) or "-"),
        "",
        "## 권장 진료과 비율",
        "",
        "| 진료과 | 건수 | 비율 |",
        "|---|---|---|",
        *[
            f"| {_label(dept, r['key'])} | {r['count']} | {_pct(r['ratio'])} |"
            for r in stats["department"]
        ],
        "",
        "## 가능성 있는 질환(1순위) 비율 상위",
        "",
        "| 질환 | 건수 | 비율 |",
        "|---|---|---|",
        *[
            f"| {_label(dis, r['key'])} | {r['count']} | {_pct(r['ratio'])} |"
            for r in stats["disease"]
        ],
        "",
        "## 많이 나온 증상",
        "",
        "| 증상 | 건수 |",
        "|---|---|",
        *[f"| {_label(sym, r['key'])} | {r['count']} |" for r in stats["top_symptoms"]],
        "",
        "## 응급 의심 이유",
        "",
        "저장된 증상 ID에 위급 규칙(`ml-service/safety/red_flags.yaml`)을 다시 적용한 결과입니다. "
        "규칙에 걸리지 않으면 LLM만 위급으로 본 것입니다(LLM 이유 문장은 저장하지 않음).",
        "",
        "| 구분 | 건수 |",
        "|---|---|",
        f"| 규칙 | {em_r['rule']} |",
        f"| LLM만 | {em_r['llm_only']} |",
        "",
        "| 규칙 | 건수 |",
        "|---|---|",
        *[f"| {r['key']} | {r['count']} |" for r in em_r["rules"]],
        "",
        "LLM만 위급으로 본 상담의 증상: "
        + (
            ", ".join(f"{_label(sym, r['key'])} {r['count']}" for r in em_r["llm_only_symptoms"])
            or "-"
        ),
        "",
        f"## 지역(시군구)별 건수 ({config.MIN_REGION_COUNT}건 미만은 <5)",
        "",
        "| 시군구 코드 | 건수 |",
        "|---|---|",
        *[f"| {r['key']} | {r['count']} |" for r in stats["region"]],
        "",
        "`(미수집)`: 결과 화면이 아직 시군구를 보내지 않아 비어 있는 상담입니다"
        "(위치 미허용과 구분되지 않음).",
        "",
        "## 오류 분석",
        "",
        "### 도움 안 됨(1~2점) 결과의 증상별 근거 표현",
        "",
    ]
    if errors["not_helpful_evidence"]:
        lines += ["| 증상 | 근거 표현 (건수) |", "|---|---|"]
        lines += [
            f"| {_label(sym, r['symptom_id'])} | "
            + ", ".join(f'"{e["evidence"]}" ({e["count"]})' for e in r["expressions"])
            + " |"
            for r in errors["not_helpful_evidence"]
        ]
    else:
        lines.append("해당 없음")
    lines += ["", "### 같은 표현이 서로 다른 증상으로 추출된 경우", ""]
    if errors["same_expression"]:
        lines += ["| 표현 | 증상 | 건수 |", "|---|---|---|"]
        lines += [
            f'| "{r["evidence"]}" | {", ".join(_label(sym, s) for s in r["symptom_ids"])} '
            f"| {r['count']} |"
            for r in errors["same_expression"]
        ]
    else:
        lines.append("해당 없음")
    lines += [
        "",
        "### 누락 증상 후보",
        "",
        f"동의한 원문(마스킹)에서 찾은 사람 검토 목록 {review_count}건. 목록은 HDFS "
        f"`review/dt={day.isoformat()}`에 있고 {config.CONSENTED_RETENTION_DAYS}일 뒤 지워집니다.",
        "",
        "## 앱 사용 의견",
        "",
        f"의견 {opinions['count']}건. 유형: "
        + (", ".join(f"{k} {v}" for k, v in opinions["types"].items()) or "-"),
        "",
        "키워드 상위: "
        + (", ".join(f"{k['key']}({k['count']})" for k in opinions["keywords"][:10]) or "-"),
        "",
        "마스킹된 의견 문장은 HDFS `opinions/dt=" + day.isoformat() + "`에 있습니다.",
        "",
    ]
    return "\n".join(lines)
