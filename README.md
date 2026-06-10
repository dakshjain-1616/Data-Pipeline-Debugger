# Data Pipeline Debugger

> Built autonomously using **[NEO](https://heyneo.com)** — Your Autonomous AI Engineering Agent
>
> [![VS Code Extension](https://img.shields.io/badge/VS%20Code-NEO%20Extension-007ACC?logo=visualstudiocode&logoColor=white)](https://marketplace.visualstudio.com/items?itemName=NeoResearchInc.heyneo)  [![Cursor Extension](https://img.shields.io/badge/Cursor-NEO%20Extension-000000?logo=cursor&logoColor=white)](https://marketplace.cursorapi.com/items/?itemName=NeoResearchInc.heyneo)  [![NEO MCP](https://img.shields.io/badge/NEO-MCP%20Docs-8B5CF6?logo=bookstack&logoColor=white)](https://docs.heyneo.com/neo-mcp)
>
> [![Open in VS Code](https://img.shields.io/badge/Open%20in-VS%20Code-007ACC?logo=visualstudiocode)](https://vscode.dev/)
> [![Open in Cursor](https://img.shields.io/badge/Open%20in-Cursor-000000?logo=cursor)](https://cursor.sh/)

An autonomous debugging platform for complex data pipelines. Upload your Airflow, dbt, Spark, or custom ETL logs and artifacts, and watch Claude conduct a structured investigation — forming hypotheses, gathering evidence, validating them, and producing actionable remediation recommendations.

---

## What This Platform Does

When a data pipeline breaks, the debugging process is painful: sifting through thousands of log lines, checking multiple systems, forming guesses, and eventually finding the real cause buried somewhere in a stack trace. This platform replaces that manual process with a structured AI investigation.

You create a debug session, tell it the pipeline type, and upload whatever evidence you have — log files, JSON or YAML schemas, execution traces, sample datasets. The AI investigation engine sends all of that to Claude along with a structured prompt that walks through the scientific method: hypothesis formation, evidence evaluation, validation, root-cause identification, and remediation.

The investigation runs asynchronously. Progress streams to your browser via Server-Sent Events so you see each step as it happens. When complete, you get a findings dashboard showing the root cause with a confidence score, the evidence that supported it, the hypotheses that were dismissed and why, and a full audit trail with timestamps. A remediation panel then gives you the immediate fix, a code or config snippet to apply, a prevention strategy, and a monitoring recommendation.

---

## Architecture

```mermaid
flowchart TB
    subgraph Browser["Browser (React 18 + Tailwind)"]
        SC[SessionCreator]
        AU[ArtifactUploader]
        IS[InvestigationStream — SSE]
        FD[FindingsDashboard]
        RP[RemediationPanel]
    end

    subgraph Backend["FastAPI Backend (Python 3.11+)"]
        M[main.py — 8 endpoints]
        AP[artifact_parser.py]
        IE[investigation_engine.py]
        subgraph Adapters["Pipeline Adapters"]
            AA[airflow_adapter.py]
            DA[dbt_adapter.py]
            SA[spark_adapter.py]
        end
        DB[(SQLite — Sessions, Artifacts, Steps, Findings)]
    end

    subgraph Claude["Anthropic API"]
        C[claude-sonnet-4-20250514]
    end

    Browser -->|HTTP / SSE| M
    M --> AP
    M --> IE
    AP --> Adapters
    IE --> Adapters
    IE -->|streaming| C
    IE -->|save steps| DB
    M <-->|ORM| DB
```

The investigation engine is the core of the backend. It pulls all uploaded artifacts for a session, runs them through the appropriate pipeline adapter to extract structured context (log patterns, DAG names, error codes), builds a comprehensive prompt, and calls Claude with streaming enabled. Each chunk of Claude's response is parsed into investigation steps and saved to SQLite in real time, so the SSE stream to the browser reflects actual database writes rather than in-memory state.

Pipeline adapters encapsulate the knowledge about each data platform. The Airflow adapter knows how to extract task IDs, DAG names, and executor errors from Airflow log format. The dbt adapter recognizes dbt run output and model compilation failures. The Spark adapter parses Spark executor logs and stage failure patterns. Each adapter also provides a set of diagnostic commands — specific CLI commands relevant to that platform — that Claude can reference in its recommendations.

---

## Prerequisites

- Python 3.11 or newer
- Node.js 18 or newer
- An Anthropic API key from [console.anthropic.com](https://console.anthropic.com/)

---

## Getting Started

### Set Up the Environment

```bash
cp .env.example .env
# Edit .env and set ANTHROPIC_API_KEY=sk-ant-your-key-here
```

### Run the Backend

```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --reload
```

The API starts at `http://localhost:8000`. Visit `http://localhost:8000/docs` for the interactive API explorer.

### Run the Frontend

Open a second terminal:

```bash
cd frontend
npm install
npm run dev
```

The UI opens at `http://localhost:5173`.

### Run with Docker (Production Mode)

```bash
cp .env.example .env
# Set ANTHROPIC_API_KEY in .env
docker compose up --build
```

Docker Compose builds the backend on port 8000 and the frontend behind Nginx on port 80. The backend has a health check at `/api/health` that gates the frontend container startup.

---

## Running Tests

```bash
cd backend && python -m pytest tests/ -v
```

32 tests — all 3 pipeline adapters, artifact parsing, investigation engine, SSE callbacks. Runs in under a second.

---

## API Reference

| Method | Path | What it does |
|--------|------|--------------|
| POST | `/api/sessions` | Create a new debug session |
| GET | `/api/sessions` | List all sessions with status |
| GET | `/api/sessions/{id}` | Fetch session details |
| POST | `/api/sessions/{id}/artifacts` | Upload an artifact (log, schema, trace, dataset) |
| DELETE | `/api/sessions/{id}/artifacts/{artifact_id}` | Remove an artifact |
| POST | `/api/sessions/{id}/investigate` | Start the AI investigation |
| GET | `/api/sessions/{id}/investigation/stream` | SSE stream — live investigation steps |
| GET | `/api/sessions/{id}/findings` | Fetch confirmed findings with evidence |
| GET | `/api/sessions/{id}/report` | Export a Markdown investigation report |
| GET | `/api/health` | Health check |

---

## Project Structure

```
data-pipeline-debugger/
├── backend/
│   ├── main.py                        # FastAPI app, all 10 endpoints
│   ├── models.py                      # DebugSession, Artifact, InvestigationStep, Finding
│   ├── schemas.py                     # Pydantic validation schemas
│   ├── database.py                    # SQLAlchemy engine, session management
│   ├── services/
│   │   ├── investigation_engine.py    # Core Claude-powered investigation loop
│   │   └── artifact_parser.py        # Log/schema/trace/dataset parsers
│   ├── pipeline_adapters/
│   │   ├── base_adapter.py           # Abstract base with shared interface
│   │   ├── airflow_adapter.py        # Airflow-specific log parsing + diagnostics
│   │   ├── dbt_adapter.py            # dbt-specific log parsing + diagnostics
│   │   └── spark_adapter.py          # Spark-specific log parsing + diagnostics
│   ├── requirements.txt
│   ├── Dockerfile
│   └── tests/
│       ├── test_adapters.py          # 15 adapter and parser tests
│       └── test_investigation.py     # 17 investigation engine tests
├── frontend/
│   ├── src/
│   │   ├── App.tsx                   # Sidebar layout — sessions, tabs
│   │   ├── components/
│   │   │   ├── SessionCreator.tsx    # New session form
│   │   │   ├── ArtifactUploader.tsx  # File upload + type selector
│   │   │   ├── InvestigationStream.tsx # SSE real-time step display
│   │   │   ├── FindingsDashboard.tsx # Root cause, evidence, dismissed hypotheses
│   │   │   └── RemediationPanel.tsx  # Fix snippet, prevention, monitoring
│   │   ├── api/client.ts            # Typed fetch wrappers, SSE helper
│   │   └── types/index.ts           # TypeScript interfaces
│   ├── Dockerfile
│   ├── package.json
│   └── vite.config.ts
├── sample_data/
│   ├── airflow_sample.log           # Realistic Airflow DAG execution log
│   ├── dbt_sample.log               # Realistic dbt run output with failures
│   └── spark_sample.log             # Realistic Spark executor log
├── docker-compose.yml
└── .env.example
```

---

## Sample Data

The `sample_data/` directory contains three realistic multi-line logs you can use for testing immediately without a live pipeline:

- `airflow_sample.log` — A scheduled DAG run with task executions, SQL queries, and a downstream failure
- `dbt_sample.log` — A dbt run across 25 models with incremental models and failing tests
- `spark_sample.log` — A Spark revenue aggregation job with executor memory and stage failure details

Upload any of these through the Artifact Uploader, set the pipeline type to match, and click Investigate.

---

## Key Design Decisions

**Hypothesis-driven structure** — The investigation prompt instructs Claude to follow a structured methodology: form 3–5 hypotheses based on initial evidence, determine what would confirm or deny each, evaluate the evidence, rank by likelihood, then commit to a root cause. This prevents Claude from jumping to conclusions and produces a traceable reasoning chain.

**Pipeline adapter pattern** — Rather than one generic log parser, each supported platform has its own adapter. The adapter provides Claude with platform-specific context: Airflow's DAG/task structure, dbt's model compilation graph, Spark's stage/executor model. This domain knowledge dramatically improves the quality of Claude's investigation because the prompt is grounded in how that platform actually works.

**SSE for investigation progress** — The investigation runs in a background asyncio task. Each step (hypothesis, evidence, validation, finding) is both saved to the database and pushed through an SSE stream. If the browser disconnects and reconnects, the client can fetch the already-saved steps from the database — the stream and the database are always in sync.

**No hardcoded keys** — `ANTHROPIC_API_KEY` is read from environment only. All other configuration (ports, DB path) has documented defaults in `.env.example`.

---

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `ANTHROPIC_API_KEY` | Yes | — | Your Anthropic API key |
| `DATABASE_URL` | No | `sqlite:///./backend/debugger.db` | SQLite path |
| `BACKEND_HOST` | No | `0.0.0.0` | Bind address |
| `BACKEND_PORT` | No | `8000` | Port |

---

## Verified Results

The backend ships with 32 tests covering all three pipeline adapters (Airflow, dbt, Spark), artifact parsing for all supported file types, investigation engine prompt building, SSE progress callbacks, and the no-API-key fallback path. All Claude calls are mocked, so the suite runs in about half a second. The frontend builds cleanly to a 164 KB JS bundle.

**AI-powered investigation (DeepSeek V4 Flash via OpenRouter):** With an API key set, the engine sends all uploaded artifacts to DeepSeek V4 Flash and streams the response over SSE in real time. For a Spark pipeline failure, the model produced four structured steps. Hypothesis formation generated five candidates with explicit likelihood percentages, ranking resource exhaustion at 75%. Evidence analysis confirmed the OOM hypothesis by citing the specific Java exception at Stage 3 Task 42 and dismissed the configuration error hypothesis after noting zero config changes across 50 prior runs. Root cause named data skew on an unsalted join key with 85% confidence, pointing to a partition processing 8.5 GB against a median of under 200 MB. Remediation gave three layers: an immediate memory flag, a salted-join code change, and an Adaptive Query Execution prevention strategy. Without an API key the engine falls back to a deterministic simulation of the same scenario.