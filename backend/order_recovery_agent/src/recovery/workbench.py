"""Present simulation state without giving clients their own copy of the rules."""

from . import policies
from .domain import LABELS, eligible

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


def option_reason(obs, option):
    if option["fee"]:
        return "Customer fee"
    if option["ready"] >= obs["deadline"]:
        return "Too late"
    if option.get("cost", 0) > option.get("remaining", 0):
        return "Over budget"
    return "Eligible" if eligible(obs, option) else "Not authorized"


def explanation(obs, proposal):
    preferred = policies.preference(obs)
    if not proposal or "options" not in obs:
        return None
    if preferred == proposal["action"]:
        return f"{LABELS[preferred]} matched the customer's preference, deadline and budget."
    if preferred:
        alternatives = [
            v for v in obs["options"] if v.get("action", "reserve_inventory") == preferred
        ]
        why = (
            option_reason(obs, alternatives[0]) if alternatives else "Not authorized or unavailable"
        )
        return f"{LABELS[preferred]} could not be used ({why.lower()}). Selected an authorized alternative."
    return "The selected option meets the deadline and budget with no customer fee."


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
        scenario=case["scenario"],
        handling=case["handling"],
        authorization=case["authorization"],
        preferred=policies.preference(obs),
        preference_setting=(obs["preferred"] or "earliest") if "preferred" in obs else "request",
        explanation=explanation(obs, proposal),
        alternative=case.get("alternative"),
        deadline=case["deadline_info"],
        pickup=obs["pickup"],
        services={key: obs[key] for key in obs.get("services", [])},
        packages=packages,
        remaining=case["budget"]["remaining"] if case["budget"] else None,
        options=[
            dict(option, eligible=eligible(obs, option), reason=option_reason(obs, option))
            for option in obs.get("options", [])
        ],
        proposal=proposal,
        change=change,
        stale=bool(proposal and case.get("changed_version") == proposal["version"]),
        result=case["result"],
        events=case["events"],
    )
