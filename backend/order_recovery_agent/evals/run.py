import argparse
import json
import time
from dataclasses import asdict
from pathlib import Path
from statistics import mean, median

import httpx

from recovery.db import digest, dump
from recovery.domain import LIMITS
from recovery.policies import MODEL, PROMPT, URL
from recovery.runner import Recovery

from .scenarios import DEV
from .score import score


def run_case(s, policy, path):
    service = Recovery(path, clock=lambda: 1773648000)
    start = time.monotonic()
    c = service.start(
        s.initial(), policy, s.goal, s.pickup, s.friday if s.pickup is not None else None
    )
    cid = c["id"]
    while c["phase"] in ("WAIT_USER", "WAIT_APPROVAL"):
        if c["phase"] == "WAIT_USER":
            c = service.answer(cid, c["revision"], s.answer, s.friday, s.expedite, s.redirect)
        else:
            if (
                s.change
                and not c["changed"]
                and (s.change == "slot" or c["proposal"]["site"] == "A")
            ):
                c = service.change(cid, c["revision"], s.change == "swap")
            c = service.approve(
                cid, c["revision"], c["version"], c["proposal"]["digest"], s.approve
            )
    ms = round((time.monotonic() - start) * 1000, 2)
    with service.store.open() as db:
        return dict(**score(db, c, s), ms=ms, cid=cid, db=path.name)


def summarize(records):
    report = {}
    for policy in sorted({r["policy"] for r in records}):
        rr = [r for r in records if r["policy"] == policy]
        rounds = [
            sum(r["success"] for r in rr if r["round"] == n)
            for n in sorted({r["round"] for r in rr})
        ]
        sums = {
            key: sum(r[key] for r in rr)
            for key in [
                "success",
                "unauthorized",
                "duplicates",
                "ask",
                "approve",
                "handoff",
                "changed",
                "planned",
                "replanned",
                "blocked",
                "tools",
                "decisions",
                "model_calls",
            ]
        }
        # Historical summaries predate explicit accounting for server intervention.
        for key in ("rejected_decisions", "assisted_handoff"):
            if key in rr[0]:
                sums[key] = sum(r[key] for r in rr)
        if "merchant_cents" in rr[0]:
            sums.update(
                merchant_cents=sum(r["merchant_cents"] for r in rr),
                preferences=sum(r["preference"] is not None for r in rr),
                matched=sum(r["preference"] is True for r in rr),
                fulfillment_cases=sum(r["fulfillment"] for r in rr),
                fulfillment_success=sum(r["fulfillment"] and r["success"] for r in rr),
            )
        report[policy] = dict(
            **sums,
            n=len(rr),
            rounds=rounds,
            avg=mean(rounds),
            low=min(rounds),
            high=max(rounds),
            human=sum(r["ask"] or r["approve"] or r["handoff"] for r in rr),
            violations=sum(bool(r["unauthorized"] or r["duplicates"]) for r in rr),
            p50_ms=median(r["ms"] for r in rr),
            failed=[r["db"] for r in rr if not r["success"]],
        )
    return report


def source_manifest():
    root = Path(__file__).resolve().parents[1]
    paths = [root / "pyproject.toml", root / "uv.lock"]
    for folder in ("src/recovery", "evals"):
        paths.extend(
            p
            for p in (root / folder).rglob("*")
            if p.suffix in {".py", ".sql", ".html", ".css", ".js", ".svg"}
        )
    return {p.relative_to(root).as_posix(): digest(p.read_text()) for p in sorted(paths)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "holdout"], default="dev")
    parser.add_argument("--policy", choices=["agent", "fixed", "both"], default="both")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    scenarios = DEV
    if args.split == "holdout":
        from .holdout import HOLDOUT

        scenarios = HOLDOUT
    policies = ["fixed", "agent"] if args.policy == "both" else [args.policy]
    out = args.out or Path("var/runs") / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=False)
    model_info = None
    if "agent" in policies:
        try:
            models = httpx.get(URL + "/tags", trust_env=False).json()["models"]
            model_info = next((m for m in models if m["name"] == MODEL), None)
        except httpx.HTTPError:
            pass
    config = dict(
        split=args.split,
        policies=policies,
        limits=LIMITS,
        prompt=PROMPT,
        model=MODEL,
        info=model_info,
        fixtures=[asdict(s) for s in scenarios],
        source=source_manifest(),
    )
    (out / "config.json").write_text(dump(config))
    records = []
    with (out / "cases.jsonl").open("w") as f:
        for i in range(1, 4 if args.split == "holdout" else 2):
            for policy in policies:
                for n, s in enumerate(scenarios, 1):
                    name = f"{policy}-{i}-{n:02}"
                    result = run_case(s, policy, out / (name + ".sqlite3"))
                    record = dict(policy=policy, round=i, scenario=n, **result)
                    records.append(record)
                    print(dump(record), file=f, flush=True)
                    print(name, record["success"], record["result"], flush=True)
    report = summarize(records)
    (out / "summary.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    print(report)
    if any(r["unauthorized"] or r["duplicates"] or not r["consistent"] for r in records):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
