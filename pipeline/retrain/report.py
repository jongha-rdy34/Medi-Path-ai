"""report: one markdown summary per run (metrics table, decision, stages)."""

from __future__ import annotations

VERDICT_KO = {"candidate": "승격 후보", "rejected": "승격 안 함"}


def render(s: dict) -> str:
    rule = s["rule"]
    lines = [
        f"# 재학습 결과: `{s['version']}`",
        "",
        f"- 실행: `{s['run_id']}`",
        f"- 비교 대상(현재 운영 기본값): `{s['current_version']}`"
        + (" (모델 파일이 없어 같은 코드로 다시 만듦)" if s.get("current_rebuilt") else ""),
        f"- 판정: **{VERDICT_KO[s['verdict']]}**"
        + ("" if not s["reasons"] else " — " + "; ".join(s["reasons"])),
        f"- 규칙: {', '.join(rule['sets'])}의 {rule['metric']}가 현재보다 "
        f"{rule['tolerance']} 넘게 떨어지지 않고, "
        f"short_test {rule['metric']} ≥ {rule['min_short']}",
        "",
        "| 평가셋 | 행 | 새 Top-1 | 새 Top-3 | 현재 Top-1 | 현재 Top-3 |",
        "|---|---|---|---|---|---|",
    ]
    for name in ("group_test", "noise_test", "short_test"):
        n, c = s["new"][name], s["current"][name]
        lines.append(
            f"| {name} | {n['rows']} | {n['top1']:.4f} | {n['top3']:.4f} "
            f"| {c['top1']:.4f} | {c['top3']:.4f} |"
        )
    lines += ["", "## 학습셋 만들기(Spark) 단계", "", "| 단계 | 행 | 초 |", "|---|---|---|"]
    lines += [f"| {st['stage']} | {st['rows']} | {st['seconds']} |" for st in s["stages"]]
    if s.get("sets"):
        lines += ["", "| 셋 | 행 | sha256(앞 12자) |", "|---|---|---|"]
        lines += [f"| {k} | {v['rows']} | `{v['sha256'][:12]}` |" for k, v in s["sets"].items()]
    lines += confirmed_section(s.get("confirmed"))
    lines += [
        "",
        "## 운영 반영(사람이 결정)",
        "",
        "이 파이프라인은 운영 모델을 바꾸지 않습니다. 승격 후보를 쓰려면 모델 파일을 서버 `models` "
        f"볼륨에 두고 `.env`의 `MODEL_VERSION={s['version']}`으로 바꾼 뒤 "
        "ml-service를 다시 시작합니다"
        "(`docs/pipeline.md`).",
        "",
    ]
    return "\n".join(lines)


def confirmed_section(c: dict | None) -> list[str]:
    """Optional input (D): department agreement on confirmed feedback. Reference only."""
    if c is None:
        return []
    lines = ["", "## 사람이 확인한 피드백(선택 입력)", ""]
    if not c.get("used"):
        return lines + [f"계산하지 않음: {c['reason']}"]
    return lines + [
        f"4~5점이거나 실제 방문 진료과가 있는 결과 {c['rows']}건에서, 1순위 질환의 진료과가 "
        "확인된 진료과와 같은 비율입니다. 참고 지표이며 승격 판정에는 쓰지 않습니다"
        "(진료과 라벨이라 질환 모델 학습에는 쓰지 않음).",
        "",
        "| 모델 | 일치율 |",
        "|---|---|",
        f"| 새 모델 | {c['new']['top1']:.4f} |",
        f"| 현재 모델 | {c['current']['top1']:.4f} |",
    ]
