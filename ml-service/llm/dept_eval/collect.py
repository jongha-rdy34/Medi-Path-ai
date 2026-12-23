"""Collect raw LLM answers for the v1.2 baseline (G1 = E0 extraction, G2 = E1 direct question,
G3 = E0 extraction with the expanded dictionary draft, --vocab and --k).

    python -m llm.dept_eval collect --arm e0 --env-file ../.env --limit 5 --reps 1   # trial
    python -m llm.dept_eval collect --arm e0 --env-file ../.env                      # G1
    python -m llm.dept_eval collect --arm e1 --env-file ../.env                      # G2
    python -m llm.dept_eval collect --arm e0 --vocab ../data/v12/symptoms_draft.csv --k 30 \
        --env-file ../.env                                                            # G3, k=30

- E0: the service's own extraction (app.main.load_llm: same prompt, candidate list, model,
  fallback, retries and time limits as POST /llm/extract). Only the first sentence; no follow-up
  questions. The department is computed later from the saved answer, with no LLM call
  (backend: python manage.py dept_eval).
- E1: the same provider, asked for the department directly (llm/dept_eval/direct.py).
- Every case is asked once per repeat (--reps, default 3). The repeat number is part of the key,
  so repeats are real calls, never cached answers.
- Raw answers go to <out>/responses.jsonl (append only). A stopped run continues where it left
  off. Every API attempt (retries and fallback included) counts toward --max-calls, kept across
  runs in <out>/calls.json.
- Calls start at least 4 s apart. Three 429 answers in a row stop the run.
- A case file other than dev50.jsonl is treated as private (the locked set): no sentence, no
  evidence span and no free-text answer is written or printed.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

from google.genai import errors, types

from llm.dept_eval import direct

ARMS = ("e0", "e1")
RUNS_DIR = Path(__file__).with_name("runs")  # gitignored
MIN_SLEEP_S = 4.0
MAX_429_STREAK = 3
LOCK = ".lock"  # one run per output folder: the call count is kept in that folder
DEFAULT_MAX_CALLS = 300  # G1 150 + G2 150, retries included (v1.2 plan 10.1)
# Only these names are read from --env-file; values are never printed.
ENV_NAMES = (
    "GEMINI_API_KEY",
    "GOOGLE_GEMINI_BASE_URL",
    "GEMINI_MODEL",
    "GEMINI_FALLBACK_MODEL",
    "LLM_CANDIDATE_K",
    "LLM_TIMEOUT_S",
    "LLM_EXTRACT_TIMEOUT_S",
    "LLM_EXTRACT_BUDGET_S",
)
# The compose defaults (infra/docker-compose.yml), so a bare shell runs what the service runs.
SERVICE_DEFAULTS = {
    "GEMINI_MODEL": "gemini-3.5-flash-lite",
    "GEMINI_FALLBACK_MODEL": "gemini-3.1-flash-lite",
}


class Stop(Exception):
    code = "stop"


class BudgetExhausted(Stop):
    code = "max_calls"


class RateLimited(Stop):
    code = "429_streak"


def load_env_file(path: Path) -> list[str]:
    """Sets ENV_NAMES from a dotenv file unless already set. Returns the names it set."""
    loaded = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = (s.strip() for s in line.split("=", 1))
        name = name.removeprefix("export ").strip()
        if name not in ENV_NAMES or name in os.environ:
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        if value:
            os.environ[name] = value
            loaded.append(name)
    return loaded


class Ledger:
    """Total API attempts made into one output folder, across runs."""

    def __init__(self, path: Path):
        self.path = path
        self.calls = json.loads(path.read_text())["calls"] if path.exists() else 0

    def add(self) -> None:
        self.calls += 1
        self.path.write_text(json.dumps({"calls": self.calls}))


class GatedModels:
    """Wraps client.models: call cap, spacing between calls, 429 streak stop."""

    def __init__(self, inner, ledger: Ledger, max_calls: int, sleep_s: float, clock, sleep):
        self.inner, self.ledger, self.max_calls = inner, ledger, max_calls
        self.sleep_s = max(sleep_s, MIN_SLEEP_S)
        self.clock, self.sleep = clock, sleep
        self.last: float | None = None
        self.streak = 0
        self.calls = 0

    def generate_content(self, model, contents, config):
        if self.ledger.calls >= self.max_calls:
            raise BudgetExhausted()
        if self.last is not None:
            wait = self.last + self.sleep_s - self.clock()
            if wait > 0:
                self.sleep(wait)
        self.last = self.clock()
        self.ledger.add()
        self.calls += 1
        try:
            response = self.inner.generate_content(model=model, contents=contents, config=config)
        except errors.APIError as exc:
            self.streak = self.streak + 1 if exc.code == 429 else 0
            if self.streak >= MAX_429_STREAK:
                raise RateLimited() from exc
            raise
        self.streak = 0
        return response


def _sha(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


def arm_version(provider, arm: str) -> str:
    """Changes whenever what is sent or how the answer is cleaned changes, so a changed
    extraction (prompt, dictionary, filters) is measured again instead of reusing old answers."""
    if arm == "e1":
        codes = direct.department_codes()
        return _sha("e1", direct.instruction(), json.dumps(direct.schema(codes)), "t=0")
    from llm import candidates, gemini
    from llm import provider as provider_mod

    sources = [inspect.getsource(m) for m in (gemini, provider_mod, candidates)]
    source = Path(getattr(provider, "vocab_source", None) or provider_mod.SYMPTOMS_CSV)
    dictionary = source.read_bytes().decode("utf-8")
    return _sha("e0", *sources, dictionary, f"k={provider.candidate_k}")


def use_vocab(provider, path: Path) -> None:
    """G3: extract with another dictionary (data/v12/symptoms_draft.csv). Risk factors stay out;
    the file goes into the version, so these answers never mix with the service dictionary's."""
    from llm.provider import RISK_FACTORS, load_symptom_dictionary

    provider.vocab = {
        k: v for k, v in load_symptom_dictionary(Path(path)).items() if k not in RISK_FACTORS
    }
    provider.vocab_source = Path(path)


def item_key(arm: str, version: str, model: str, case: dict, rep: int) -> str:
    return _sha(arm, version, model, case["id"], case["text"], str(rep))


def _read(out: Path) -> list[dict]:
    path = out / "responses.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _done_keys(out: Path) -> set[str]:
    return {r["key"] for r in _read(out) if r.get("status") == "ok"}


def _todo(provider, arm: str, cases: list[dict], reps: int, out: Path) -> list[tuple]:
    version = arm_version(provider, arm)
    done = _done_keys(out)
    return [
        (rep, case, key)
        for rep in range(1, reps + 1)
        for case in cases
        if (key := item_key(arm, version, provider.model, case, rep)) not in done
    ]


def plan(provider, arm: str, cases: list[dict], reps: int, out: Path) -> int:
    """API calls needed if every item succeeds on the first attempt."""
    return len(_todo(provider, arm, cases, reps, Path(out)))


def _strip(value):
    """Drops evidence spans and free-text reasons (private case files)."""
    if isinstance(value, dict):
        return {k: _strip(v) for k, v in value.items() if k not in ("evidence", "emergency_reason")}
    if isinstance(value, list):
        return [_strip(v) for v in value]
    return value


def _ask_e0(provider) -> callable:
    def ask(text: str) -> dict:
        ex = provider.extract_symptoms(text)
        symptoms = [
            {
                k: v
                for k, v in (
                    ("symptom_id", s.symptom_id),
                    ("severity", s.severity),
                    ("duration_days", s.duration_days),
                    ("evidence", s.evidence),
                )
                if v is not None
            }
            for s in ex.symptoms
        ]
        return {
            "served_model": ex.served_model,
            "latency_s": round(ex.latency_s, 3),
            # The same fields as POST /llm/extract, plus what the filters dropped.
            "response": {
                "symptoms": symptoms,
                "answered": ex.answered,
                "emergency_suspected": ex.emergency_suspected,
                "emergency_reason": ex.emergency_reason,
                "parsed": ex.parsed,
                "dropped": ex.dropped,
            },
            "raw": ex.raw,
        }

    return ask


def _ask_e1(provider) -> callable:
    codes = direct.department_codes()
    config = types.GenerateContentConfig(
        system_instruction=direct.instruction(),
        response_mime_type="application/json",
        response_json_schema=direct.schema(codes),
        temperature=0,  # the extraction call's temperature (llm/gemini.py)
    )

    def ask(text: str) -> dict:
        response = provider._generate(
            text, config, timeout_s=provider.extract_timeout_s, budget_s=provider.extract_budget_s
        )
        parsed = direct.parse(response.text, codes)
        return {
            "served_model": provider.last_model,
            "latency_s": round(provider.last_latency_s, 3),
            "response": parsed,
            "raw": response.text,
        }

    return ask


def _cause(exc: BaseException) -> str:
    return str(getattr(exc, "code", None) or type(exc).__name__)


def collect(
    provider,
    *,
    arm: str,
    cases: list[dict],
    reps: int,
    out: Path,
    max_calls: int,
    sleep_s: float,
    redact: bool,
    clock=time.monotonic,
    sleep=time.sleep,
    route: str = "",
    cases_name: str = "",
) -> dict:
    if arm not in ARMS:
        raise SystemExit(f"unknown arm: {arm}")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    lock = out / LOCK
    try:
        lock.open("x").close()
    except FileExistsError:
        raise SystemExit(
            f"another collect is already running on {out} (one run at a time: e0, then e1). "
            f"If none is running, delete {lock} and rerun."
        ) from None
    try:
        return _collect(
            provider, arm, cases, reps, out, max_calls, sleep_s, redact, clock, sleep, route,
            cases_name,
        )  # fmt: skip
    finally:
        lock.unlink(missing_ok=True)


def _collect(
    provider, arm, cases, reps, out, max_calls, sleep_s, redact, clock, sleep, route, cases_name
) -> dict:
    version = arm_version(provider, arm)
    todo = _todo(provider, arm, cases, reps, out)
    ledger = Ledger(out / "calls.json")
    print(
        f"[{arm}] planned API calls: {len(todo)} (cases {len(cases)} x reps {reps}, "
        f"already done {len(cases) * reps - len(todo)}); "
        f"calls used in this folder {ledger.calls} / max {max_calls}",
        flush=True,
    )
    header = {
        "arm": arm,
        "version": version,
        "model": provider.model,
        "fallback_model": provider.fallback_model,
        "candidate_k": provider.candidate_k,
        "vocab": Path(getattr(provider, "vocab_source", None) or "service").name,
        "vocab_size": len(provider.vocab),
        "route": route,
        "cases": cases_name,
        "redacted": redact,
        "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    runs_path = out / "run.json"
    runs = json.loads(runs_path.read_text(encoding="utf-8")) if runs_path.exists() else []
    runs = [*runs, header] if isinstance(runs, list) else [runs, header]
    runs_path.write_text(json.dumps(runs, ensure_ascii=False, indent=1), encoding="utf-8")

    inner = provider.client
    gate = GatedModels(inner.models, ledger, max_calls, sleep_s, clock, sleep)
    provider.client = SimpleNamespace(models=gate)
    ask = _ask_e0(provider) if arm == "e0" else _ask_e1(provider)
    stopped, errors_ = None, 0
    try:
        with (out / "responses.jsonl").open("a", encoding="utf-8") as f:
            for n, (rep, case, key) in enumerate(todo, 1):
                record = {
                    "arm": arm,
                    "case_id": case["id"],
                    "rep": rep,
                    "key": key,
                    "version": version,
                    "at": datetime.now(UTC).isoformat(timespec="seconds"),
                }
                try:
                    record |= {"status": "ok", **ask(case["text"])}
                except Stop as exc:
                    stopped = exc.code
                    break
                except Exception as exc:  # noqa: BLE001 - recorded and retried next run
                    errors_ += 1
                    record |= {"status": "error", "cause": _cause(exc)}
                if redact:
                    record["response"] = _strip(record.get("response"))
                    record["raw"] = (
                        _strip(record["raw"]) if isinstance(record.get("raw"), dict) else None
                    )
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
                f.flush()
                tail = (
                    f"primary={record['response'].get('primary')}"
                    if arm == "e1" and record["status"] == "ok"
                    else f"symptoms={len(record['response']['symptoms'])}"
                    if record["status"] == "ok"
                    else f"cause={record['cause']}"
                )
                print(
                    f"[{arm} r{rep} {n}/{len(todo)}] {case['id']} {record['status']} "
                    f"model={record.get('served_model', '-')} {tail}",
                    flush=True,
                )
    finally:
        provider.client = inner

    rows = [r for r in _read(out) if r["arm"] == arm and r.get("status") == "ok"]
    current = {
        item_key(arm, version, provider.model, c, rep) for rep in range(1, reps + 1) for c in cases
    }
    rows = [r for r in rows if r["key"] in current]
    summary = {
        "arm": arm,
        "done": len({r["key"] for r in rows}),
        "planned": len(cases) * reps,
        "calls_this_run": gate.calls,
        "calls_total": ledger.calls,
        "fallback_responses": sum(r.get("served_model") != provider.model for r in rows),
        "errors": errors_,
        "stopped": stopped,
    }
    print(json.dumps(summary), flush=True)
    if stopped == "max_calls":
        print("stopped: --max-calls reached. Raise it only within the credit plan, then rerun.")
    elif stopped == "429_streak":
        print("stopped: 429 three times in a row. Wait (an hour or more), then rerun to resume.")
    return summary
