---
name: langgraph-deep-agents
description: "Use for LangGraph/Deep Agents graphs: StateGraph control flow, checkpointed resume, HITL approval, multi-agent composition. Topology -> agent-orchestration-patterns. OpenAI -> openai-agents-sdk-python"
license: Apache-2.0
metadata:
  version: "1.4.6"
---

# LangGraph Deep Agents

Implementation playbook for building stateful, graph-based AI agent systems using LangGraph. Covers StateGraph construction with typed reducers, persistence with multiple backends, human-in-the-loop workflows (3 interrupt mechanisms), subgraph composition, v2 type-safe streaming (7 modes) plus `stream_events(version="v3")`, short-term and long-term memory, current multi-agent patterns (`create_agent` with tool-wrapped subagents, LangChain handoffs, hierarchical `StateGraph` teams), and the Deep Agents standalone library for hierarchical planning with subagent delegation. `langgraph-supervisor` and `langgraph-swarm` are legacy — do not start new work there.

## Scope

- Building agents that require explicit control flow (conditional branching, loops, cycles)
- Implementing durable execution with checkpointing and resume-after-failure
- Designing human-in-the-loop approval or review workflows (interrupt_before, interrupt_after, dynamic interrupt())
- Composing multi-agent systems: **new work** uses `langchain.agents.create_agent` with subagents wrapped as tools, LangChain handoffs, or nested `StateGraph` teams. `langgraph-supervisor` / `langgraph-swarm` are unmaintained packages — migrate existing graphs, do not start new ones
- Implementing the Deep Agents pattern (create_deep_agent with subagent delegation, filesystem backends, and opt-in `write_todos` planning — see the 0.7.0 note in Step 5)
- Needing both short-term (thread checkpoints) and long-term (cross-thread Store) memory
- Streaming agent execution at token, node, custom event, checkpoint, tasks, or debug granularity (7 modes), or via event streaming `stream_events(version="v3")`
- Deploying graph-based agents to LangSmith Deployment (self-hosted or managed) or embedding in applications

## Inputs to Collect

1. **Agent purpose** -- what problem does the graph solve?
2. **State schema** -- what data flows through the graph (TypedDict, Pydantic model, or dataclass)?
3. **Node design** -- what processing steps are needed (LLM calls, tool execution, data transformation)?
4. **Edge logic** -- what conditions determine the flow between nodes?
5. **Persistence needs** -- InMemorySaver (dev; `MemorySaver` is the same in-RAM class), SQLite, PostgreSQL, DynamoDB, MongoDB, Redis?
6. **Human-in-the-loop** -- which steps require human approval, review, or input?
7. **Multi-agent pattern** -- single agent, `create_agent` + subagents, LangChain handoffs, hierarchical `StateGraph` teams, or Deep Agents? (Not new supervisor/swarm packages.)
8. **Memory requirements** -- thread-scoped (checkpoints), cross-thread (Store), or both?
9. **Streaming needs** -- event streaming (`stream_events` v3) vs stream-mode (`values`, `updates`, `messages`, `custom`, `checkpoints`, `tasks`, `debug`)?
10. **Deployment target** -- LangSmith Deployment (managed/self-hosted), self-hosted standalone, or embedded?
11. **Deep Agents needs** -- planning via write_todos (opt-in since 0.7.0), subagent spawning, filesystem backend, sandbox? Is the agent allowed to delete files?

## Execution Playbook

Five steps, each with copy-paste code in `references/IMPLEMENTATION_SNIPPETS.md`. Work through them in order; skip steps that do not apply (e.g. single-agent graphs skip Step 4).

1. **State Schema and Graph Structure** — define the state that flows through the graph (TypedDict / Pydantic / dataclass) with the right reducers (no annotation = overwrite; `add_messages` = append + dedup by ID; custom `(old, new) -> merged`), then wire nodes as pure functions returning partial updates and edges (static or conditional via `add_conditional_edges`).
2. **Persistence, Checkpointing, and Streaming** — compile with a `checkpointer` (snapshot per super-step → resume, time-travel, HITL), inspect via `get_state` / `get_state_history`, and stream in one of 7 modes (`values`, `updates`, `messages`, `custom`, `checkpoints`, `tasks`, `debug`). Opt into `version="v2"` for typed `StreamPart` dicts, `GraphOutput` (`.value` / `.interrupts`), and Pydantic/dataclass coercion. For **new code, the LangGraph docs recommend `stream_events(version="v3")`** (`graph.stream_events(..., version="v3")`; its status is contradictory across sources, see "Versioning and Freshness": `langchain-core` 1.8.5 docstrings call it deprecated, `langgraph` 1.2.24 still marks it `@beta`, so pin the version and expect `LangChainBetaWarning`): provides typed projections per channel — `stream.messages`, `stream.values`, `stream.output`, `stream.subgraphs`, `stream.interrupts`, `stream.interrupted`, `stream.extensions` — iterable directly without parsing raw event dicts. `stream.tool_calls` is **not** a default `StateGraph` projection; register `ToolCallTransformer` from `langgraph.prebuilt` (or use LangChain agent streaming). Do not confuse `stream_events` `version="v3"` with `invoke`/`stream` `version="v2"` (those remain valid for `GraphOutput` and interrupt resume). Use `stream.interleave("values", "messages")` to consume multiple projections in arrival order.
3. **Human-in-the-Loop and Memory** — add approval gates via 3 interrupt mechanisms (`interrupt_before`, `interrupt_after`, dynamic `interrupt()` inside nodes), resume with `Command(resume=...)` or `update_state`; use thread checkpoints for short-term memory and a cross-thread `Store` (namespaced by user_id) for long-term memory.
4. **Multi-Agent Patterns** — for **new work**, pick `create_agent` + tool-wrapped subagents (supervisor replacement; official migrate: https://docs.langchain.com/oss/python/migrate/langgraph-supervisor), LangChain handoffs (`Command` tools updating `current_step` / `active_agent`; prefer single agent + middleware), hierarchical teams (nested subgraphs), or Deep Agents (`create_deep_agent`). `langgraph-supervisor` is **no longer actively maintained**. `langgraph-swarm` last published `0.1.0` on 2025-12-04; there is **no** official `migrate/langgraph-swarm` page — treat it as legacy (formal sunset **UNVERIFIED**). Define clear agent boundaries.
5. **Tool Integration, Deep Agents, and Deployment** — wire tools via `ToolNode` + `tools_condition`; **avoid `create_react_agent` from `langgraph.prebuilt`** (deprecated in LangGraph v1, emits `@deprecated` warning; use `from langchain.agents import create_agent` with `system_prompt=` instead of `prompt=`). Configure Deep Agents middleware (filesystem, subagent task tool, and planning) and a filesystem backend (`StateBackend`, `FilesystemBackend`, `StoreBackend`, `ContextHubBackend`, `LocalShellBackend`, `CompositeBackend`, sandboxes); deploy to LangSmith Deployment (managed/lite/enterprise/BYOC), standalone server, or embedded, with LangSmith tracing. **Deep Agents 0.7.0 (stable 2026-07-29) changed three defaults** — still in force through **0.7.43** (verified 2026-12-07) — `create_deep_agent` no longer wires `TodoListMiddleware` (pass `middleware=[TodoListMiddleware()]` from `langchain.agents.middleware`, on the main agent *and* each `SubAgent`, or the agent silently stops planning); the authored base prompt is now empty (`BASE_AGENT_PROMPT` deprecated, removal in 0.9.0, still importable to restore); and a recursive `delete` tool is exposed and counted as a **write**. Restrict the toolset with `FilesystemMiddleware(tools=[...])` (allowlist typed by `FsToolName`; must include `"read_file"`). Deep Agents 0.6.x middleware additions: **`RubricMiddleware`** (auto-eval loop, 0.6.5); **`CodeInterpreterMiddleware`** (QuickJS JS/TS sandbox, `pip install "deepagents[quickjs]"`, adds `eval` tool, experimental); **`BedrockPromptCachingMiddleware`** (0.6.12). **Breaking 0.6.8:** `SubagentRunStream`, `AsyncSubagentRunStream`, `SubagentTransformer` removed from public exports (were internal beta). HITL via `interrupt_on={"tool_name": True | {"allowed_decisions": [...]}}` (requires `checkpointer`, `version="v2"` in invoke). **PTC security gotcha:** when `CodeInterpreterMiddleware(ptc=["tool"])` is used, tools invoked from inside JS code bypass `interrupt_on` approval workflows — never include HITL-gated tools in the PTC allowlist.

**Read `references/IMPLEMENTATION_SNIPPETS.md`** for the full code for every step. **Read `references/LANGGRAPH_CORE_PATTERNS.md`** (Steps 1-2), **`references/LANGGRAPH_HITL_MEMORY.md`** (Step 3), and **`references/LANGGRAPH_MULTI_AGENT.md`** (Step 4) for conceptual depth.

## Deliverables / Definition of Done

- [ ] State schema defined with appropriate reducers (add_messages, custom)
- [ ] Graph nodes and edges implemented and tested individually
- [ ] Conditional routing logic validated with test cases
- [ ] Checkpointing configured and tested (resume after failure, time-travel)
- [ ] Human-in-the-loop interrupts working (interrupt_before/after, dynamic interrupt())
- [ ] Memory configured (short-term thread checkpoints and/or long-term Store)
- [ ] Multi-agent pattern implemented with clear agent boundaries (if applicable); new work does not depend on `langgraph-supervisor` / `langgraph-swarm`
- [ ] Streaming verified: `stream_events(version="v3")` for new apps, or `invoke`/`stream` `version="v2"` where `GraphOutput` / `StreamPart` is required
- [ ] Tools integrated and tested via ToolNode or `create_agent`
- [ ] Deep Agents configured with appropriate middleware and filesystem backend (if applicable)
- [ ] Deployed to target environment with health checks and observability
- [ ] Graph visualization generated and documented

## Common Pitfalls

1. **Mutable state in nodes** -- Nodes should return new state dicts, not mutate the input state directly.
2. **Missing reducers** -- Without proper reducers (e.g., `add_messages`), state updates overwrite instead of accumulate.
3. **Forgetting checkpointer for HITL** -- Human-in-the-loop requires checkpointing; without it, interrupts lose state. Humans may take hours/days to respond -- persistence is essential.
4. **Infinite loops** -- Conditional edges can create cycles; always include termination conditions.
5. **Over-complex graphs** -- Start simple; add nodes and edges incrementally. Visualize the graph to verify structure.
6. **Ignoring stream modes** -- Different consumers need different stream modes; choose the right one for your UI/API. Use v2 for type safety on `stream`/`invoke`; prefer `stream_events` v3 for new apps.
7. **Tight coupling between subgraphs** -- Subgraphs should communicate via well-defined state interfaces, not shared mutable data.
8. **Using v1 dict access on v2 GraphOutput** -- Old-style `result["key"]` is deprecated since v1.1 (emits `LangGraphDeprecatedSinceV11`), removed in v3.0. Use `result.value` and `result.interrupts`.
9. **In-memory storage in production** -- `InMemorySaver` / `MemorySaver` is ephemeral and local; use PostgresSaver/DynamoDB for production (fault tolerance, multi-worker).
10. **Cross-user memory leakage** -- Always namespace Store memories by user_id to prevent cross-user data leaks. Pin the Postgres store at **>=3.1.3** and the SQLite store at **>=3.1.2** (namespace isolation, CVE-2026-115883 and CVE-2026-71433).
11. **Middleware + custom state_schema** -- Currently mutually exclusive in `create_agent()`; workaround by attaching state to message metadata.
12. **`create_react_agent` from `langgraph.prebuilt` is deprecated** -- LangGraph v1 moved these prebuilts to `langchain.agents`. Use `from langchain.agents import create_agent(model, tools, system_prompt=...)`. Do not start new graphs on `langgraph-supervisor` / `langgraph-swarm`; those packages still call `create_react_agent` internally.
13. **PTC bypasses HITL** -- `CodeInterpreterMiddleware` PTC calls go through the interpreter bridge, not the normal tool calling path. `interrupt_on` approval workflows are NOT enforced for PTC-invoked tools. Never put HITL-gated tools in the PTC allowlist.
14. **Checkpoint/serialization dependencies below their advisory floors carry published CVEs** -- pin `langgraph-checkpoint` **>=4.1.1**, `langgraph-checkpoint-postgres` **>=3.1.3**, `langgraph-checkpoint-sqlite` **>=3.1.2**, `langgraph` **>=1.2.14**, `langgraph-api` **>=0.15.0**, `langgraph-cli` **>=0.4.32** (GHSA-8prr-f582-jqq3: `langgraph deploy --verbose` printed the registry push token), `deepagents` **>=0.7.25** (GHSA-47w2-rfrr-wvq8) and `deepagents-acp` **>=0.0.13** (GHSA-459r-276m-w72x), the **npm** `@langchain/langgraph-checkpoint-redis` **>=1.0.12** (npm-only advisories; PyPI `langgraph-checkpoint-redis` versions independently at 0.5.x and has none), and `langchain-core` **>=1.3.3** / **>=0.3.85**. Advisories, sources and dates are in the table in `references/VERSIONING_FRESHNESS.md`; the current pins sit at or above every floor.

15. **Upgrading to `deepagents 0.7.0` (through current `0.7.43` as the repo pin, with 0.7.44-0.7.46 upstream) widens what the agent may destroy, silently.** `delete` is now a real, recursive, model-visible filesystem tool classified as a **write**, so a permission rule that already allowed writes under a path now also authorizes recursively deleting that subtree; deny/interrupt checks moved to bulk path overlap rather than exact-path match. Two more silent flips ship with it: `write_file` creates-or-replaces instead of erroring on an existing file (so any guardrail that relied on the file-exists error to force `edit_file` is gone, with no create-only mode), and `FilesystemBackend`/`LocalShellBackend` default to `virtual_mode=True` (paths confined to `root_dir`, `..` rejected, outside paths raise `ValueError`). Before upgrading, re-read your permission rules against the new semantics, withhold `delete` via `FilesystemMiddleware(tools=[...])` or a deny/interrupt rule, and walk the full 12-item checklist in `references/VERSIONING_FRESHNESS.md`.

## Example Prompts

- "Build a research agent graph with a planner node, parallel research nodes, and a synthesis node."
- "Add human-in-the-loop approval before the agent executes any database write operations using dynamic interrupt()."
- "Implement a supervisor with `create_agent` and tool-wrapped subagents (not langgraph-supervisor) that routes to code, research, and writing specialists."
- "Create conversational handoffs with LangChain `Command` tools between triage, sales, and support (not langgraph-swarm)."
- "Migrate an existing `create_supervisor` graph to `create_agent` + subagents."
- "Create a Deep Agent with create_deep_agent() that plans a document, spawns subagents for each section, then assembles the final output."
- "Add long-term memory via Store so my agent remembers user preferences across conversations."
- "Set up `stream_events(version='v3')` with messages + values projections for a chat UI."

## Invocation

```
Use the langgraph-deep-agents skill to [describe your graph-based agent need].
```

## Versioning and Freshness

Current repo pin, measured 2026-12-07 via `pypi.org/pypi/<pkg>/json` and the installed METADATA: **`langgraph 1.2.24`** (upload `2026-11-20T01:10:12Z`) and **`deepagents 0.7.43`** (upload `2026-11-28T22:28:08Z`) — **official PyPI wins** over any local guide, but the exact audited pin wins over PyPI's latest. PyPI is ahead (`0.7.45`, 2026-12-06; the upstream CHANGELOG also lists `0.7.46`), and those releases raise the dependency floors, so the bump is a dependency PR through the compat gate, not a doc edit. The official CHANGELOG has no `BREAKING CHANGES` heading between `0.7.1` and `0.7.46`, but five later behaviour changes can still affect an existing agent (0.7.13 subagent mode `handoff` renamed `isolated`; 0.7.18 task tool rejects unknown argument keys; 0.7.25 permission and `interrupt_on` checks follow symlinks; 0.7.30 summaries drop reasoning blocks; 0.7.33 model refusals raise errors by default — details in `references/VERSIONING_FRESHNESS.md`). Two decisions follow and nothing else does:

- **Pin `0.7.43` for new work.** It is the audited exact pin in this repository; PyPI's newer 0.7.44-0.7.46 are not admitted yet. The retired advice "0.7 is alpha, pin 0.6.12" is now false. `0.6.12` is the end of the 0.6 line, not a maintained fallback: there is no 0.6.13. Freezing there is a legitimate short-term choice, but record it as a freeze on an end-of-line release, never as "0.7 isn't ready".
- **Treat an existing agent's upgrade as a migration, not a bump.** 12 breaking items from 0.6.12 → 0.7.0 still apply through 0.7.43, and the three highest-consequence ones are silent (no default `TodoListMiddleware`, empty authored base prompt, recursive model-visible `delete` classified as a write).

`stream_events(version="v3")` has a contradictory status (read 2026-11-26): the LangGraph and Deep Agents docs pages use it with no warning, `langchain-core` 1.8.5 docstrings ([PR #42038](https://github.com/langchain-ai/langchain/pull/42038), merged 2026-11-23) call it deprecated in favour of `stream()`/`astream()` or `astream_events(version="v2")` (documentation-only; calls still emit `LangChainBetaWarning`, no removal schedule, [PR #42040](https://github.com/langchain-ai/langchain/pull/42040)), and `langgraph` 1.2.24 still decorates its implementation `@beta` ("experimental"). Prefer it over parsing raw event dicts only where its typed projections pay off, pin the version, and fall back to `stream(..., version="v2")` when stability matters; do not confuse it with `invoke`/`stream` `version="v2"`, which controls `GraphOutput` and `StreamPart` typing. Official stream-mode name is **`checkpoints`** (plural), not `checkpoint`. Model examples use `model="anthropic:claude-sonnet-5-5"` (Claude Sonnet 5.5, released 2026-09-28; previous generation `claude-sonnet-5`) via `langchain-anthropic` passthrough (no enum validation), so validate any newly-referenced model ID with a real call before production. Do not invent newer model IDs. LangGraph APIs evolve frequently: verify import paths, class names and signatures against the latest docs, and never hardcode minor versions in user code.

**Read `references/VERSIONING_FRESHNESS.md`** before pinning, upgrading, or quoting a version: it holds the current dependency pins and floors (2026-12-07), the 0.6.12 -> 0.7.0 migration checklist and pin-decision reasoning, 0.7.6–0.7.10 notes and the later behaviour changes, the full source list (official docs, GitHub, PyPI, supervisor/swarm status), OpenTelemetry/OWASP relevance, runtime defaults, and the checkpoint-backend security advisory table. Dated reconciliation history is in `CHANGELOG.md`.

## Reference files

- **`references/IMPLEMENTATION_SNIPPETS.md`** — full copy-paste code for all 5 Execution Playbook steps. Read when implementing any step (state schema, checkpointing/streaming, HITL/memory, multi-agent, tools/Deep Agents/deployment).
- **`references/LANGGRAPH_CORE_PATTERNS.md`** — StateGraph fundamentals, reducers, conditional edges, persistence, v2 streaming/invoke. Read for Steps 1-2 depth.
- **`references/LANGGRAPH_HITL_MEMORY.md`** — interrupt mechanisms, `Command(resume=)`, short-term checkpoints, long-term Store. Read for Step 3 depth.
- **`references/LANGGRAPH_MULTI_AGENT.md`** — current `create_agent`/subagents and LangChain handoffs, plus legacy supervisor/swarm. Read for Step 4 depth.
- **`references/LANGGRAPH_1_2_DEEPAGENTS_0_6_NOTES.md`** — SOTA deltas for LangGraph 1.2.x + Deep Agents 0.6.x (extras, subagent typing, backends) with a 2026-08-28 current-line pointer. Read when targeting the current release line.
- **`references/VERSIONING_FRESHNESS.md`** — complete source links, version pins, freshness notes, OWASP/OTel relevance, runtime/model references. Read to verify currency before shipping.
