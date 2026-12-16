"""Ordering rules and conversation state, independent of HTTP and storage."""

import re
from collections import Counter
from dataclasses import asdict, dataclass, field, replace
from unicodedata import name

from language import LIMIT, OPERATIONS, SIZES, Edit, Pizza, Plan, describe, lex, normalize, parse


MENU = "We have Margherita and Pepperoni in small and large. You can order up to 3 pizzas."
WELCOME = "Hi! What pizza would you like? Try “One small Margherita and one large Pepperoni.”"
INFO_REPLIES = {
    "menu": MENU,
    "unsupported_language": "Please write in English.",
}
FIELD_PROMPTS = {
    "kind": "Which pizza would you like, Margherita or Pepperoni?",
    "unavailable": "We only have Margherita and Pepperoni. Which would you like?",
    "size": "Which size would you like, small or large?",
    "quantity": "How many pizzas would you like? Please use a positive whole number.",
    "phrase": "Could you rephrase that part of your request?",
    "choice": "Please choose one option for that part of your request.",
    "source": "Which pizza in your cart should I change? Please name its type or size.",
    "missing": "I couldn't find that pizza in your cart. Which pizza did you mean?",
}


class OrderRejected(Exception):
    """The service rejected the write and did not create an order."""


def is_confirmation(message):
    return bool(re.fullmatch(
        r"(?:yes|confirm(?: the order)?|i confirm)(?:[, ]+(?:i confirm|please))?",
        normalize(message).strip(" .!?"),
    ))


def rule_interpret(phrase, question=None):
    return parse(phrase)


@dataclass
class Issue:
    index: int
    field: str
    text: str
    target: bool = False


@dataclass
class Conversation:
    cart: list[dict] = field(default_factory=list)
    awaiting_confirmation: bool = False
    pending: Plan | None = None
    messages: list[dict] = field(default_factory=lambda: [{"role": "bot", "text": WELCOME}])

    def turn(self, message, order, place_order, interpret=rule_interpret):
        if any(
            char.isalpha() and not char.isascii() and not name(char, "").startswith("LATIN ")
            for char in message
        ):
            reply = INFO_REPLIES["unsupported_language"]
        else:
            reply = self.respond(normalize(message), order, place_order, interpret)
        self.messages.extend([{"role": "user", "text": message}, {"role": "bot", "text": reply}])
        return reply

    def respond(self, phrase, order, place_order, interpret):
        intent = phrase.strip(" .!?")
        yes = is_confirmation(phrase)
        availability = re.fullmatch(
            r"(?:do you have (.+)|is (.+) available)", intent
        )
        if availability:
            item = describe(lex(availability[1] or availability[2]))
            if item.kind and item.size in SIZES and not item.problem:
                return f"Yes, {item.size} {item.kind} is available."
            if item.problem == "kind":
                return "That pizza is unavailable. " + MENU
            if item.size == "medium":
                return "Medium is unavailable. " + MENU
            return MENU
        if re.fullmatch(
            r"(?:(?:what's|what is) (?:on )?(?:your |the )?menu|what (?:pizzas|sizes)(?: do you have)?|menu)",
            intent,
        ):
            return MENU
        if order:
            if yes:
                return f"Order #{order['id']} is already placed. {summary(self.cart)}."
            return "This order is already placed. Start a new chat to order again."
        if re.fullmatch(r"(?:cancel(?: (?:the |my |this )?(?:whole |entire )?order)?|clear (?:the )?cart)", intent):
            self.cart = []
            self.pending = None
            self.awaiting_confirmation = False
            return "Order canceled. Your cart is empty."
        if re.fullmatch(r"(?:forget|cancel|skip|discard) (?:that|the|this|my|last)(?: (?:last )?(?:change|request|addition))?", intent):
            self.pending = None
            return self.review()
        if self.pending:
            _, issue = evaluate(self.cart, self.pending)
            if yes:
                return issue.text + " To keep your current cart, say “Forget that change.”"
            if issue.field == "total" and intent in {"use the list", "the list"}:
                return self.apply(replace(self.pending, total=None))
            explicit_operation = bool(OPERATIONS.intersection(lex(phrase)))
            correction = interpret(phrase, None if explicit_operation else issue.text)
            if isinstance(correction, str):
                return INFO_REPLIES[correction]
            updated = clarify(self.pending, issue, correction, explicit_operation=explicit_operation)
            if updated is None:
                return issue.text + " To keep your current cart, say “Forget that change.”"
            self.awaiting_confirmation = False
            return self.apply(updated)
        if intent == "no":
            self.awaiting_confirmation = False
            return "What would you like to change?"
        if yes:
            if not self.awaiting_confirmation:
                return (
                    "Say “Show my cart” to review your order before confirming." if self.cart
                    else "Add a pizza first. I'll show you the cart before asking you to confirm."
                )
            try:
                saved = place_order(self.cart)
            except OrderRejected:
                return "I couldn't place your order. " + self.review()
            self.awaiting_confirmation = False
            return f"Order #{saved['id']} placed. {summary(saved['items'])}."
        if re.fullmatch(r"(?:cart|show (?:me )?(?:my |the )?(?:cart|order)|what(?:'s| is) in my cart)", intent):
            return self.review()
        if re.fullmatch(r"(?:hi|hello|hey|thanks|thank you)", intent):
            return WELCOME
        plan = interpret(phrase)
        if isinstance(plan, str):
            return INFO_REPLIES[plan]
        self.awaiting_confirmation = False
        return self.apply(plan)

    def apply(self, plan):
        cart, issue = evaluate(self.cart, plan)
        if issue:
            self.pending = plan
            return issue.text
        self.cart = cart
        self.pending = None
        return self.review()

    def review(self):
        self.awaiting_confirmation = bool(self.cart)
        if not self.cart:
            return "Your cart is empty. What pizza would you like?"
        return f"Your cart has {summary(self.cart)}. Would you like to confirm this order?"

    @classmethod
    def from_dict(cls, data):
        if data["pending"]:
            plan = data["pending"]
            data["pending"] = Plan([
                Edit(edit["action"], Pizza(**edit["pizza"]),
                     Pizza(**edit["target"]) if edit["target"] else None, edit["old_qty"])
                for edit in plan["edits"]
            ], plan["total"])
        return cls(**data)

    def to_dict(self):
        return asdict(self)


def summary(cart):
    return ", ".join(f"{line['qty']} × {line['size']} {line['kind']}" for line in cart)


def evaluate(cart, plan):
    candidate = Counter({(line["kind"], line["size"]): line["qty"] for line in cart})
    additions = []
    if not plan.edits:
        return None, Issue(-1, "empty", "What pizza would you like? Tell me its type and size.")

    for index, edit in enumerate(plan.edits):
        pizza = edit.pizza
        for item, target in [(pizza, False), (edit.target, True)]:
            if item is None:
                continue
            if item.problem:
                field_name = "unavailable" if item.problem == "kind" else item.problem
                return None, Issue(index, field_name, FIELD_PROMPTS[field_name], target)
            if item.size == "medium":
                return None, Issue(index, "size", FIELD_PROMPTS["size"], target)
            if item.qty is not None and item.qty <= 0:
                return None, Issue(index, "quantity", FIELD_PROMPTS["quantity"], target)

        if edit.action == "add" and not pizza.same:
            if not pizza.kind or not pizza.size:
                missing = "kind" if not pizza.kind else "size"
                return None, Issue(index, missing, FIELD_PROMPTS[missing])
            if pizza.all:
                return None, Issue(index, "quantity", FIELD_PROMPTS["quantity"])
            key = (pizza.kind, pizza.size)
        else:
            matches = [
                key for key, qty in candidate.items()
                if qty > 0 and (pizza.kind is None or key[0] == pizza.kind)
                and (pizza.size is None or key[1] == pizza.size)
            ]
            if not matches:
                return None, Issue(index, "missing", FIELD_PROMPTS["missing"])
            available = sum(candidate[key] for key in matches)
            if pizza.all and pizza.qty is not None and pizza.qty != available:
                return None, Issue(
                    index, "quantity",
                    f"I found {available} matching pizzas in your cart. How many should I change?",
                )
            if len(matches) > 1 and (
                not pizza.all or edit.action in {"add", "set"}
            ):
                choices = " or ".join(f"{size} {kind}" for kind, size in matches)
                return None, Issue(index, "source", f"Which pizza did you mean, {choices}?")
            key = matches[0]

        if edit.action == "add":
            quantity = pizza.qty or 1
            candidate[key] += quantity
            additions.append((index, quantity))
        elif edit.action == "set":
            if not pizza.qty or edit.old_qty != candidate[key]:
                return None, Issue(index, "phrase", "Please restate the old and new quantities for that pizza.")
            candidate[key] = pizza.qty
            if pizza.qty > edit.old_qty:
                additions.append((index, pizza.qty - edit.old_qty))
        elif edit.action in {"change", "remove"}:
            for source in matches:
                quantity = candidate[source] if pizza.all or (edit.action == "remove" and pizza.qty is None) else pizza.qty or 1
                if quantity > candidate[source]:
                    return None, Issue(index, "quantity", f"Your cart has {candidate[source]} of that pizza. How many should I change?")
                candidate[source] -= quantity
                if edit.action == "change":
                    target = edit.target
                    if (not target.kind and not target.size) or target.qty is not None or target.all or target.same:
                        return None, Issue(index, "phrase", "Please specify the new type or size.", True)
                    key = (target.kind or source[0], target.size or source[1])
                    candidate[key] += quantity

    if plan.total is not None:
        listed = sum(quantity for _, quantity in additions)
        if plan.total != listed:
            return None, Issue(-1, "total", f"You said {plan.total} pizzas but listed {listed}. Which is correct? Say “Use the list” or send the corrected list.")

    count = candidate.total()
    if count > LIMIT:
        index, quantity = additions[0] if len(additions) == 1 else (-1, 0)
        remaining = quantity - (count - LIMIT)
        if index >= 0 and remaining > 0 and plan.edits[index].action == "add":
            return None, Issue(index, "quantity", f"That would make {count} pizzas. The limit is {LIMIT}. How many should I add? There is room for {remaining}.")
        return None, Issue(-1, "limit", f"That would make {count} pizzas. The limit is {LIMIT}. Revise the request or say “Forget that change.”")

    return [
        {"kind": kind, "size": size, "qty": qty}
        for (kind, size), qty in sorted(candidate.items())
        if qty
    ], None


def clarify(plan, issue, correction, *, explicit_operation=False):
    if issue.field == "empty":
        return correction
    single_edit = correction.edits[0] if len(correction.edits) == 1 else None
    answer = single_edit.pizza if single_edit else None
    quantity_only = (
        single_edit and single_edit.action == "add" and answer.qty is not None
        and not (answer.kind or answer.size or answer.problem or answer.all)
    )
    if explicit_operation or any(edit.action in {"change", "remove", "set"} for edit in correction.edits):
        if issue.field not in {"quantity", "limit"} or not quantity_only:
            return correction

    has_item = any(
        item and (item.kind or item.size)
        for edit in correction.edits
        for item in (edit.pizza, edit.target)
    )
    if issue.field == "total":
        listed = sum(edit.pizza.qty or 1 for edit in plan.edits if edit.action == "add")
        if len(correction.edits) == 1:
            item = correction.edits[0].pizza
            if item.qty == listed and not (item.kind or item.size or item.problem):
                return replace(plan, total=None)
        return correction if has_item else None
    if issue.field == "limit":
        if len(plan.edits) == 1 and quantity_only and answer.qty > 0:
            requested = plan.edits[0]
            if requested.action == "add":
                return Plan([replace(requested, pizza=replace(requested.pizza, qty=answer.qty))])
        return correction if has_item else None
    if single_edit is None:
        return None

    edit = plan.edits[issue.index]
    current = edit.target if issue.target else edit.pizza
    if answer.problem or answer.size == "medium":
        return None
    if issue.field in {"kind", "unavailable"} and answer.kind:
        updated = replace(current, kind=answer.kind, size=answer.size or current.size, problem=None)
    elif issue.field == "size" and answer.size in SIZES:
        updated = replace(current, size=answer.size, kind=answer.kind or current.kind, problem=None)
    elif issue.field == "quantity" and answer.qty is not None and answer.qty > 0:
        updated = replace(current, qty=answer.qty, all=False)
    elif issue.field in {"source", "missing"} and (answer.kind or answer.size):
        updated = replace(current, kind=answer.kind or current.kind, size=answer.size or current.size, same=False)
    elif issue.field == "phrase" and issue.target and (answer.kind or answer.size):
        updated = answer
    elif issue.field in {"choice", "phrase"} and has_item:
        if issue.field == "choice":
            updated = replace(current, kind=answer.kind or current.kind, size=answer.size or current.size, problem=None)
        else:
            edits = plan.edits.copy()
            edits[issue.index] = single_edit
            return replace(plan, edits=edits)
    else:
        return None

    if issue.field in {"kind", "unavailable", "size", "source", "missing", "choice"} and (
        answer.qty is not None or answer.all
    ):
        if issue.target:
            edit = replace(edit, pizza=replace(edit.pizza, qty=answer.qty, all=answer.all))
        else:
            updated = replace(updated, qty=answer.qty, all=answer.all)

    edits = plan.edits.copy()
    edits[issue.index] = replace(edit, **{"target" if issue.target else "pizza": updated})
    total = None if issue.field == "quantity" and edit.action == "add" else plan.total
    return replace(plan, edits=edits, total=total)
