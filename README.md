<p align="center">
  <img src="docs/assets/ailine-logo.svg" alt="AiLine Logo" width="120" />
</p>

<h1 align="center">AiLine</h1>
<h3 align="center">Adaptive Inclusive Learning — Individual Needs in Education</h3>

<p align="center">
  <strong>Every student deserves a lesson designed for them.</strong>
</p>

<p align="center">
  <a href="#quick-start">Quick Start</a> |
  <a href="#what-makes-ailine-different">Differentiators</a> |
  <a href="#architecture">Architecture</a> |
  <a href="#technology-stack">Tech Stack</a> |
  <a href="#testing">Testing</a> |
  <a href="#documentation">Docs</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Built_with-Claude_Opus_4.6-7C3AED?style=for-the-badge&logo=anthropic&logoColor=white" alt="Built with Claude Opus 4.6" />
  <img src="https://img.shields.io/badge/Hackathon-Built_with_Opus_4.6-F59E0B?style=for-the-badge" alt="Built with Opus 4.6 Hackathon" />
  <img src="https://img.shields.io/badge/Feb_10--16,_2026-Hackathon_Week-10B981?style=for-the-badge" alt="Feb 10-16, 2026" />
</p>

---

**AiLine** is a WCAG AAA educational platform that transforms classroom materials into adaptive, accessible lesson plans in real time. Teachers upload content, select student accessibility needs, and a multi-agent AI pipeline — powered by Claude Opus 4.6 — generates personalized study plans with 10 export variants. Every AI decision is visible, scored, and auditable through a Glass Box pipeline viewer.

Built in one week. 190+ features. 3,300+ tests. Zero shortcuts.

---

## At a Glance

| Metric | Value |
|--------|-------|
| **Features shipped** | 190 (across 23 sprints) |
| **Total tests** | 3,300+ (1,940 runtime + 277 agents + 1,096 frontend) |
| **E2E tests** | 35+ Playwright (golden paths + visual regression + a11y) |
| **Live API tests** | 65 (real Anthropic / OpenAI / Gemini calls) |
| **ADRs** | 60 architecture decision records |
| **AI agents** | 5 typed (Pydantic AI 1.58) + 17 agent skills |
| **LLM providers** | 4 (Anthropic, OpenAI, Google Gemini, OpenRouter) |
| **Accessibility themes** | 9 (WCAG AAA) |
| **Curriculum standards** | 4 (BNCC, CCSS Math, CCSS ELA, NGSS) |
| **Languages** | 3 (English, Portuguese, Spanish) |
| **Docker services** | 4 (API + Frontend + PostgreSQL 16 + Redis) |
| **Image generation** | Gemini Nano Banana 3 for educational illustrations |

---

## What Makes AiLine Different

### 1. Glass Box AI — Not a Black Box

Every pipeline stage is visible, scored, and auditable. Teachers see which LLM model was selected and why (SmartRouter rationale), the quality score (0-100) with 4 structural validators, RAG citation sources with confidence levels, and a full agent trace timeline. This is radical transparency applied to educational AI.

### 2. True Inclusivity — Not an Afterthought

9 disability-specific accessibility themes (hearing, visual, cognitive, motor, dyslexia, autism, ADHD, anxiety, default). Brazilian Sign Language (Libras) via VLibras 3D avatar for output and MediaPipe gesture recognition for input. Bionic Reading mode, Cognitive Curtain for focus, TTS Karaoke reader, and an Empathy Bridge simulator that lets educators experience disabilities firsthand.

### 3. Multi-LLM Resilience — No Single Point of AI Failure

SmartRouter uses weighted complexity scoring to pick the optimal model per request — Haiku for simple lookups, Sonnet for structured plans, Opus for complex tool-calling tasks. If one provider fails, automatic escalation moves up the tier ladder. Circuit breaker (5 fails -> 60s open), retry with exponential backoff, and SSE replay on reconnect ensure no work is ever lost.

### 4. Production Engineering — Built to Run, Not Just to Demo

Hexagonal architecture with zero framework imports in the domain core. 60 ADRs documenting every significant decision. Tenant isolation via JWT + composite foreign keys + vector store filtering. RFC 7807 error responses. OpenTelemetry tracing. SSE terminal guarantee (every pipeline run reaches a final state — no stuck spinners). 3,300+ tests across 4 layers.

### 5. Social Impact at Scale

4 curriculum standards (BNCC for Brazil, CCSS Math, CCSS ELA, NGSS for the USA) with Bloom's Taxonomy filtering. 3 locales. LGPD/FERPA-ready privacy controls. A single teacher can generate inclusive lesson plans for every student profile in under 90 seconds — work that currently takes hours of manual adaptation.

---

## Quick Start

```bash
# 1. Clone and configure
git clone <repo-url> && cd aiLine
cp .env.example .env
# Add your API keys: ANTHROPIC_API_KEY, GOOGLE_API_KEY (minimum)

# 2. Launch (one command)
docker compose up -d --build

# 3. Open
# Frontend:  http://localhost:3000
# API docs:  http://localhost:8000/docs
# Health:    http://localhost:8000/health/ready
```

All 4 services start with health checks and readiness probes. **Demo mode** provides cached golden-path responses for offline operation.

---

## Architecture

**Hexagonal (Ports-and-Adapters)** — the domain core has zero framework imports. All external systems are accessed through protocol interfaces.

```mermaid
graph TB
    subgraph Frontend["Next.js 16 Frontend"]
        UI[React 19 UI<br/>9 WCAG AAA Themes]
        SSEClient[SSE Client<br/>fetch-event-source]
        I18N[next-intl<br/>EN / PT-BR / ES]
    end

    subgraph API["FastAPI API Layer"]
        Routers[REST Routers<br/>+ SSE Streaming]
        Middleware[Auth / Tenant / Rate Limit<br/>Security Headers / RFC 7807]
    end

    subgraph Domain["Domain Core (Zero Framework Imports)"]
        Entities[Entities & Value Objects<br/>StudyPlan / Material / Curriculum]
        Ports[Port Protocols<br/>ChatLLM / VectorStore / UoW]
    end

    subgraph Agents["ailine_agents Package"]
        Planner[PlannerAgent<br/>Pydantic AI 1.58]
        QG[QualityGateAgent<br/>Score 0-100]
        Executor[ExecutorAgent<br/>LangGraph ToolNode]
        Tutor[TutorAgent<br/>Socratic + RAG]
        LG[LangGraph Workflows<br/>Parallel Fan-Out]
    end

    subgraph Adapters["Adapter Layer"]
        SmartRouter[SmartRouter<br/>Weighted Complexity Scoring]
        Anthropic[Anthropic<br/>Claude Opus / Sonnet / Haiku]
        OpenAI[OpenAI<br/>GPT-5.2]
        Gemini[Google Gemini<br/>Gemini 3]
        PGVector[pgvector HNSW<br/>PostgreSQL 16]
        Redis[Redis 7.x<br/>SSE Replay + Cache]
    end

    UI --> SSEClient
    SSEClient -->|SSE 14 Event Types| Routers
    I18N --> UI
    Routers --> Middleware
    Middleware --> Domain
    Domain --> Ports
    Ports --> Agents
    Agents --> LG
    LG --> SmartRouter
    SmartRouter --> Anthropic
    SmartRouter --> OpenAI
    SmartRouter --> Gemini
    Ports --> PGVector
    Ports --> Redis
```

### AI Pipeline Flow

```mermaid
graph LR
    A[Teacher Request<br/>+ Accessibility Profile] --> B{Parallel Fan-Out}
    B --> C[RAG Search]
    B --> D[Profile Analyzer]
    C --> E[PlannerAgent]
    D --> E
    E --> F[QualityGateAgent<br/>Score 0-100]
    F -->|Score >= 80| G[ExecutorAgent<br/>Tool Calling]
    F -->|Score < 80| H[Refine<br/>max 2 iterations]
    H --> E
    G --> I[Export Formatter<br/>10 Variants]
    I --> J[SSE Stream<br/>14 Typed Events]
```

### Project Structure

```
agents/              # ailine_agents package — 5 Pydantic AI agents + LangGraph workflows
runtime/
  ailine_runtime/
    domain/          # Pure entities + port protocols (zero imports)
    adapters/        # Anthropic, OpenAI, Gemini, pgvector, ChromaDB adapters
    app/             # Use cases: plan generation, tutor chat, RAG, authz
    api/             # FastAPI routers + middleware + SSE streaming
    accessibility/   # Quality gate + 10 export variants
frontend/            # Next.js 16, React 19, Tailwind 4, 9 WCAG AAA themes
skills/              # 17 SKILL.md files (agentskills.io spec-compliant)
control_docs/        # 7 canonical engineering docs (498 lines total)
docs/                # Judge packet, demo script, feature map, architecture diagrams
```

See [Architecture Diagrams](docs/architecture-diagram.md) (8 Mermaid diagrams) and [System Design](control_docs/SYSTEM_DESIGN.md) for details.

---

## Technology Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| **Backend** | Python 3.13, FastAPI 0.129, SQLAlchemy 2.x async | API, data access, SSE streaming |
| **AI Agents** | Pydantic AI 1.58, LangGraph 1.0.8 | Typed agents with workflow orchestration |
| **LLMs** | Claude (Opus/Sonnet/Haiku), GPT-5.2, Gemini 3 | Multi-provider with SmartRouter |
| **Embeddings** | gemini-embedding-001 @ 1536d | Matryoshka truncation for RAG |
| **Vector Store** | pgvector 0.8 (HNSW) on PostgreSQL 16 | Semantic search with tenant isolation |
| **Frontend** | Next.js 16, React 19, Tailwind 4, React Compiler 1.0 | SSR, streaming, auto-memoization |
| **Accessibility** | 9 CSS themes, VLibras, MediaPipe, ElevenLabs TTS | WCAG AAA universal design |
| **i18n** | next-intl 4.8.2 | 3 locales (EN, PT-BR, ES) |
| **Infrastructure** | Docker Compose, Redis 7.x, GitHub Actions CI | One-command deployment, 9-job CI |
| **Testing** | pytest, Vitest, Playwright, axe-core | 3,300+ tests across 4 layers |

---

## Screenshots

### Dashboard — Bento Grid with Live Stats
<p align="center">
  <img src="polished-dashboard-en.png" alt="AiLine Dashboard — English" width="800" />
</p>

### Plan Generation Wizard
<p align="center">
  <img src="polished-wizard-ptbr.png" alt="AiLine Plan Wizard — Portuguese" width="800" />
</p>

### Mobile Responsive
<p align="center">
  <img src="polished-mobile-ptbr.png" alt="AiLine Mobile View — Portuguese" width="400" />
</p>

### Multi-Language Support
<p align="center">
  <img src="new-dashboard-es.png" alt="AiLine Dashboard — Spanish" width="800" />
</p>

---

## Testing

```bash
# Run everything inside Docker (source of truth)
docker compose up -d --build
docker compose exec api bash -c "cd /app && uv run pytest -v --cov"
docker compose exec -T frontend pnpm test

# E2E requires Playwright Chromium and its dependencies in the frontend
# container. The default test image does not include the browser.
docker compose exec -T frontend pnpm e2e

# Local backend and agent commands each start at the repository root.

# Backend — 1,940+ tests
cd runtime && uv run pytest -v --cov

# Agents — 277 tests
cd agents && uv run pytest -v

# Live API — 65 tests (API keys required)
cd runtime && uv run pytest -m live_llm -v --timeout=120
```

---

## Documentation

| Document | Description |
|----------|-------------|
| [Judge Packet](docs/judge-packet.md) | 1-page project summary for judges |
| [Demo Script](docs/demo-script.md) | 3-minute "Meet Ana" demo narrative |
| [Feature Map](docs/feature-map.md) | 190+ features across 12 capability areas |
| [Architecture Diagrams](docs/architecture-diagram.md) | 8 Mermaid diagrams |
| [System Design](control_docs/SYSTEM_DESIGN.md) | Architecture, data flows, 60 ADR log |
| [Test Strategy](control_docs/TEST.md) | Test matrix, coverage targets, how to run |
| [Security](control_docs/SECURITY.md) | Threat model, compliance, access control |
| [Run & Deploy](control_docs/RUN_DEPLOY.md) | Docker Compose, local dev, GCP deployment |

---

## Key Engineering Decisions (3 of 60 ADRs)

**ADR-001: Hexagonal Architecture** — Domain core has zero framework imports. Swapping ChromaDB to pgvector required changing one adapter file. Adding Gemini as a third LLM provider required one adapter. The domain layer remained untouched.

**ADR-049: Multi-LLM Smart Routing** — Weighted complexity scoring (tokens 0.25, structured output 0.25, tools 0.25, history 0.15, intent 0.10) routes each request to the optimal model tier. Hard overrides prevent cheap models from handling tool-use or strict JSON tasks.

**ADR-054/055: SSE Replay + Terminal Guarantee** — 14 typed events stored in Redis ZSET (score=seq, TTL 30min). RunContext async context manager guarantees exactly one terminal event per run. No stuck spinners. No phantom runs. No lost work on reconnect.

---

## Author

**Rafael Bittencourt** — Creator & Lead Engineer

- Email: rafaelobitten@gmail.com
- LinkedIn: [Rafael Bittencourt](https://www.linkedin.com/in/rafael-bittencourt-54236858)
- X/Twitter: [@rafaelobitten](https://x.com/rafaelobitten)

---

## License

This project is licensed under the **MIT License** — see [LICENSE](LICENSE) for details.

---

<p align="center">
  <img src="https://img.shields.io/badge/Powered_by-Claude_Opus_4.6-7C3AED?style=for-the-badge&logo=anthropic&logoColor=white" alt="Powered by Claude Opus 4.6" />
</p>

<p align="center">
  <strong>AiLine: Every student deserves a lesson designed for them.</strong><br/>
  <em>190+ features. 3,300+ tests. 60 ADRs. 5 AI agents. 17 skills. 4 LLM providers. 9 accessibility themes. Built in one week.</em>
</p>

<p align="center">
  Created by <a href="https://www.linkedin.com/in/rafael-bittencourt-54236858">Rafael Bittencourt</a> for the <strong>"Built with Opus 4.6"</strong> Hackathon (Feb 10-16, 2026)
</p>
