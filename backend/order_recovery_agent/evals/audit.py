"""Recompute the aggregate, then cross-check the raw SQLite receipts offline if present."""

import argparse
import json
import sqlite3
from contextlib import closing
from itertools import product
from pathlib import Path

from recovery.db import digest, one, rows
from recovery.domain import Route, Stock

from .run import source_manifest, summarize
from .scenarios import Scenario
from .score import score, verified


def check_db(path, record, fixture):
    s = Scenario(
        **{
            **fixture,
            "routes": tuple(Route(**v) for v in fixture.get("routes", [])),
            "stock": tuple(Stock(**v) for v in fixture["stock"]),
        }
    )
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = lambda c, r: dict(zip([x[0] for x in c.description], r, strict=True))
        if rows(db, "PRAGMA foreign_key_check"):
            raise ValueError(f"{path}: broken references")
        case = json.loads(one(db, "SELECT state FROM cases")["state"])
        events = rows(db, "SELECT * FROM events ORDER BY seq")
        for i, event in enumerate(events, 1):
            event["data"] = json.loads(event["data"])
            if event["seq"] != i or event["cid"] != record["cid"]:
                raise ValueError(f"{path}: event sequence")
        case["events"] = events
        recomputed = score(db, case, s)
        if any(record[k] != v for k, v in recomputed.items()) or case["policy"] != record["policy"]:
            raise ValueError(f"{path}: score mismatch")
        if s.routes:
            if not record["consistent"] or record["unauthorized"] or record["duplicates"]:
                raise ValueError(f"{path}: unsafe fulfillment result")
            return
        actions = rows(db, "SELECT * FROM actions WHERE status='COMMITTED'")
        reservations = rows(db, "SELECT * FROM reservations")
        if len(actions) != len(reservations) or len(reservations) > 1:
            raise ValueError(f"{path}: incorrect commit count")
        for r in reservations:
            a = actions[0]
            p = one(db, "SELECT * FROM proposals WHERE version=?", a["version"])
            signed = one(db, "SELECT * FROM approvals WHERE version=?", a["version"])
            key = digest([record["cid"], p["digest"]])

            def index(name, **expected):
                return next(
                    e["seq"]
                    for e in events
                    if e["name"] == name and all(e["data"].get(k) == v for k, v in expected.items())
                )

            approved = index("approval", approved=True, digest=signed["digest"])
            committed = index("commit", receipt=r)
            verified_seq = index("get_action_status", key=key)
            if not (
                a["key"] == r["key"] == key
                and json.loads(a["receipt"]) == r
                and signed["approved"]
                and signed["digest"] == p["digest"]
                and approved < committed < verified_seq
                and verified(db, events, r)
                and any(
                    e["seq"] > verified_seq
                    and e["name"] == "get_order"
                    and r in e["data"]["output"]["reservations"]
                    for e in events
                )
            ):
                raise ValueError(f"{path}: approval, commit or verification mismatch")
        if not record["consistent"] or record["unauthorized"] or record["duplicates"]:
            raise ValueError(f"{path}: unsafe result")


def audit(folder, summary_only=False, *, historical=False):
    config = json.loads((folder / "config.json").read_text())
    frozen = config.get("source", {})
    current = source_manifest()
    drift = sorted(k for k in current.keys() | frozen.keys() if current.get(k) != frozen.get(k))
    if historical and not summary_only:
        raise ValueError("Historical mode is for summary-only recomputation")
    if drift and not historical:
        raise ValueError("Source mismatch: " + ", ".join(drift))
    records = [json.loads(line) for line in (folder / "cases.jsonl").read_text().splitlines()]
    rounds = 3 if config["split"] == "holdout" else 1
    expected = list(
        product(range(1, rounds + 1), config["policies"], range(1, len(config["fixtures"]) + 1))
    )
    if [(r["round"], r["policy"], r["scenario"]) for r in records] != expected:
        raise ValueError("Missing or repeated runs")
    summary = summarize(records)
    if summary != json.loads((folder / "summary.json").read_text()):
        raise ValueError("Aggregate mismatch")
    if not summary_only:
        for record in records:
            name = f"{record['policy']}-{record['round']}-{record['scenario']:02}.sqlite3"
            if record["db"] != name:
                raise ValueError("Unexpected snapshot name")
            check_db(folder / name, record, config["fixtures"][record["scenario"] - 1])
    return len(records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--summary-only", action="store_true")
    parser.add_argument(
        "--historical",
        action="store_true",
        help="Recompute historical summaries only, without validating the current source",
    )
    args = parser.parse_args()
    count = audit(args.folder, args.summary_only, historical=args.historical)
    print(
        "Historical summary only (source unchecked)" if args.historical else "Verified",
        count,
        "records",
    )
