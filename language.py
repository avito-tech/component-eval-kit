"""Turn short ordering phrases into edits. Cart rules live in bot.py."""

import re
from dataclasses import dataclass, field


KINDS = ("margherita", "pepperoni")
SIZES = ("small", "large")
LIMIT = 3

VOCABULARY = {
    "margherita": r"margheritas?|margaritas?",
    "pepperoni": r"pepperonis?",
    "pizza": r"pizzas?",
    "large": r"large|big",
    "make": r"make|change",
    "replace": r"replace|swap",
    "remove": r"remove|delete",
    "to": r"to|with|for",
    "more": r"more|extra|another",
    "1": "one",
    "2": "two",
    "3": "three",
    "4": "four",
    "5": "five",
    "6": "six",
    "7": "seven",
    "8": "eight",
    "9": "nine",
    "10": "ten",
    "0": "zero",
    "-": r"minus|negative",
    "not": r"not|don't",
}
WORD = re.compile(r"-?\d+(?:[.,]\d+)?|[^\W\d_]+(?:'[^\W\d_]+)?|[+\-/]", re.UNICODE)
FORMS = [(key, re.compile(pattern)) for key, pattern in VOCABULARY.items()]
NUMBER = re.compile(r"-?\d+(?:[.,]\d+)?")
FILLER = set("""a an the would like i'd i want need me give get order i'll
have can could you please it them of same one those only just then now
also too of instead be let's let us is will total in size one today""".split())
OPERATIONS = {"add", "make", "replace", "remove"}
SIZE_WORDS = (*SIZES, "medium")


def normalize(message):
    return message.lower().replace("’", "'").strip()


def lex(phrase):
    words = WORD.findall(phrase)
    return [next((key for key, form in FORMS if form.fullmatch(word)), word) for word in words]


@dataclass
class Pizza:
    kind: str | None = None
    size: str | None = None
    qty: int | None = None
    all: bool = False
    same: bool = False
    problem: str | None = None


@dataclass
class Edit:
    action: str
    pizza: Pizza = field(default_factory=Pizza)
    target: Pizza | None = None
    old_qty: int | None = None


@dataclass
class Plan:
    edits: list[Edit]
    total: int | None = None


def describe(words):
    kinds = [word for word in words if word in KINDS]
    sizes = [word for word in words if word in SIZE_WORDS]
    counts = [word for word in words if NUMBER.fullmatch(word)]
    recognized = FILLER | set(KINDS) | set(SIZE_WORDS) | {"pizza", "more", "same", "all", "both", "to", "-"}
    unknown = [word for word in words if word not in recognized and not NUMBER.fullmatch(word)]
    problem = None
    if len(set(kinds)) > 1 or len(set(sizes)) > 1 or "or" in unknown:
        problem = "choice"
    elif unknown:
        problem = "kind" if not kinds and all(word not in {"not", "/", "+"} for word in unknown) else "phrase"
    qty = None
    if counts:
        qty = int(counts[0]) if len(counts) == 1 and re.fullmatch(r"-?\d{1,6}", counts[0]) else 0
    if "both" in words and qty is None:
        qty = 2
    if "-" in words:
        qty = -abs(qty or 0)
    return Pizza(
        kinds[0] if kinds else None, sizes[0] if sizes else None, qty,
        "all" in words or "both" in words, "same" in words or ("more" in words and not kinds and not sizes), problem,
    )


def parse_edit(phrase, default):
    parts = re.split(r"\s+instead of\s+", phrase, maxsplit=1)
    words = lex(parts[0])
    verb = next((word for word in words if word in OPERATIONS), default)
    if verb in words:
        words.remove(verb)
    if any(word in OPERATIONS for word in words):
        return Edit("unknown", Pizza(problem="phrase"))

    if len(parts) == 2:
        desired = describe(words)
        original = describe(lex(parts[1]))
        if original.qty is None or original.kind or original.size or original.problem:
            return Edit("unknown", Pizza(problem="phrase"))
        return Edit("set", desired, old_qty=original.qty)

    if verb in {"replace", "make"}:
        if "to" in words:
            boundary = words.index("to")
            source, target = words[:boundary], words[boundary + 1:]
        elif verb == "make":
            target_sizes = [index for index, word in enumerate(words) if word in SIZE_WORDS]
            if not target_sizes:
                return Edit("unknown", Pizza(problem="phrase"))
            boundary = target_sizes[-1]
            source, target = words[:boundary], words[boundary:]
            if boundary == 0 and len(target) > 1:
                source, target = target[1:], target[:1]
        else:
            return Edit("unknown", Pizza(problem="phrase"))
        return Edit("change", describe(source), describe(target))
    return Edit(verb, describe(words))


def parse(phrase):
    phrase = re.sub(r"^and\s+", "", phrase)
    phrase = re.sub(r"^yes[, ]+but\s+", "", phrase)
    phrase = re.sub(r"[,.;]\s*keep (?:the )?size[.!]*$", "", phrase)
    phrase = re.sub(r",\s*then[.!?]*$", "", phrase)
    phrase = re.sub(r"\b(?:thank you|thanks|please)\b", " ", phrase)
    phrase = re.sub(r",(?!\d)", " , ", phrase).strip(" ,.!?")
    header = re.match(
        r"^([^:]+?\bpizzas?\b)\s*(?::|\s+,\s+|\s+-\s+|\s*—)\s*(.+)$",
        phrase,
    )
    total = None
    if header:
        overview = describe(lex(header[1]))
        if overview.qty is not None and not (overview.kind or overview.size or overview.problem):
            total, phrase = overview.qty, header[2]
    phrase = re.sub(r"\s+,\s+and\s+", "; ", phrase)
    parts = re.split(r"\s+and\s+|\s+,\s+|[;.!?](?!\d)", phrase)
    edits = []
    for part in parts:
        if not lex(part):
            continue
        previous = edits[-1].action if edits else "add"
        default = "remove" if previous == "remove" else "add"
        edits.append(parse_edit(part, default))
    return Plan(edits, total)
