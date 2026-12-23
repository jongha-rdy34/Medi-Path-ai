"""python -m llm.dept_eval {collect,convert,report} --help (collect.py, cases.py, extract_report.py)."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from llm.dept_eval import cases as cases_mod
from llm.dept_eval import collect, extract_report


def _override(provider, args) -> None:
    if args.k is not None:
        provider.candidate_k = args.k
    if args.vocab:
        collect.use_vocab(provider, args.vocab)
        print(
            f"dictionary: {args.vocab.name} ({len(provider.vocab)} symptoms), k={provider.candidate_k}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m llm.dept_eval")
    sub = parser.add_subparsers(dest="command", required=True)

    c = sub.add_parser("collect", help="call the LLM and save raw answers (G1: e0, G2: e1)")
    c.add_argument("--arm", choices=collect.ARMS, required=True)
    c.add_argument("--cases", type=Path, default=cases_mod.DEV_CASES)
    c.add_argument("--reps", type=int, default=3)
    c.add_argument("--limit", type=int, default=None, help="first N cases only (trial run)")
    c.add_argument("--out", type=Path, default=None, help="default: llm/dept_eval/runs/<cases>")
    c.add_argument("--max-calls", type=int, default=collect.DEFAULT_MAX_CALLS)
    c.add_argument("--sleep", type=float, default=4.5, help="seconds between calls (min 4)")
    c.add_argument("--env-file", type=Path, default=None, help="read the LLM key from here")
    c.add_argument("--dry-run", action="store_true", help="print the planned calls and stop")
    c.add_argument("--vocab", type=Path, default=None, help="G3: dictionary draft (e0 only)")
    c.add_argument("--k", type=int, default=None, help="G3: candidate count (default: service)")

    v = sub.add_parser("convert", help="xlsx sheet -> JSONL (prints counts only)")
    v.add_argument("--xlsx", type=Path, required=True)
    v.add_argument("--sheet", required=True)
    v.add_argument("--out", type=Path, required=True)

    sub.add_parser("report", add_help=False, help="G3 extraction report (see extract_report.py)")

    args, rest = parser.parse_known_args()
    if args.command == "report":
        return extract_report.main(rest)
    if rest:
        parser.error(f"unrecognized arguments: {' '.join(rest)}")
    if args.command == "convert":
        cases_mod.convert(args.xlsx, args.sheet, args.out)
        return 0

    if args.env_file:
        print(f"loaded from env file: {', '.join(collect.load_env_file(args.env_file)) or '-'}")
    for name, value in collect.SERVICE_DEFAULTS.items():
        os.environ.setdefault(name, value)
    private = args.cases.resolve() != cases_mod.DEV_CASES.resolve()
    cases = cases_mod.load(args.cases)[: args.limit]
    if args.vocab and args.arm != "e0":
        raise SystemExit("--vocab is for the e0 extraction only (G3)")
    out = args.out or collect.RUNS_DIR / (
        args.cases.stem + (f"-g3-k{args.k or os.environ.get('LLM_CANDIDATE_K', '30')}"
                           if args.vocab else "")
    )  # fmt: skip
    route = (
        "custom base URL (GMS)" if os.environ.get("GOOGLE_GEMINI_BASE_URL") else "Google default"
    )
    print(
        f"route: {route}; cases: {len(cases)}{' (private: no text is written)' if private else ''}"
    )

    if args.dry_run:
        from llm.gemini import GeminiProvider

        os.environ.setdefault("GEMINI_API_KEY", "dry-run")
        provider = GeminiProvider(candidate_k=int(os.environ.get("LLM_CANDIDATE_K", "30")))
        _override(provider, args)
        print(f"planned API calls: {collect.plan(provider, args.arm, cases, args.reps, out)}")
        return 0

    from app.main import load_llm  # the service's own provider settings

    provider = load_llm()
    if provider is None:
        raise SystemExit("GEMINI_API_KEY is not set (use --env-file ../.env)")
    _override(provider, args)
    summary = collect.collect(
        provider,
        arm=args.arm,
        cases=cases,
        reps=args.reps,
        out=out,
        max_calls=args.max_calls,
        sleep_s=args.sleep,
        redact=private,
        route=route,
        cases_name="private" if private else args.cases.name,
    )
    print(f"responses: {out / 'responses.jsonl'}")
    return 1 if summary["stopped"] or summary["errors"] else 0


raise SystemExit(main())
