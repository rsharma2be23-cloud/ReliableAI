"""Server-selected capabilities for single-turn support. No model or identity inputs."""

from dataclasses import dataclass
from typing import Literal

from reliable_ai.policies.reads import envelope, read_action
import re

Operation = Literal["lookup_order", "check_refund_eligibility", "request_refund"]


@dataclass(frozen=True, slots=True)
class Action:
    tool: Operation
    order_id: str


@dataclass(frozen=True, slots=True)
class Guidance:
    text: str


# Write authority is a full positive command, never a substring, predicted
# intent, quoted example, conditional or model proposal. Keep the original verbs.
_FLAGS = re.IGNORECASE | re.ASCII
_ID = r"(ORD-[A-Za-z0-9][A-Za-z0-9_-]{0,57})"
REFUND_COMMAND = re.compile(
    r"(?:please\s+|i want to\s+|can you\s+|could you\s+)?"
    r"(?:request|issue|process|start)\s+(?:a\s+)?(?:simulated\s+)?refund(?:\s+request)?"
    rf"\s+(?:for\s+)?(?:order\s+)?{_ID}[.!?]?",
    _FLAGS,
)

_LEAD = r"(?:(?:can|could|would) you )?(?:please )?"
_OBJECT = rf"(?:(?:my |the )?(?:order |shipment |package |parcel )?)?{_ID}"
_END = r"(?:,? please)?[.?!]?"


def _read(expression):
    return re.compile(_LEAD + expression + _END, _FLAGS)


_LOOKUP = (
    _read(rf"(?:track|locate|show|find|look up|lookup|check) {_OBJECT}"),
    _read(
        rf"(?:what(?:'s| is) )?(?:the )?(?:(?:order|shipment|delivery) )?status (?:of |for )?{_OBJECT}"
    ),
    _read(rf"where(?:'s| is) {_OBJECT}"),
    _read(rf"{_OBJECT} (?:order |delivery )?status"),
)
_ELIGIBILITY = (
    _read(
        rf"(?:is )?{_OBJECT} (?:eligible for (?:a )?(?:simulated )?refund|refundable)"
    ),
    _read(
        rf"(?:(?:check|show) )?(?:simulated )?refund eligibility (?:for |of )?{_OBJECT}"
    ),
    _read(rf"can i (?:get|have|request) (?:a )?refund (?:for|on) {_OBJECT}"),
    _read(rf"does {_OBJECT} qualify for (?:a )?refund"),
)
_REFERENCE = re.compile(r"\bord[-_]|[0-9]{3}", _FLAGS)
_TOPIC = re.compile(
    r"\b(?:order|parcel|shipment|delivery|package|tracking|refund|return|purchase|missing|late)\b",
    _FLAGS,
)
_CLARIFY = Guidance(
    "I can't act on that as written. Please clarify one request and include one order ID. "
    "You can ask for tracking or check refund eligibility."
)
_CHOOSE = Guidance(
    "I can't act on that as written. Please clarify one action for one order ID. "
    "Choose order tracking or a refund eligibility check. Neither creates a refund."
)
_SCOPE = Guidance(
    "I can't act on that request. I can only help with order tracking, "
    "refund eligibility and simulated refund requests. "
    "For other issues, please contact the appropriate support team."
)
_OUT_OF_SCOPE = re.compile(
    r"\b(?:cancel(?:ling|lation)?|change|exchange|reschedule|address|invoice|password|terms|warranty|"
    r"replacement|replace|book|wallet|payments?|bill|charge|cash|modify|postpone|pincode|account|"
    r"amount|money|returns?|accepting|taking orders|"
    r"withdrawals?|match|games?|play(?:ing)?|winnings?|buy|place|offers|price|cost|return policy)\b",
    _FLAGS,
)
_HELP = Guidance("I can help with support questions. Tell me what you need help with.")


def decide(text: str) -> Action | Guidance:
    """Recognize only complete requests. Never normalize lookalikes into authority."""
    if not text.isascii() or any(ord(c) < 32 and c not in "\r\n\t" for c in text):
        return _CLARIFY
    value = " ".join(text.split())
    if match := REFUND_COMMAND.fullmatch(value):
        return Action("request_refund", match[1].upper())
    for patterns, operation in (
        (_LOOKUP, "lookup_order"),
        (_ELIGIBILITY, "check_refund_eligibility"),
    ):
        for pattern in patterns:
            if match := pattern.fullmatch(value):
                return Action(operation, match[1].upper())
    if _REFERENCE.search(value):
        context = envelope(value)
        if context and (operation := read_action(context)):
            return Action(operation, context.order_id)
        if _OUT_OF_SCOPE.search(value):
            return _SCOPE
        return _CHOOSE
    if _OUT_OF_SCOPE.search(value):
        return _SCOPE
    if _TOPIC.search(value):
        return Guidance(
            "Please provide one order ID so I can check its status or refund eligibility."
        )
    return _HELP
