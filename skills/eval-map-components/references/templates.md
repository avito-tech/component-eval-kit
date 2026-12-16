## Templates

Adapt the examples to the project profile. Preserve the ten required field
labels, including the location of the colon inside the bold text. Keep
`**Runtime risks:**` on its own line, followed by one `- ` bullet per risk.
Use a level-three heading for each component, including plugins and callbacks
that need their own risk namespace. Use level-two headings for categories.

### Pipeline agent

```markdown
### <component_id>

**Type:** Agent\
**Files:** `<path from discovery>`\
**Runtime:** <framework>

**Purpose:** <one or two sentences>

**Control flow:** <pass-through or sticky, with return triggers when applicable>

**Logic:**

- <processing step>

**Input:** `<shared-state key>` from <source>, transformed by `<callback>`.\
**Output:** `<shared-state key>` containing <result> for <consumer>.\
**Dependencies:** <tools, clients, plugins, and downstream components>

**Runtime contract:**

- <required behavior>
- <prohibited action>
- <allowed exception>

**Runtime risks:**

- <failure and its consequence>
- <remaining risk after mitigation>

**Design constraints:** <optional architectural constraint>

**Offline eval status:** Implemented. [Metrics](tests/offline/<component_id>/METRICS.md)

**Current metrics:**

- `<metric>` — <what it measures>
```

### Plugin or middleware

```markdown
### <component_id>

**Type:** <plugin or middleware>\
**Files:** `<path>`\
**Runtime:** <framework or server>\
**Hook:** `<before_model / after_model / on_user_message>`\
**Status:** <active or disabled>

**Purpose:** <description>

**Input:** <request, response, or context>\
**Output:** <modified value or side effect>\
**Dependencies:** <registration point and dependencies>

**Runtime contract:**

- <invariant or detection rule>

**Runtime risks:**

- <failure and its consequence>

**Offline eval status:** <none, partial, or implemented with a link>
```

### Callback summary row

For callbacks listed only in a summary, include the agent, hook, and purpose.

```markdown
| Callback | Agents | Hook | Purpose |
| --- | --- | --- | --- |
| `<callback_name>` | <agent names> | `<before_model / before_agent>` | <one sentence> |
```

### Handler

```markdown
### <component_id>

**Type:** Handler\
**Files:** `<path>`\
**Runtime:** <HTTP or RPC framework>\
**Endpoint:** `<METHOD /path>` or `<RPC method>`

**Purpose:** <description>

**Input:** <request model or fields>\
**Output:** <response model or fields>\
**Dependencies:** <services and clients>

**Runtime contract:**

- <required behavior or invariant>

**Runtime risks:**

- <failure and its consequence>

**Offline eval status:** <coverage, including any separate unit or integration tests>
```

### Service, repository, or client

```markdown
### <component_id>

**Type:** <service, repository, or client>\
**Files:** `<path>`\
**Runtime:** <runtime>

**Purpose:** <description>

**Public methods:**

- `<method>(<parameters>) -> <return type>` — <behavior>

**Input:** <parameters or payload>\
**Output:** <return value or side effects>\
**Dependencies:** <database, external APIs, or other services>

**Runtime contract:**

- <required behavior or invariant>

**Runtime risks:**

- <failure and its consequence>

**Offline eval status:** <coverage and links>
```

### Worker, cron job, or consumer

```markdown
### <component_id>

**Type:** Worker\
**Files:** `<path>`\
**Runtime:** <runtime>\
**Trigger:** <schedule, queue, or event>

**Purpose:** <description>

**Input:** <event payload or queue message>\
**Output:** <side effects>\
**Dependencies:** <services, repositories, and clients>

**Idempotency:** <yes, no, or partial, with conditions>

**Runtime contract:**

- <required behavior or invariant>

**Runtime risks:**

- <failure and its consequence>

**Offline eval status:** <coverage and links>
```

### Pipeline diagram

```text
Request
    |
    v
<PipelineName>
    |
    +--> <Component1>  writes state["..."]
    |          |
    |          v
    +--> <Component2>  reads state["..."]
    |
    v
Response
```

### Request flow for handlers and services

```text
HTTP or RPC request
    |
    v
<Middleware> (auth, logging)
    |
    v
<Handler>
    |
    +--> <Service A> --> <Repository A> --> Database
    |
    +--> <External client> --> <Third-party API>
    |
    v
Response
```

### Summary tables

Group rows by category where useful. Give every priority a one-line rationale.

```markdown
| Component | Role | Coverage | Priority | Rationale |
| --- | --- | --- | --- | --- |
| <agent or pipeline stage> | <LLM agent, non-LLM stage, or external> | <eval status> | <priority> | <reason> |
| <plugin> | <active or disabled, hook type> | <eval status> | <priority> | <reason> |
| <backend component> | <handler, service, repository, client, or worker> | <test coverage> | <priority> | <reason> |
```

### Priority guidelines (F4)

Default to **High** for these components.

- An agent or subagent active in the production pipeline.
- A runner plugin on every model call, such as a tool-call correction,
  transfer, or logging plugin.
- An HTTP or RPC handler that receives the main request traffic.
- A client on the critical path, such as a retrieval, model gateway, or
  authentication client.

Use **Medium** for supporting components with no direct impact on model
behavior, components used in rare scenarios (for example, under 10% of
traffic where measured), or utilities whose failure leaves the main flow
available.

Reserve **Low** for confirmed unused, deprecated, or legacy components and for
components disabled in production. Record the evidence in the map or the
optional TODO file.

If the user wants to lower the default priority of an agent or plugin, confirm
the reason and preserve it in the rationale column. Use these examples as a guide.

- `High` — Every model request passes through this agent.
- `High` — The runner invokes this plugin on every turn.
- `Medium` — A logging utility runs outside the model path.
- `Low` — The production configuration disables this plugin.

## Reference

### Writing conventions

Use English by default. Follow the repository's language for prose if requested,
keeping field labels compatible with the project's audit tool. Use
`**Field:**` labels, repository-relative paths in backticks or links, Markdown
tables for summaries, and fenced text diagrams. Use the actual names and paths
from the project profile.

### Offline eval status

- `None` — mention any separate unit or integration tests.
- `Implemented` — link to the eval or metrics file. Include a verified case or
  test count if useful.
- `Partial` — describe what the eval covers and what remains outside it.

### Length

Aim for 15–30 lines per component and four to six distinct runtime risks.
Check for overlooked paths if the list is short. Use only risks supported by
the implementation. If the list is long, consider whether the section
describes several components. Keep prompt excerpts within 200 characters and
link to the rest.

### Related skills

Use Step 0.8 to identify the available skills. For a component without an
eval, suggest the discovered creation skill. For a prompt-sensitive risk,
point readers to the available prompt iteration skill. Omit links to
unavailable skills.
