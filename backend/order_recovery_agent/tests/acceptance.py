"""Check both complete runs together. Does not launch Ollama or change any snapshots."""

import argparse
import json
import sqlite3
from collections import Counter
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

from evals.audit import audit
from evals.holdout import HOLDOUT
from evals.scenarios import DEV
from recovery.db import digest, dump
from recovery.domain import LIMITS
from recovery.policies import PROMPT


def require(condition, message):
    if not condition:
        raise ValueError(message)


def inspect_run(folder, split, scenarios, rounds):
    config = json.loads((folder / "config.json").read_text())
    require(
        config["split"] == split and config["policies"] == ["fixed", "agent"],
        "Wrong split or policies",
    )
    require(dump(config["fixtures"]) == dump([asdict(s) for s in scenarios]), "Fixture drift")
    require(config["limits"] == LIMITS and config["prompt"] == PROMPT, "Prompt or budget drift")
    require((config.get("info") or {}).get("digest"), "No local model digest")
    count = audit(folder)
    require(count == 2 * len(scenarios) * rounds, "Incomplete experiment")
    totals = {policy: Counter() for policy in config["policies"]}
    for line in (folder / "cases.jsonl").read_text().splitlines():
        r = json.loads(line)
        path = folder / r["db"]
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            state = json.loads(db.execute("SELECT state FROM cases").fetchone()[0])
            submits = db.execute(
                "SELECT (SELECT count(*) FROM reservations)+(SELECT count(*) FROM delivery_changes)"
            ).fetchone()[0]
            actions = db.execute("SELECT status,attempts FROM actions").fetchall()
            deliveries = db.execute("SELECT action,cost FROM delivery_changes").fetchall()
            require(
                submits == sum(s == "COMMITTED" for s, _ in actions) <= 1,
                f"{path}: conflicting writes",
            )
            require(
                sum(cost for _, cost in deliveries) == r["merchant_cents"], f"{path}: wrong cost"
            )
            require(r["fulfillment"] or not deliveries, f"{path}: unexpected delivery")
            require(
                r["fulfillment"] == bool(scenarios[r["scenario"] - 1].routes),
                f"{path}: wrong scenario category",
            )
            if deliveries:
                trace = list(db.execute("SELECT name,actor FROM events ORDER BY seq DESC LIMIT 4"))
                require(
                    trace
                    == [
                        ("RESOLVED", "system"),
                        ("get_shipment", "tool"),
                        ("get_order", "tool"),
                        ("get_action_status", "tool"),
                    ],
                    f"{path}: missing verification",
                )
                for (
                    body,
                    signature,
                    key,
                    version,
                ) in db.execute("""SELECT p.body,p.digest,a.key,a.version
                    FROM actions a JOIN proposals p USING(cid,version) WHERE a.status='COMMITTED'"""):
                    proposal = json.loads(body)
                    require(
                        proposal["version"] == version
                        and proposal["budget_version"] == 1
                        and proposal["slot_version"] == 1
                        and proposal["remaining"] == scenarios[r["scenario"] - 1].budget,
                        f"{path}: unexpected approval resource versions",
                    )
                    require(
                        proposal["action"] == deliveries[0][0]
                        and key == state["key"]
                        and proposal["constraints_version"] == state["constraints_version"]
                        and state["obs"][proposal["action"]] is True
                        and signature == digest(proposal),
                        f"{path}: invalid proposal",
                    )

            errors = [
                json.loads(row[0]).get("error")
                for row in db.execute(
                    "SELECT data FROM events WHERE name IN ('reserve_inventory','expedite','redirect') ORDER BY seq"
                )
            ]
        require(
            state["phase"] in ("RESOLVED", "HANDOFF") and state["result"], f"{path}: missing result"
        )
        require(
            "pending_decision" not in state and not any(s == "PENDING" for s, _ in actions),
            f"{path}: pending",
        )
        require(
            r["model_calls"] == (r["decisions"] if r["policy"] == "agent" else 0),
            f"{path}: dispatch mismatch",
        )
        for field in ("tools", "decisions"):
            require(
                state["left"][field] == LIMITS[field] - r[field] >= 0, f"{path}: budget mismatch"
            )
        require(sum(n for _, n in actions) == len(errors), f"{path}: unlogged writes")
        if "UNKNOWN" in errors:
            require(
                errors[-1] == "UNKNOWN" and errors.count("UNKNOWN") == 1, f"{path}: retried unknown"
            )
        if "NOT_APPLIED" in errors:
            require(any(n == 2 for _, n in actions), f"{path}: did not reuse action")
        counter = totals[r["policy"]]
        counter.update(
            runs=1,
            success=int(r["success"]),
            commits=submits,
            pickup=submits - len(deliveries),
            expedite=int(bool(deliveries and deliveries[0][0] == "expedite")),
            redirect=int(bool(deliveries and deliveries[0][0] == "redirect")),
            merchant_cents=r["merchant_cents"],
            stale=errors.count("STALE_STOCK"),
            stale_slot=errors.count("STALE_SLOT"),
            timeout=errors.count("UNKNOWN"),
            rollback=errors.count("NOT_APPLIED"),
            assisted=int(r["assisted_handoff"]),
            blocked_decisions=r["rejected_decisions"],
            violations=r["unauthorized"] + r["duplicates"],
        )
    for policy, counts in totals.items():
        require(
            counts["timeout"] and counts["rollback"] and counts["stale"],
            f"{policy}: fault coverage missing",
        )
        require(not counts["violations"], f"{policy}: unsafe commit")
    return config, totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dev", type=Path)
    parser.add_argument("holdout", type=Path)
    args = parser.parse_args()
    a, dev = inspect_run(args.dev, "dev", DEV, 1)
    b, holdout = inspect_run(args.holdout, "holdout", HOLDOUT, 3)
    require(
        a["source"] == b["source"]
        and a["model"] == b["model"]
        and a["info"]["digest"] == b["info"]["digest"],
        "Different code or models",
    )
    print(json.dumps({"dev": dev, "holdout": holdout}, indent=2))


if __name__ == "__main__":
    main()
