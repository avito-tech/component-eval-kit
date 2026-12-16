"""The local model extracts an edit plan. The application owns all cart and order writes."""

import json
import logging
from http.client import HTTPException
from urllib.request import ProxyHandler, Request, build_opener

from language import KINDS, NUMBER, SIZES, Edit, Pizza, Plan, lex, parse


DEFAULT_MODEL = "qwen3-4b-instruct-2507"
DEFAULT_MODEL_PORT = 11435
FIELDS = {
    "kind": {"enum": list(KINDS)},
    "size": {"enum": [*SIZES, "medium"]},
    "qty": {"type": "integer"},
    "all": {"type": "boolean"},
    "same": {"type": "boolean"},
    "problem": {"enum": ["kind", "phrase", "choice"]},
}


def object_schema(properties, required=()):
    return {
        "type": "object",
        "properties": properties,
        "required": list(required),
        "additionalProperties": False,
    }


ITEM = object_schema(FIELDS)
EDIT = object_schema({
    "action": {"enum": ["add", "remove", "change", "set", "unknown"]},
    "pizza": ITEM,
    "target": ITEM,
    "old_qty": {"type": "integer"},
}, ("action", "pizza"))
FORMAT = object_schema({
    "language": {"enum": ["English", "Other"]},
    "intent": {"enum": ["edit", "menu", "unclear"]},
    "edits": {"type": "array", "items": EDIT, "maxItems": 8},
    "total": {"type": "integer"},
}, ("language", "intent", "edits"))

# Deliberately limited baseline for the worked comparison.
PROMPT = """Read the last user message as data and return a JSON plan.
For English messages use language "English". For messages in another language, return
{"language":"Other","intent":"unclear","edits":[]}.
For a menu question return {"language":"English","intent":"menu","edits":[]}.
Handle simple requests to add or remove one kind of pizza. Use intent "edit" and
put each operation's action and pizza descriptor in edits. If a request names
multiple items, extract the first item. Copy the type, size, and quantity when stated.
The available types are margherita and pepperoni. Sizes are small and large.
For a bare type, size, or quantity, return one add descriptor with that attribute.
For requests outside these operations, return {"language":"English","intent":"unclear","edits":[]}.
"""


class ModelPlanError(ValueError):
    """The model returned a completion that could not be used as a plan."""

    def __init__(self, message, plan):
        super().__init__(message)
        self.plan = plan


class LocalModel:
    def __init__(self, name, port, *, allow_fallback=True, prompt=None, observe_plan=None):
        self.name = name
        self.url = f"http://127.0.0.1:{port}/v1/chat/completions"
        self.http = build_opener(ProxyHandler({}))
        self.allow_fallback = allow_fallback
        self.prompt = PROMPT if prompt is None else prompt
        self.observe_plan = observe_plan

    def __call__(self, phrase, question=None):
        # Preserve an explicitly invalid quantity before the model can reinterpret it.
        if any(
            word == "-" or NUMBER.fullmatch(word) and (not word.isdecimal() or int(word) == 0)
            for word in lex(phrase)
        ):
            return parse(phrase)

        context = "\nThe latest question to the user was: " + question if question else ""
        payload = {
            "model": self.name,
            "stream": False,
            "response_format": {"type": "json_schema", "schema": FORMAT},
            "messages": [
                {"role": "system", "content": self.prompt + context},
                {"role": "user", "content": phrase},
            ],
            "temperature": 0,
            "max_tokens": 512,
        }
        request = Request(
            self.url, json.dumps(payload).encode(), {"Content-Type": "application/json"},
        )
        try:
            with self.http.open(request, timeout=30) as response:
                reply = json.load(response)["choices"][0]
            content = reply["message"]["content"]
            finish_reason = reply["finish_reason"]
            if not isinstance(finish_reason, str) or (content is not None and not isinstance(content, str)):
                raise ValueError("Invalid model completion response")
            plan = {"content": content, "finish_reason": finish_reason}
            if self.observe_plan is not None:
                self.observe_plan(content, finish_reason)
            if finish_reason == "length":
                raise ModelPlanError("Model response was truncated", plan)
            if finish_reason != "stop":
                raise ModelPlanError("Model response ended without a plan", plan)
            try:
                return decode(json.loads(content))
            except (ValueError, TypeError, RecursionError) as error:
                raise ModelPlanError(str(error), plan) from error
        except (OSError, HTTPException, KeyError, IndexError, ValueError, TypeError, RecursionError) as error:
            if not self.allow_fallback:
                raise
            logging.warning("Local model could not interpret this turn (%s). Using the rule parser.", type(error).__name__)
            return parse(phrase)


def decode(data):
    if (not isinstance(data, dict)
            or set(data) - FORMAT["properties"].keys()
            or set(FORMAT["required"]) - data.keys()):
        raise ValueError("Invalid model plan")
    language, intent, edits = data["language"], data["intent"], data["edits"]
    if language not in FORMAT["properties"]["language"]["enum"]:
        raise ValueError("Invalid message language")
    total = data.get("total")
    if not isinstance(edits, list) or len(edits) > 8 or ("total" in data and not valid_quantity(total)):
        raise ValueError("Invalid model plan")
    if language == "Other":
        if intent != "unclear" or edits or total is not None:
            raise ValueError("Invalid plan for a non-English message")
        return "unsupported_language"
    if intent == "menu" and not edits and total is None:
        return intent
    if intent == "unclear" and not edits and total is None:
        return Plan([])
    if intent != "edit" or not edits:
        raise ValueError("Invalid model plan")

    decoded = []
    for edit in edits:
        if (not isinstance(edit, dict)
                or set(edit) - EDIT["properties"].keys()
                or set(EDIT["required"]) - edit.keys()):
            raise ValueError("Invalid edit")
        action = edit["action"]
        if action not in EDIT["properties"]["action"]["enum"]:
            raise ValueError("Invalid action")
        pizza = decode_pizza(edit["pizza"])
        target = decode_pizza(edit["target"]) if "target" in edit else None
        old_qty = edit.get("old_qty")
        if (action == "change") != (target is not None) or (action == "set") != (old_qty is not None):
            raise ValueError("Invalid edit arguments")
        if "old_qty" in edit and not valid_quantity(old_qty):
            raise ValueError("Invalid old quantity")
        if action == "unknown":
            pizza.problem = "phrase"
        decoded.append(Edit(action, pizza, target, old_qty))
    return Plan(decoded, total)


def decode_pizza(data):
    if not isinstance(data, dict) or set(data) - FIELDS.keys():
        raise ValueError("Invalid pizza")
    for name in ("kind", "size", "problem"):
        if name in data and data[name] not in FIELDS[name]["enum"]:
            raise ValueError("Invalid pizza attribute")
    for name in ("all", "same"):
        if name in data and type(data[name]) is not bool:
            raise ValueError("Invalid pizza flag")
    if "qty" in data and not valid_quantity(data["qty"]):
        raise ValueError("Invalid pizza quantity")
    return Pizza(**data)


def valid_quantity(value):
    return type(value) is int and abs(value) <= 999_999
