"""Present simulation state without giving clients their own copy of the rules."""

from .domain import eligible

EXAMPLE = "I need it before 6 PM on Thursday. I prefer office reception."
SCENARIOS = {
    "mixed": "Split order · Three options and a timeout",
    "missed": "Missed delivery · Redirect or collect",
    "capacity": "Carrier capacity · Express or redirect",
    "budget": "Limited budget · €3 remaining",
    "express": "Express delivery · Timeout after commit",
    "timeout": "Split order · Pickup timeout",
    "change": "Split order · Stock change",
    "rollback": "Split order · First attempt rolls back",
    "none": "No eligible pickup site",
    "simple": "Single delayed package · Pickup only",
}


def snapshot(case):
    obs = case["obs"]
    proposal = case["proposal"]
    change = None
    if case["phase"] == "WAIT_APPROVAL" and not case["changed"]:
        if proposal["action"] != "reserve_inventory":
            change = "capacity"
        elif proposal["site"] == "A":
            change = "stock"

    packages = []
    receipts = case["reservations"] + case["delivery_changes"]
    for package in case["packages"]:
        receipt = next((r for r in receipts if r["shipment"] == package["id"]), None)
        status = package["status"]
        if receipt:
            status = receipt.get("action", "reserved")
        elif status == "transit" and obs["deadline"] and package["eta"] >= obs["deadline"]:
            status = "delayed"
        packages.append(dict(package, status=status, receipt=receipt))

    return dict(
        id=case["id"],
        oid=case["oid"],
        phase=case["phase"],
        revision=case["revision"],
        policy=case["policy"],
        goal=obs["goal"],
        deadline=case["deadline_info"],
        pickup=obs["pickup"],
        services={key: obs[key] for key in obs.get("services", [])},
        packages=packages,
        remaining=case["budget"]["remaining"] if case["budget"] else None,
        options=[dict(option, eligible=eligible(obs, option)) for option in obs.get("options", [])],
        proposal=proposal,
        change=change,
        stale=bool(proposal and case.get("changed_version") == proposal["version"]),
        result=case["result"],
        events=case["events"],
    )
