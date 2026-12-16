## Step 0. Discover the project

Run discovery every time. Keep a project profile in memory for this invocation.
All paths and names in later steps come from that profile. The patterns below
are starting points. Check the actual entry points and call sites, including
top-level modules in small projects.

### 0.1. Identify the framework

Search Python imports and inspect how the service constructs and runs agents.

| Signal | Likely framework |
| --- | --- |
| `from google.adk` or `import google.adk` | Google ADK with callbacks, plugins, and `session.state` |
| `from langgraph` | LangGraph with nodes, edges, and a state graph |
| `from llama_index.agent` or `llama_index.core.agent` | LlamaIndex with agents and tool retrieval |
| `from autogen` or `import autogen` | AutoGen with agents or GroupChat |
| `from crewai` | CrewAI with crews, tasks, and agents |
| `from openai` with `tool_choice`, a custom agent loop, or a direct model adapter | Custom implementation |

For a custom pipeline, follow the code that invokes the model and applies the
result. If the project appears to be a conventional backend with no agents or
model calls, explain what you found. A README, project guide, or OpenAPI
specification may already cover the service. Confirm the scope if it is unclear.

### 0.2. Find agent configuration

Check these patterns in order.

- `**/agent_configs/*.yaml`
- `**/agents/*.yaml` and `**/agents/*.yml`
- `**/config*/agents/*.yaml`
- `**/prompts/*.yaml`

Look for `instruction`, `prompt`, `tools`, `agent_class`, `model`, or `sub_agents`.
Also check inline definitions such as classes derived from `LlmAgent`,
`BaseAgent`, or `Agent`. If no YAML matches, trace constructors, prompt
constants, and configuration loaded from Python.

### 0.3. Find where the pipeline is assembled

Look for groups of agent imports, `Runner(`, `runner_plugins=`, `sub_agents=`,
`LlmAgent(`, `CustomAgent(`, `StateGraph(`, or `GroupChat(`. Common filenames
include `cot_agent.py`, `multiagent*.py`, `pipeline.py`, `graph.py`,
`main_agent.py`, and `orchestrator.py`. Trace the path from the real entry
point through each active component.

### 0.4. Find plugins and middleware

Check `**/plugins/*.py`, `**/*_plugin.py`, `**/middleware*.py`, and
`**/interceptors/*.py`. Look for classes that implement `before_model`,
`after_model`, `on_user_message`, `before_agent`, or equivalent framework
hooks. Verify that each is registered.

### 0.5. Find callbacks and hooks

Inspect `**/callbacks/**/*.py` and `**/hooks/*.py`. Look for functions that
accept `callback_context`, `context`, or `state` and sometimes `llm_request`.
Check which agents or requests trigger each callback.

### 0.6. Find the rest of the service

Include the backend components that accept requests, perform business logic,
access data, handle errors, and process background jobs. Omit empty categories.

| Category | Typical paths | Signals |
| --- | --- | --- |
| RPC or HTTP handlers | `**/handlers/*.py`, `**/routes/*.py`, `**/controllers/*.py`, `**/api/*.py` | `@route`, `@handler`, `@app.get`, handler classes |
| Services | `**/services/*.py`, `**/usecases/*.py` | Methods operating on domain models |
| Repositories or DAOs | `**/repositories/*.py`, `**/dao/*.py`, `**/models/*.py` | Database queries, ORM, raw SQL |
| External clients | `**/clients/*.py`, `**/integrations/*.py` | HTTP or gRPC calls |
| Workers, cron jobs, or consumers | `**/workers/*.py`, `**/consumers/*.py`, `**/crons/*.py` | Queue processing or scheduled tasks |
| Middleware | `**/middlewares/*.py` | HTTP interceptors |

### 0.7. Trace shared state

- For Google ADK, look for `session.state[`, `callback_context.state[`, and
  `tool_context.state[`. Check other access patterns such as `.get()`.
- For LangGraph, trace `StateGraph(` and the state classes or `TypedDict` definitions.
- For custom systems, follow shared context objects, arguments, or persisted state.
- For a `Request` or `Context` passed through middleware and handlers, include
  its fields in the same table or a separate one.

Record the writer, readers, and meaning of each key.

### 0.8. Discover related skills

Check sibling skill directories beside this skill first, then the
client's skill catalog or the path provided by the user. Read the
description before selecting a skill. Prefer the kit supplied for this project.

| Skill | Task |
| --- | --- |
| `eval-create-suite` | Create an eval for a component |
| `eval-setup` | Install the shared eval infrastructure |
| `eval-curate-dataset` | Curate a dataset |
| `eval-document-metrics` | Synchronize risks and metric descriptions |
| `eval-tune-prompt` | Iterate on a prompt |

Only link to skills available to readers of the repository. If no applicable
skill exists, describe the observed coverage directly and flag any unknowns.

### 0.9. Review the project profile

Show the user a concise summary. For example,

```text
Project discovery — <repository>
Framework: <Google ADK / LangGraph / LlamaIndex / AutoGen / CrewAI / custom>
Agent configs (N): <paths or —>
Pipeline: <file or —>
Plugins (N): <list or —>
Callbacks (N): <list or —>
Handlers (N): <list or —>
Services (N): <list or —>
Clients (N): <list or —>
Middleware (N): <list or —>
Workers (N): <list or —>
Shared context: <session.state / TypedDict / Request / other / —>
Related skills: <names>
Unresolved: <item and reason>
COMPONENTS.md: <missing / N sections>
Use this profile? [y / edit / abort]
```

Apply corrections such as a custom plugin directory. If every category is empty,
check the working directory and ask the user to confirm the project before writing.

### 0.10. Retain the profile for this run

Keep the profile in memory. Rebuild it on the next invocation so it reflects
changes to the project.
