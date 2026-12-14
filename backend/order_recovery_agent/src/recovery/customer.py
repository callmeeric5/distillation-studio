"""Simulated checkout permissions and customer support routing for the web demo."""

import re
from dataclasses import dataclass

from .domain import PRESETS, Conflict, local


@dataclass(frozen=True)
class Example:
    label: str
    scenario: str
    goal: str
    allowed: tuple[str, ...] = ()


EXAMPLE = "I need it before 6 PM on Thursday. I prefer office reception."
EXAMPLES = {
    "office": Example(
        "Deliver to reception", "mixed", EXAMPLE, ("redirect", "expedite", "reserve_inventory")
    ),
    "home": Example(
        "Urgent delivery at home",
        "express",
        "I leave town before Thursday. I prefer express delivery to my home.",
        ("expedite",),
    ),
    "pickup": Example(
        "Collect after a missed delivery",
        "missed",
        "I missed the courier. I prefer free pickup before Friday.",
        ("reserve_inventory", "redirect"),
    ),
    "budget": Example(
        "Try express, then reception",
        "budget",
        "I prefer express delivery before Friday. Office reception is fine too.",
        ("expedite", "redirect"),
    ),
    "cutoff": Example(
        "Meet a tight deadline",
        "mixed",
        "I prefer office reception but need it before Thursday at 10:00.",
        ("redirect", "expedite"),
    ),
    "stock": Example(
        "No free pickup available",
        "none",
        "I can only collect it before Friday. No extra charge, please.",
        ("reserve_inventory",),
    ),
    "flexible": Example(
        "Negotiate a later deadline",
        "mixed",
        "Can I get express delivery before Wednesday at noon?",
        ("expedite",),
    ),
    "tracking": Example(
        "Track a split order",
        "mixed",
        "Where is the rest of my order? Please just check the delivery date.",
    ),
    "unclear": Example(
        "Clarify a delivery window", "capacity", "Can I receive it on Thursday afternoon?"
    ),
    "missing": Example(
        "Delivered but missing",
        "mixed",
        "Tracking says delivered, but I never received my package.",
    ),
    "damage": Example(
        "Report a damaged item",
        "mixed",
        "The item in my first parcel arrived damaged. Can I get a replacement?",
    ),
    "refund": Example(
        "Cancel or refund",
        "mixed",
        "The parcel is too late. Please cancel my order and issue a refund.",
    ),
    "address": Example(
        "Change to a new address", "mixed", "I moved. Can you change the delivery address?"
    ),
}


def start_case(engine, scenario, goal, policy, handling, example=None):
    """Only unmodified demo records can carry a simulated prior authorization."""
    record = EXAMPLES.get(example)
    if example is not None and (not record or record.scenario != scenario or record.goal != goal):
        raise Conflict("The example changed. Confirm delivery permissions for a custom request.")
    return engine.start(
        PRESETS[scenario],
        policy,
        goal,
        handling=handling,
        saved_methods=record.allowed if record else (),
        scenario=scenario,
    )


def support_outcome(obs):
    """After tracking, answer read-only requests or route unsupported transactions."""
    text = obs["goal"].casefold().replace("’", "'")
    text = re.sub(
        r"\b(?:don't|do not|never|no|without)\s+(?:cancel(?:lation)?|refund)\b"
        r"|(?:不要|不用|无需|别)(?:取消|退款)",
        "",
        text,
    )
    if re.search(r"\b(cancel\w*|refund\w*|return\w*|exchange)\b|取消|退款|退货|换货", text):
        return (
            False,
            "Order support must verify cancellation or return eligibility and payment status. No refund or order change was made.",
        )
    if re.search(
        r"\b(damaged?|broken|defective|wrong item|replacement)\b|破损|坏了|错货|发错|补发", text
    ):
        return (
            False,
            "Product support needs the affected item and condition before arranging a replacement.",
        )
    if re.search(r"\b(missing|lost|stolen)\b|丢件|丢失", text) or (
        re.search(r"delivered|signed for|签收|已送达", text)
        and re.search(
            r"not received|never received|didn't receive|haven't received|can't find|没(?:有)?收到|未收到",
            text,
        )
    ):
        return (
            False,
            "Delivery support must check proof of delivery and open a carrier investigation. No duplicate shipment was created.",
        )
    if re.search(
        r"\b(?:new|another|to a different) address\b|\b(?:change|update|correct)\b.{0,25}\baddress\b|改地址|修改.{0,4}地址|新地址",
        text,
    ):
        return (
            False,
            "A new address requires identity and carrier checks. No destination was changed.",
        )
    if re.search(
        r"\b(?:where is|where's|track|tracking status|when will|when is|just check)\b|查.{0,3}物流|到哪|什么时候到|何时到",
        text,
    ):
        details = []
        for s in obs["shipments"].values():
            status = {"delivered": "delivered", "missed": "delivery missed"}.get(s["status"])
            details.append(s["id"] + " · " + (status or "expected " + local(s["eta"])))
        return True, ". ".join(details) + ". No order changes made."
    return None
