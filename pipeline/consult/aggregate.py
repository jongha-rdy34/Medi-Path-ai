"""Daily aggregates with Spark (local mode) and the error analysis for "not helpful" results.

Ratings (1-5, "도움이 됐나요?"): 1-2 not helpful, 3 neutral, 4-5 helpful.
"""

from __future__ import annotations

import csv
import re
from collections import Counter

from consult import config

NOT_HELPFUL_MAX = 2
HELPFUL_MIN = 4
TOP_N = 10
# The result screen does not send a district yet (12/20: 57/57 empty), so empty means "not
# collected", not "location refused".
NO_REGION = "(미수집)"
EVIDENCE_PER_SYMPTOM = 5

SYMPTOM = "struct<symptom_id:string,evidence:string,severity:string,duration_days:int>"
CONSULT_SCHEMA = (
    f"id long, hour_bucket string, symptoms array<{SYMPTOM}>, "
    "top3 array<struct<disease_id:string,likelihood:string>>, department_code string, "
    "is_emergency boolean, llm_model string, response_ms long, turns int, region_code string, "
    "source string"
)
FEEDBACK_SCHEMA = (
    f"consult_id long, rating int, visited_department_code string, opinion_masked string, "
    f"source string, symptoms array<{SYMPTOM}>, department_code string, "
    "top3 array<struct<disease_id:string,likelihood:string>>"
)
SYMPTOM_KEYS = ("symptom_id", "evidence", "severity", "duration_days")


def _symptoms(items) -> list[dict]:
    out = []
    for s in items or []:
        d = {k: s.get(k) for k in SYMPTOM_KEYS}
        d["severity"] = None if d["severity"] is None else str(d["severity"])
        out.append(d)
    return out


CONSULT_KEYS = (
    "id",
    "hour_bucket",
    "symptoms",
    "top3",
    "department_code",
    "is_emergency",
    "llm_model",
    "response_ms",
    "turns",
    "region_code",
    "source",
)
FEEDBACK_KEYS = (
    "consult_id",
    "rating",
    "visited_department_code",
    "opinion_masked",
    "source",
    "symptoms",
    "department_code",
    "top3",
)


def _normalize(row: dict, keys: tuple[str, ...]) -> dict:
    r = {k: row.get(k) for k in keys}
    r["symptoms"] = _symptoms(row.get("symptoms"))
    r["top3"] = [
        {"disease_id": t.get("disease_id"), "likelihood": t.get("likelihood")}
        for t in row.get("top3") or []
    ]
    return r


def normalize_consult(row: dict) -> dict:
    return _normalize(row, CONSULT_KEYS)


def normalize_feedback(row: dict) -> dict:
    return _normalize(row, FEEDBACK_KEYS)


def consult_df(spark, rows):
    return spark.createDataFrame([normalize_consult(r) for r in rows], CONSULT_SCHEMA)


def feedback_df(spark, rows):
    return spark.createDataFrame([normalize_feedback(r) for r in rows], FEEDBACK_SCHEMA)


RULE_KEYS = ("any_of", "all_of", "with_any", "severe_any")


def load_red_flags(path=None) -> list[dict]:
    """Rules of ml-service/safety/red_flags.yaml as {id, any_of, all_of, with_any, severe_any}.
    PyYAML ships with the Airflow image (and ml-service pins it); no new dependency."""
    import yaml

    doc = yaml.safe_load((path or config.RED_FLAGS).read_text(encoding="utf-8"))
    return [{"id": r["id"], **{k: set(r.get(k, [])) for k in RULE_KEYS}} for r in doc["rules"]]


def _fires(rule: dict, present: set[str], severe: set[str]) -> bool:
    # Same semantics as ml-service safety/red_flags.Rule.matches.
    return (
        (not rule["any_of"] or bool(rule["any_of"] & present))
        and rule["all_of"] <= present
        and (not rule["with_any"] or bool(rule["with_any"] & present))
        and (not rule["severe_any"] or bool(rule["severe_any"] & severe))
    )


def _top(counter: Counter) -> list[dict]:
    return [
        {"key": k, "count": v} for k, v in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))
    ][:TOP_N]


def emergency_reasons(consults: list[dict], rules: list[dict]) -> dict:
    """Emergency consults a rule explains vs ones only the LLM flagged (symptom ids only)."""
    by_rule: Counter = Counter()
    llm_symptoms: Counter = Counter()
    rule_count = llm_only = 0
    for c in consults:
        if not c.get("is_emergency"):
            continue
        items = c.get("symptoms") or []
        present = {s["symptom_id"] for s in items}
        severe = {s["symptom_id"] for s in items if s.get("severity") == "severe"}
        fired = [r["id"] for r in rules if _fires(r, present, severe)]
        if fired:
            rule_count += 1
            by_rule.update(fired)
        else:
            llm_only += 1
            llm_symptoms.update(present)
    return {
        "rule": rule_count,
        "llm_only": llm_only,
        "rules": _top(by_rule),
        "llm_only_symptoms": _top(llm_symptoms),
    }


def _counts(df, col: str, total: int, limit: int | None = None) -> list[dict]:
    from pyspark.sql import functions as F

    q = df.groupBy(col).count().orderBy(F.desc("count"), F.asc(col))
    if limit:
        q = q.limit(limit)
    return [
        {"key": r[col], "count": r["count"], "ratio": round(r["count"] / total, 4)}
        for r in q.collect()
    ]


def daily_stats(spark, consults: list[dict], feedback: list[dict]) -> dict:
    from pyspark.sql import functions as F

    df = consult_df(spark, consults).cache()
    total = df.count()
    stats: dict = {"total": total}
    fb_total = len(feedback)
    ratings = Counter(int(f["rating"]) for f in feedback)
    stats["feedback"] = {
        "count": fb_total,
        "ratio": round(fb_total / total, 4) if total else 0.0,
        "ratings": dict(sorted(ratings.items())),
        "not_helpful": sum(v for k, v in ratings.items() if k <= NOT_HELPFUL_MAX),
        "helpful": sum(v for k, v in ratings.items() if k >= HELPFUL_MIN),
        "visited_department": sum(1 for f in feedback if f.get("visited_department_code")),
    }
    if not total:
        stats.update(
            by_source={},
            department=[],
            disease=[],
            region=[],
            top_symptoms=[],
            emergency={"count": 0, "ratio": 0.0, "reasons": emergency_reasons([], [])},
            no_symptom={"count": 0, "ratio": 0.0},
            response_ms={"p50": None, "p95": None},
            llm_model={},
        )
        df.unpersist()
        return stats

    stats["by_source"] = {r["source"]: r["count"] for r in df.groupBy("source").count().collect()}
    stats["department"] = _counts(df, "department_code", total)
    top1 = df.where(F.size("top3") > 0).select(F.col("top3")[0]["disease_id"].alias("disease"))
    stats["disease"] = _counts(top1, "disease", total, TOP_N)
    # Ended with no symptom from the dictionary (가정의학과 or dental result, v1.1.1).
    no_symptom = sum(1 for c in consults if not c.get("symptoms"))
    stats["no_symptom"] = {"count": no_symptom, "ratio": round(no_symptom / total, 4)}
    emergency = df.where("is_emergency").count()
    stats["emergency"] = {
        "count": emergency,
        "ratio": round(emergency / total, 4),
        "reasons": emergency_reasons(consults, load_red_flags()),
    }
    symptoms = df.select(F.explode("symptoms").alias("s")).select("s.symptom_id")
    stats["top_symptoms"] = [
        {"key": r["symptom_id"], "count": r["count"]}
        for r in symptoms.groupBy("symptom_id")
        .count()
        .orderBy(F.desc("count"), F.asc("symptom_id"))
        .limit(TOP_N)
        .collect()
    ]
    regions = df.select(
        F.when(F.col("region_code") == "", NO_REGION).otherwise(F.col("region_code")).alias("r")
    )
    stats["region"] = [
        {"key": r["r"], "count": r["count"] if r["count"] >= config.MIN_REGION_COUNT else "<5"}
        for r in regions.groupBy("r").count().orderBy(F.desc("count"), F.asc("r")).collect()
    ]
    # Nearest-rank percentiles (an actual response time, not an interpolation).
    p = df.select(F.percentile_approx("response_ms", [0.5, 0.95], 100000).alias("p")).first()["p"]
    stats["response_ms"] = {"p50": int(p[0]), "p95": int(p[1])}
    stats["llm_model"] = {
        r["llm_model"] or "(없음)": r["count"] for r in df.groupBy("llm_model").count().collect()
    }
    df.unpersist()
    return stats


def _evidence_rows(spark, rows: list[dict]):
    from pyspark.sql import functions as F

    return (
        feedback_df(spark, rows)
        .select("rating", F.explode("symptoms").alias("s"))
        .select("rating", "s.symptom_id", "s.evidence")
        .where(F.col("evidence").isNotNull() & (F.col("evidence") != ""))
    )


def error_analysis(spark, feedback: list[dict], consults: list[dict] | None = None) -> dict:
    """1) Top evidence expressions per symptom id among not-helpful results.
    2) The same expression (spacing ignored) turned into different symptom ids that day
       (over all consults when given, else over the feedback rows)."""
    from pyspark.sql import Window
    from pyspark.sql import functions as F

    result: dict = {"not_helpful_evidence": [], "same_expression": []}
    bad = [f for f in feedback if int(f["rating"]) <= NOT_HELPFUL_MAX]
    if bad:
        ev = _evidence_rows(spark, bad)
        counted = ev.groupBy("symptom_id", "evidence").count()
        rank = Window.partitionBy("symptom_id").orderBy(F.desc("count"), F.asc("evidence"))
        top = (
            counted.withColumn("n", F.row_number().over(rank))
            .where(F.col("n") <= EVIDENCE_PER_SYMPTOM)
            .groupBy("symptom_id")
            .agg(
                F.sum("count").alias("total"),
                F.sort_array(
                    F.collect_list(F.struct(F.col("n"), F.col("evidence"), F.col("count")))
                ).alias("items"),
            )
            .orderBy(F.desc("total"), F.asc("symptom_id"))
        )
        result["not_helpful_evidence"] = [
            {
                "symptom_id": r["symptom_id"],
                "expressions": [
                    {"evidence": i["evidence"], "count": i["count"]} for i in r["items"]
                ],
            }
            for r in top.collect()
        ]

    source = consults if consults is not None else feedback
    rows = [{"rating": 0, "symptoms": c.get("symptoms")} for c in source]
    if rows:
        ev = _evidence_rows(spark, rows).withColumn("key", F.regexp_replace("evidence", r"\s+", ""))
        forms = Window.partitionBy("key").orderBy(F.desc("n"), F.asc("evidence"))
        shown = (
            ev.groupBy("key", "evidence")
            .agg(F.count("*").alias("n"))
            .withColumn("r", F.row_number().over(forms))
            .where("r = 1")
            .select("key", F.col("evidence").alias("shown"))
        )
        same = (
            ev.groupBy("key")
            .agg(
                F.sort_array(F.collect_set("symptom_id")).alias("ids"), F.count("*").alias("count")
            )
            .where(F.size("ids") > 1)
            .join(shown, "key")
            .orderBy(F.desc("count"), F.asc("key"))
        )
        result["same_expression"] = [
            {"evidence": r["shown"], "symptom_ids": list(r["ids"]), "count": r["count"]}
            for r in same.collect()
        ]
    return result


# --- missed-symptom candidates (consented text only; a list for a person to review) ----------


def _phrase(p: str) -> str:
    p = p.strip()
    return p[:-1] if len(p) >= 3 and p.endswith("다") else p  # 가렵다 -> 가렵


def _forms(p: str) -> list[str]:
    """The phrase, then looser stems of a noun form so conjugated text still matches:
    머리가 아픔 -> 머리가 아프 (drop the final ㅁ), 메스꺼움 -> 메스꺼 (drop 음/움, 3+ left)."""
    p = _phrase(p)
    forms = [p]
    last = p[-1]
    code = ord(last) - 0xAC00
    if 0 <= code < 11172 and code % 28 == 16:  # final consonant ㅁ
        forms.append(p[:-1] + chr(ord(last) - 16))
    if last in "음움" and len(p[:-1].replace(" ", "")) >= 3:
        forms.append(p[:-1])
    return forms


def load_vocab(path=None) -> dict[str, list[str]]:
    vocab: dict[str, list[str]] = {}
    with open(path or config.MAPPINGS / "symptoms.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            words = [r["name_ko"], *(r["synonyms_ko"] or "").split("|")]
            vocab[r["symptom_id"]] = [p for p in dict.fromkeys(map(_phrase, words)) if len(p) >= 2]
    return vocab


def missed_candidates(rows: list[dict], vocab: dict[str, list[str]]) -> list[dict]:
    """Symptom words found in the consented (masked) text whose id was not extracted.
    Plain substring matching: a list for a person to review, not a label."""
    out = []
    for r in rows:
        text = re.sub(r"\s+", "", r["text_masked"])
        found = set(r["symptom_ids"])
        for sid in sorted(vocab):
            if sid in found:
                continue
            hit = next(
                (
                    f
                    for p in vocab[sid]
                    for f in _forms(p)
                    if len(f.replace(" ", "")) >= 2 and f.replace(" ", "") in text
                ),
                None,
            )
            if hit:
                out.append({"consult_id": r["consult_id"], "symptom_id": sid, "matched": hit})
    return sorted(out, key=lambda x: (x["consult_id"], x["symptom_id"]))


# --- app opinions -----------------------------------------------------------------------------

OPINION_TYPES: list[tuple[str, tuple[str, ...]]] = [
    ("오류", ("오류", "에러", "안 돼", "안돼", "안 떠", "안 나와", "멈춰", "멈춤", "튕", "먹통")),
    ("속도", ("느리", "느려", "오래 걸", "로딩", "빨리")),
    ("사용성·화면", ("버튼", "화면", "글씨", "눌", "메뉴", "디자인", "보기")),
    ("정확도", ("정확", "틀렸", "틀려", "엉뚱", "안 맞", "맞지")),
    ("기능 요청", ("추가", "있으면", "았으면", "었으면", "했으면", "좋겠", "기능", "해 주세요")),
    ("칭찬", ("좋아", "좋았", "좋네", "편해", "편했", "편리", "쉬웠", "쉬워", "감사", "유용")),
]
STOPWORDS = {"너무", "조금", "정말", "그냥", "있어요", "해요", "같아요", "합니다", "주세요"}
TOKEN = re.compile(r"[가-힣A-Za-z0-9]{2,}")


def opinion_type(text: str) -> str:
    for name, words in OPINION_TYPES:
        if any(w in text for w in words):
            return name
    return "기타"


def opinion_stats(opinions: list[str]) -> dict:
    texts = [t for t in opinions if t and t.strip()]
    words = Counter()
    for t in texts:
        clean = re.sub(r"\[[^\]]*\]", " ", t)  # masking tokens are not keywords
        # A word counts once per opinion: one opinion repeating a word is not a trend (v1.1.1).
        words.update({w for w in TOKEN.findall(clean) if w not in STOPWORDS})
    types = Counter(opinion_type(t) for t in texts)
    return {
        "count": len(texts),
        "types": dict(sorted(types.items(), key=lambda kv: (-kv[1], kv[0]))),
        "keywords": [
            {"key": k, "count": c}
            for k, c in sorted(words.items(), key=lambda kv: (-kv[1], kv[0]))[:20]
        ],
    }
