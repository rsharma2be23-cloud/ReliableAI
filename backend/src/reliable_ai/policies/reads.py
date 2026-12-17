"""Compositional English reads. No fuzzy matching of identifiers or write verbs."""

import re
from dataclasses import dataclass
from typing import Literal

Read = Literal["lookup_order", "check_refund_eligibility"]

# Token classes are deliberately disjoint from the refund command grammar.
_SHIPMENT = frozenset(
    "order orders parcel package delivery shipment purchase shipping item goods".split()
)
_PROGRESS = frozenset(
    """track tracking whereabouts status progress state eta update updates locate
find shipped dispatch dispatched arrive arrives arrival delivered received receive reached location
arrived movement timeline sent due late delayed""".split()
)
_RETURN = frozenset("refund refunding refundable refunded money".split())
_PERMISSION = frozenset(
    """qualify qualifies eligible eligibility possible available refundable
options entitled allowed able chance""".split()
)
# Harmless framing and connecting words. Unknown clauses cannot add authority.
_FRAME = frozenset(
    """a an the this that it its it's one for of my i me we our us your
is are be been has have was were am can could would will do does did should may might i'd i'm
want like need hoping getting trying know tell send get see show give share check checking verify
confirm let help looking look up report details info information about on in out
to at by with from re regarding as which what what's when how where where's why
any news yet so far still already latest current today estimated estimate approximate
approx new early here there hi hey hello team good morning afternoon evening please
thanks thank you u pls plz just kindly sorry someone somebody anyone wondering
whether mind really very much perhaps maybe number id reference ref back now
waiting time date expected expect left warehouse way going happening along done
order's sure also link stopped working asap tried app last related
ordered had before after since yesterday days day week weeks long much more
come take deliver because difficult quite again grateful heard
apologies appreciate lost confirmation mail""".split()
)
# Misspellings and informal abbreviations are permitted only for read concepts.
_ALIASES = {
    "pkg": "package",
    "ord": "order",
    "deliv": "delivery",
    "shpmt": "shipment",
    "stat": "status",
    "wheres": "where",
    "info": "information",
    "upd": "update",
}
_WORD = re.compile(r"[a-z]+(?:'[a-z]+)?")
_ORDER = re.compile(r"\bord-[a-z0-9][a-z0-9_-]{0,57}\b", re.ASCII)
_NOISE = re.compile(r"[^a-z\s,.?!'-]")
_KNOWN = _SHIPMENT | _PROGRESS | _RETURN | _PERMISSION | _FRAME
_CORRECTABLE = tuple(
    w for w in sorted(_PROGRESS | _SHIPMENT | _PERMISSION) if len(w) >= 7
)


def _minor_typo(token):
    """One deletion/insertion or adjacent transposition, unique concept only."""
    if len(token) < 6 or len(token) > 13:
        return token
    options = set()
    for word in _CORRECTABLE:
        if abs(len(word) - len(token)) > 1:
            continue
        if len(word) == len(token):
            if any(
                token[:i] + token[i : i + 2][::-1] + token[i + 2 :] == word
                for i in range(len(token) - 1)
            ):
                options.add(word)
        else:
            short, long = sorted((token, word), key=len)
            if any(long[:i] + long[i + 1 :] == short for i in range(len(long))):
                options.add(word)
    return options.pop() if len(options) == 1 else token


@dataclass(frozen=True, slots=True)
class ReadContext:
    order_id: str
    words: frozenset[str]

    def permits(self, tool: Read) -> bool:
        """Maximum semantic authority. A score cannot relax these checks."""
        if tool == "lookup_order":
            return (
                bool(self.words & (_SHIPMENT | _PROGRESS)) and not self.words & _RETURN
            )
        if tool == "check_refund_eligibility":
            return bool(self.words & _RETURN) and not self.words & _PROGRESS
        return False


def envelope(text: str) -> ReadContext | None:
    if (
        not text.isascii()
        or len(text) > 600
        or any(ord(c) < 32 and c not in "\t\r\n" for c in text)
    ):
        return None
    s = text.lower()
    matches = list(_ORDER.finditer(s))
    if len(matches) != 1:
        return None
    match = matches[0]
    other = s[: match.start()] + " " + s[match.end() :]
    if _NOISE.search(other) or re.search(r"(?<![a-z])'|'(?![a-z])", other):
        return None
    # A negative delivery state is distinct from a negative instruction.
    # Require a leading subject and auxiliary. Never drop arbitrary negation.
    other = re.sub(
        r"^[,\s]*(?:(?:my|the) (?:order|package|shipment|parcel)|it|i)\s+"
        r"(?:has not|have not|hasn't|haven't) (?:been )?(arrived|delivered|received|shipped)\b",
        r" \1 ",
        other,
    )
    words = _WORD.findall(other)
    if len(words) > 72 or "and" in words or "or" in words:
        return None
    # Allow an embedded yes/no question only after an inquiry verb.
    embedded = "if" in words
    if embedded:
        # Require direct adjacency in the original sentence. Removing an ID
        # must never turn a trailing condition into an embedded question.
        if not re.search(
            r"\b(?:check|verify|confirm|know|see|tell|wondering)(?: me)? if\b", s
        ):
            return None
        words.remove("if")
    terms = set()
    for token in words:
        word = _ALIASES.get(token, token)
        if word not in _KNOWN:
            word = _minor_typo(word)
        if word not in _KNOWN:
            return None
        terms.add(word)
    if embedded and not (terms & _PERMISSION and terms & _RETURN):
        return None
    return ReadContext(match[0].upper(), frozenset(terms))


def read_action(context: ReadContext) -> Read | None:
    words = context.words
    if context.permits("lookup_order"):
        progress = words & _PROGRESS or words & {
            "where",
            "where's",
            "news",
            "happening",
            "report",
            "details",
            "when",
        }
        if progress or ({"on", "way"} <= words):
            return "lookup_order"
    if context.permits("check_refund_eligibility"):
        money_back = {"money", "back"} <= words
        if "money" in words and not money_back:
            return None
        if words & _PERMISSION or (
            words & {"can", "could", "would", "may"} and "get" in words
        ):
            return "check_refund_eligibility"
    return None
