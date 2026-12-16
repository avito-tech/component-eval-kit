# Pizza Counter components

Pizza Counter is a local web chat for ordering up to three pizzas. The Python
application manages the conversation, validates cart changes, and writes orders.
By default, it uses a local model to interpret messages and falls back to rules
if the model fails. To use rules throughout, run `python app.py --rules-only`.
[Entry point](app.py) · [Local setup](docs/pizza-counter.md)

## Request flow

```text
web_client  <---- HTTP + JSON ---->  http_handler
                                         |
                                   Store.chat(...)
                                         v
                                    sqlite_store  <---->  SQLite
                                         |
                              load and save Conversation
                                         v
                                    conversation
                              /          |        \
                 built-in replies        |         +-- place_order on confirmation
                                  interpret message
                                    /          \
                             local_model     language_parser (--rules-only)
                               |      \
                         llama-server  +--> language_parser (model failure or invalid quantity)
```

When a message needs interpretation, the interpreter returns an edit plan or an
intent. `conversation` checks the plan against the current cart. The application
persists the conversation in SQLite and calls `place_order` on confirmation.

## Shared state and interfaces

| Field or type | Writer | Readers | Contents |
| --- | --- | --- | --- |
| `cart` | [conversation](#conversation) | [conversation](#conversation), [sqlite_store](#sqlite_store), [web_client](#web_client) | Cart items with `kind`, `size`, and `qty`. The chat response also includes the total number of pizzas (`total`). |
| `awaiting_confirmation` | [conversation](#conversation) | [conversation](#conversation), [sqlite_store](#sqlite_store) | Whether the bot has shown a nonempty cart and is waiting for confirmation. |
| `pending` | [conversation](#conversation) | [conversation](#conversation), [sqlite_store](#sqlite_store) | An edit plan awaiting clarification of the first unresolved detail. |
| `messages` | [conversation](#conversation) | [sqlite_store](#sqlite_store), [web_client](#web_client) | The greeting and subsequent user and bot messages, each with a `role` and `text`. |
| `order` | [sqlite_store](#sqlite_store) | [conversation](#conversation), [web_client](#web_client) | A separate SQLite record with the order ID and items. The chat returns `null` until the order is placed. |
| `revision` | [sqlite_store](#sqlite_store) | [web_client](#web_client), [http_handler](#http_handler), [sqlite_store](#sqlite_store) | A hash of the session ID and serialized state. The browser sends the displayed revision with the next message so the store can detect a stale cart at checkout. |
| `Plan` or intent | [language_parser](#language_parser), [local_model](#local_model) | [conversation](#conversation) | A list of `Edit` objects and an optional total pizza count. The model adapter can also return `menu` or `unsupported_language`. |

## Browser and HTTP

### web_client

**Type:** Browser client\
**Files:** [web/client.js](web/client.js), [web/index.html](web/index.html), [web/styles.css](web/styles.css)\
**Runtime:** Browser JavaScript and the Fetch API

**Purpose:** Display the conversation, cart, and order status and send the user's next message.

**Input:** Form text, a request to start a new chat, or a chat state or error from the HTTP API.\
**Output:** `GET /api/chat`, `POST /api/chat` with `{message, revision}`, and `POST /api/new`. The client displays the updated state or an error.\
**Dependencies:** [http_handler](#http_handler) and the DOM elements in `web/index.html`.

**Runtime contract:**

- Keep the revision from each successful response and send it with the next message.
- Render user and bot messages as text. Disable the Send and New chat buttons while a request is in flight.
- After sending a message successfully, clear the input if it still contains the submitted text.

**Runtime risks:**

- A lost connection can leave the user unsure whether the store received a message.
- A stalled request keeps both buttons disabled until the browser finishes the request.
- After a conflict, the cart and revision on screen remain stale until the user reloads the page.
- A non-JSON response from an intermediary can cause parsing to fail before the client can show the API error.

**Offline eval status:** None. This version has no browser tests.

### http_handler

**Type:** HTTP handler\
**Files:** [app.py](app.py)\
**Runtime:** Python's `BaseHTTPRequestHandler` with `ThreadingHTTPServer` on the loopback interface.\
**Routes:** `GET /`, `GET /styles.css`, `GET /client.js`, `GET /api/chat`, `POST /api/chat`, `POST /api/new`

**Purpose:** Serve the browser client and pass chat requests to the store.

**Input:** HTTP requests with an optional `pizza_chat` cookie. A chat POST carries JSON with a `message` string and an optional `revision`.\
**Output:** Static files or a JSON chat state with a session cookie. The handler returns 400, 404, 409, or 503 on errors.\
**Dependencies:** [sqlite_store](#sqlite_store) and the files under `web/`.

**Runtime contract:**

- Accept chat POST bodies of 1–8,192 bytes and messages of 1–800 characters after trimming whitespace.
- Accept a session ID from the cookie if it consists of 32 lowercase hexadecimal characters.
- Return 409 on a store conflict and 503 on a SQLite error that reaches the handler.

**Runtime risks:**

- Malformed, oversized, or empty messages fail validation before the bot can interpret them.
- A query string or a trailing slash prevents an exact match on a chat API route and causes a 404.
- If a static file is missing from disk, a read error interrupts the response.
- A slow or incomplete request body can block the handler thread while it waits for data.

**Offline eval status:** None. Checkout tests call the store directly.

## Conversation and storage

### sqlite_store

**Type:** Repository\
**Files:** [app.py](app.py)\
**Runtime:** Python's `sqlite3` module

**Purpose:** Load and save chat sessions and record at most one order per session.

**Public methods:** `Store.chat(session, message=None, fresh=False, *, revision=None)` returns the session ID and the chat response state.

**Input:** A session ID, an optional message, a new-session flag, and the optional revision shown to the user.\
**Output:** `messages`, `cart`, `total`, `order`, and `revision`. The store saves the conversation state and, at checkout, the order and its items.\
**Dependencies:** SQLite and [conversation](#conversation). `app.main` supplies [local_model](#local_model) or a rule-based interpreter using [language_parser](#language_parser).

**Runtime contract:**

- Process ordinary messages before opening the write transaction. Before updating, verify that the stored state still matches the state used to compute the change.
- Require the current revision for a new order. Return the existing order on repeated confirmation in the same session.
- Enforce one order per conversation with a unique `orders.conversation_id`. Save the order and updated state in one transaction.

**Runtime risks:**

- Concurrent changes to the same conversation can prevent a pending write and force the user to reload.
- SQLite lock contention or unavailable storage can delay the request and prevent a state or order update.
- If the browser loses the session cookie, the previous cart and order are inaccessible in the new chat.
- Longer histories take more resources to serialize, rewrite, and send to the browser on every turn.

**Offline eval status:** None. [Integration tests](tests/test_chat.py) cover checkout and revision checks against temporary SQLite databases.

### conversation

**Type:** Service\
**Files:** [bot.py](bot.py)\
**Runtime:** Python state machine

**Purpose:** Identify the user's intent, apply valid cart changes, ask for clarification, and place the order.

**Public methods:** `Conversation.turn(message, order, place_order, interpret)` returns the bot's reply. `to_dict()` and `from_dict(data)` serialize and restore conversation state.

**Input:** A message, the current cart, any pending plan and existing order, an interpreter, and an optional order callback.\
**Output:** A bot reply and updated conversation state. The service calls the order callback when the user confirms an eligible order.\
**Dependencies:** [language_parser](#language_parser) defines plan types and vocabulary. The service calls the supplied interpreter and the order callback from [sqlite_store](#sqlite_store).

**Runtime contract:**

- Handle recognized menu and availability questions, cancellations, cart reviews, and order confirmations directly.
- Validate a proposed cart before replacing the current one. If validation fails, keep the current cart and save the plan for clarification.
- Enforce the menu and the three-pizza limit. Resolve pending edits and ask the user to review a nonempty cart before checkout.

**Runtime risks:**

- An edit that matches several items can require another turn to identify the right pizza.
- An answer that omits the requested detail leaves an edit pending and can cause the bot to repeat its question.
- A multi-item plan that exceeds the cart limit can require the user to revise or cancel the pending change.
- If the order callback rejects the order, the bot asks the user to review the cart again.

**Offline eval status:** None. [Unit tests](tests/test_chat.py) cover quantity and size clarification, the cart limit, and replacement of a pending edit.

## Message interpretation

### language_parser

**Type:** Rule-based parser\
**Files:** [language.py](language.py)\
**Runtime:** Python regular expressions and dataclasses

**Purpose:** Normalize and tokenize order messages and build a plan for `conversation` to validate.

**Public methods:** `normalize(message)`, `lex(phrase)`, `describe(words)`, and `parse(phrase)`.

**Input:** A user message or its tokens.\
**Output:** `parse` returns a `Plan` with edits and an optional total pizza count. `describe` returns a `Pizza` descriptor.\
**Dependencies:** The Python standard library. The parser defines the menu vocabulary and data types used by [conversation](#conversation) and [local_model](#local_model).

**Runtime contract:**

- Represent additions, removals, item changes, quantity updates, and unknown operations as edits. Leave unspecified attributes empty for clarification.
- Flag ambiguous or unrecognized descriptions so the bot can ask a follow-up question.

**Runtime risks:**

- Missing synonyms can cause the parser to flag a pizza type or a whole phrase as unknown even when the pizza is available.
- Unrecognized separators or grouped alternatives can split an order incorrectly and trigger a clarification.
- An unsupported number format can mark a quantity as invalid and require the user to repeat it.
- When a subsequent clause omits its verb, only removal carries over. The parser can add a pizza when the user meant to continue a different operation.

**Offline eval status:** None. [Chat tests](tests/test_chat.py) exercise the rule-based parser indirectly.

### local_model

**Type:** Local model adapter\
**Files:** [local_model.py](local_model.py)\
**Runtime:** Python HTTP client and a local `llama-server`

**Purpose:** Convert a message to a structured edit plan or identify an informational intent.

**Public methods:** `LocalModel.__call__(phrase, question=None)` interprets a message. The constructor accepts a custom prompt and a flag to disable fallback on model errors.

**Input:** A message and, optionally, the last clarification question.\
**Output:** A `Plan`, `menu`, or `unsupported_language` for [conversation](#conversation).\
**Dependencies:** The local `llama-server` for completions and [language_parser](#language_parser) for vocabulary, plan types, and rule-based interpretation.

**Runtime contract:**

- Request structured output using the `FORMAT` schema and `PROMPT` or a supplied prompt.
- Decode and validate the response before the conversation applies cart rules.
- Route explicitly invalid quantities to the rule-based parser before calling the model. On a model error, fall back to rules if `allow_fallback` is enabled. The [eval runner](tests/offline/local_model/runner.py) disables this fallback.

**Runtime risks:**

- `local_model.wrong_action` — The plan applies the wrong cart operation.
- `local_model.wrong_fields` — The plan contains the wrong pizza type, size, or quantity.
- `local_model.dropped_edit` — The plan omits an item from a multi-pizza request. The baseline prompt deliberately asks for only the first item.
- `local_model.wrong_intent` — A menu question or order follows the wrong branch.
- `local_model.invalid_completion` — A connection error or unusable completion prevents model interpretation. The chat may revert to rules.

**Offline eval status:** Implemented. [Evaluator](tests/offline/local_model/evaluator.py) · [Dataset](tests/offline/local_model/dataset.yaml) · [Metrics](tests/offline/local_model/METRICS.md)

**Current metrics:** `completion_valid`, `intent_matches`, `actions_match`, and `pizza_fields_match` check completion validity, intent, the sequence of actions, and the type, size, and quantity of each pizza.

## Component priorities

| Component | Role | Test coverage | Priority | Rationale |
| --- | --- | --- | --- | --- |
| [web_client](#web_client) | Browser client | — | High | Users review and confirm orders here. |
| [http_handler](#http_handler) | HTTP handler | — | High | Handles every browser request. |
| [sqlite_store](#sqlite_store) | Repository | SQLite integration tests | High | Persists conversations and orders. |
| [conversation](#conversation) | Service | Unit tests and SQLite integration tests | High | Applies cart rules, asks for clarification, and handles confirmation. |
| [language_parser](#language_parser) | Rule-based parser | Indirect | High | Defines the plan format and interprets messages in rules-only mode and on model failure. |
| [local_model](#local_model) | Model adapter | [Offline eval](tests/offline/local_model/) | High | Extracts cart operations from English messages. |

## Existing checks

Unit and integration tests cover the scenarios listed above. The
[eval registry](tests/offline/registry.py) supports running `local_model` and
comparing prompt versions. To add an eval for another component, use
[`eval-create-suite`](skills/eval-create-suite/SKILL.md).
See the [evaluation guide](tests/offline/EVALUATION_GUIDE.md) for the workflow.
