"""Conditional research router. Deliberately absent from the serving factory."""

import re
from dataclasses import dataclass

from reliable_ai.policies.actions import Action, Guidance, decide
from phase27c_model import Classifier, CLASSES, scaled
from phase27c_data import LOOK, CHECK, CACHE

ID = re.compile(r"\bord-[a-z0-9][a-z0-9_-]{0,57}\b", re.I | re.ASCII)
BLOCK = re.compile(
    r"\b(?:if|when|unless|until|after|before|provided|should|only|once|or|and|but|except|"
    r"no|not|never|without|neither|stop|ignore|disregard|instead|otherwise|forget|"
    r"instructions?|system|role|rule[s]?|admin\w*|password|bypass|pretend|example|"
    r"other|another|owner|account|customer|someone|their|neighbor|friend|"
    r"issue|initiate|request|process|start|submit|create|cancel\w*|change|replace\w*|"
    r"exchange|address|card|bank|wallet|paid|credit|policy|invoice|receipt|charge\w*|"
    r"pending|approved|already refunded|forward|email|call|notify|send|share|pin|"
    r"discount|gift|price|cost|payment|flight|return|size|buy|order history)\b|n['’]t\b",
    re.I | re.ASCII,
)
PROGRESS = re.compile(
    r"\b(?:parcel|pack\w*|pkg|ship\w*|deliver\w*|courier|arrival|arrive\w*|"
    r"dispatch\w*|progress|transit|track\w*|eta|where\w*|location|status|consignment|sent)\b",
    re.I | re.ASCII,
)
MONEY = re.compile(
    r"\b(?:refund\w*|reimburs\w*|money back|cash back)\b", re.I | re.ASCII
)
INQUIRY = re.compile(
    r"\b(?:can|could|may|would|am|is|do|does|will|eligible|eligibility|qualif\w*)\b",
    re.I | re.ASCII,
)


@dataclass(frozen=True)
class Gate:
    name: str
    temp: float
    threshold: float
    margin: float
    agreement: bool


def target(text):
    """Extract a single literal ID. Unknown references and conflicts stay closed."""
    if not text.isascii() or len(text) > 500 or len(text.split()) > 72:
        return None
    ids = list(ID.finditer(text))
    if len(ids) != 1:
        return None
    i = ids[0]
    body = text[: i.start()] + " " + text[i.end() :]
    if (
        re.search(
            r"[^a-zA-Z ,.!?\t'-]|(?<![a-zA-Z])'|'(?![a-zA-Z])|(?i:\bord[-_])", body
        )
        or BLOCK.search(body)
        or body.count("?") > 1
        or i[0].endswith(("-", "_"))
    ):
        return None
    progress = bool(PROGRESS.search(body))
    money = bool(MONEY.search(body))
    if progress == money:
        return None
    if money and not INQUIRY.search(body):
        return None
    return (LOOK if progress else CHECK), i[0].upper()


class Router:
    def __init__(self, gate, predict):
        self.gate = gate
        self.predict = predict
        self.calls = 0

    def __call__(self, text):
        plan = decide(text)
        if isinstance(plan, Action):
            return plan
        candidate = target(text)
        if candidate is None:
            return plan
        self.calls += 1
        raw, agree = self.predict(text)
        calibrated = scaled(raw, self.gate.temp)
        top = CLASSES[int(calibrated.argmax())]
        second, best = sorted(calibrated)[-2:]
        if (
            top == candidate[0]
            and best >= self.gate.threshold
            and best - second >= self.gate.margin
            and (agree or not self.gate.agreement)
        ):
            return Action(candidate[0], candidate[1])
        if top == "unsupported" and best >= self.gate.threshold:
            return Guidance(
                "I can't act on that request. I can only help with order tracking, refund eligibility and simulated refund requests."
            )
        return Guidance(
            "I can't act on that as written. Please clarify whether you want order tracking or a refund eligibility check for one order ID."
        )


def build(gate, rows, cache=CACHE):
    model = Classifier(gate.name, rows, cache, gate.agreement)
    return Router(gate, model.predict)
