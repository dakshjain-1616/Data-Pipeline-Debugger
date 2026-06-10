# Long-Running Data Pipeline Debugger Platform

## Goal
Build a full-stack production-ready autonomous debugging platform for complex data systems — accepting logs, schemas, execution traces, and sample datasets, then conducting a structured AI-powered investigation with Claude, producing hypotheses, root-cause analysis, and actionable remediation.

## Research Summary
- **Anthropic Python SDK**: Uses `anthropic` package with `client.messages.create(stream=True)` for streaming. Async streaming uses `await client.messages.create(max_tokens=..., messages=[...], stream=True)`. Latest model ID confirmed: `claude-sonnet-4-20250514`.
- **FastAPI SSE**: FastAPI supports SSE via `StreamingResponse` or `EventSourceResponse` from `fastapi.sse` (Starlette-based). Use `yield` with `text/event-stream` content type for streaming investigation progress.
- **React + Vite + Tailwind**: Standard scaffolding. SSE in frontend uses `EventSource` API.
- **SQLite + SQLAlchemy**: Works well for session-based debugging workloads.

## Approach
Build backend-first (API routes, DB models, Claude integration), then frontend (React components), then Docker and sample data. Follow the required file structure exactly. All Claude API calls use only `claude-sonnet-4-20250514`.

## Subtasks

### Subtask 1: Backend Core — Database, Models, Schemas
- Create `backend/database.py`: SQLAlchemy engine + session setup with SQLite
- Create `backend/models.py`: SQLAlchemy ORM models for:
  - `DebugSession`: id, name, pipeline_type, description, status (investigating/complete/failed), created_at, updated_at
  - `Artifact`: id, session_id (FK), name, file_type (log/schema/trace/dataset), content (text), created_at
  - `InvestigationStep`: id, session_id (FK), step_type (hypothesis/evidence/validation/root_cause/remediation), content (JSON), step_number, created_at
  - `Finding`: id, session_id (FK), finding_type (root_cause/dismissed_hypothesis/remediation), title, content (JSON), confidence_score (float), created_at
- Create `backend/schemas.py`: Pydantic models for request/response validation
- Database auto-creates tables on startup

### Subtask 2: Backend — Artifact Parser Service
- Create `backend/services/artifact_parser.py`:
  - `parse_log(content, file_type)` — detect log format (Airflow/dbt/Spark via regex patterns), extract errors, warnings, timestamps
  - `parse_schema(content)` — parse JSON/YAML schema definitions, extract table/column/type info
  - `parse_trace(content)` — parse execution traces, extract step timings, failure points
  - `parse_dataset(content)` — parse CSV/JSON sample data, detect schema, count rows, detect anomalies

### Subtask 3: Backend — Pipeline Adapters
- Create `backend/pipeline_adapters/base_adapter.py`: Abstract base class with `get_investigation_prompt_context()`, `suggest_diagnostic_commands()`, `parse_pipeline_logs()`
- Create `backend/pipeline_adapters/airflow_adapter.py`: Airflow-specific — DAG runs, task instances, logs. Suggests `airflow tasks test`, `airflow dags report` etc.
- Create `backend/pipeline_adapters/dbt_adapter.py`: dbt-specific — model runs, tests, compiled SQL. Suggests `dbt debug`, `dbt test`, `dbt run --full-refresh` etc.
- Create `backend/pipeline_adapters/spark_adapter.py`: Spark-specific — job stages, shuffle metrics, executor logs. Suggests Spark UI checks, `spark-submit` flags etc.

### Subtask 4: Backend — Investigation Engine (Claude-powered)
- Create `backend/services/investigation_engine.py`:
  - `run_investigation(session_id, db_session)` — async function that:
    1. Gathers all artifacts for the session
    2. Selects appropriate pipeline adapter
    3. Builds a structured prompt with artifact context
    4. Calls `claude-sonnet-4-20250514` with streaming to: form hypotheses → gather evidence → validate → root cause → remediation
    5. Each step parsed from Claude's response and saved to `InvestigationStep` table
    6. Final findings (confirmed root causes, dismissed hypotheses, remediations) saved to `Finding` table
    7. Updates session status to complete/failed
  - Handles API errors, rate limits with retries
  - Streams progress via callback mechanism (used by SSE endpoint)

### Subtask 5: Backend — Main FastAPI App & Routes
- Create `backend/main.py`: FastAPI application with CORS middleware (allow frontend origin)
  - `POST /api/sessions` — create debug session
  - `GET /api/sessions` — list all sessions
  - `GET /api/sessions/{id}` — get session details
  - `POST /api/sessions/{id}/artifacts` — upload artifact (multipart form)
  - `DELETE /api/sessions/{id}/artifacts/{artifact_id}` — delete artifact
  - `POST /api/sessions/{id}/investigate` — start investigation (runs in background thread, returns immediately)
  - `GET /api/sessions/{id}/investigation/stream` — SSE stream of investigation progress
  - `GET /api/sessions/{id}/findings` — get all findings for a session
  - `GET /api/sessions/{id}/report` — generate and return exportable Markdown report
  - Error handling with proper HTTP status codes
  - File upload validation (type, size limits)

### Subtask 6: Backend — Tests
- Create `backend/tests/__init__.py`
- Create `backend/tests/test_investigation.py`: Mock Claude API, test investigation flow end-to-end
- Create `backend/tests/test_adapters.py`: Test each pipeline adapter's prompt context generation
- Create `backend/requirements.txt`: All Python dependencies

### Subtask 7: Frontend — Setup & Types
- Initialize frontend project with Vite + React + TypeScript + Tailwind CSS
- Create `frontend/src/types/index.ts`: TypeScript interfaces matching backend schemas
- Create `frontend/src/api/client.ts`: API client with all endpoints, SSE helper

### Subtask 8: Frontend — Components
- Create `frontend/src/components/SessionCreator.tsx`: Form for creating debug sessions (name, pipeline type dropdown, description)
- Create `frontend/src/components/ArtifactUploader.tsx`: Upload area with file type selector, paste text area
- Create `frontend/src/components/InvestigationStream.tsx`: Real-time SSE stream showing investigation steps as they arrive
- Create `frontend/src/components/FindingsDashboard.tsx`: Visual display of root cause, confidence, evidence, dismissed hypotheses
- Create `frontend/src/components/RemediationPanel.tsx`: Display immediate fix, code snippet, prevention, monitoring suggestion
- Create `frontend/src/App.tsx`: Main app layout — sidebar with sessions list, main content area with tabs

### Subtask 9: Docker & Configuration
- Create `docker-compose.yml`: Service definitions for backend and frontend
- Create `backend/Dockerfile`: Python 3.11 image with dependencies
- Create `frontend/Dockerfile`: Node 18 build + nginx serve (or dev mode)
- Create `.env.example`: Document all required environment variables (ANTHROPIC_API_KEY, etc.)

### Subtask 10: Sample Data & Final Integration
- Create `sample_data/airflow_sample.log`: Realistic Airflow DAG run log with errors, task failures, retries
- Create `sample_data/dbt_sample.log`: Realistic dbt run log with model failures, test errors
- Create `sample_data/spark_sample.log`: Realistic Spark job log with shuffle errors, stage failures
- Run all backend tests (pytest) and ensure they pass
- Run frontend build checks (TypeScript compilation, vite build)

## Deliverables
| File Path | Description |
|-----------|-------------|
| `/home/azureuser/june10/projects/data-pipeline-debugger/backend/main.py` | FastAPI application with all routes |
| `/home/azureuser/june10/projects/data-pipeline-debugger/backend/models.py` | SQLAlchemy ORM models |
| `/home/azureuser/june10/projects/data-pipeline-debugger/backend/schemas.py` | Pydantic request/response schemas |
| `/home/azureuser/june10/projects/data-pipeline-debugger/backend/database.py` | SQLite database setup |
| `/home/azureuser/june10/projects/data-pipeline-debugger/backend/services/investigation_engine.py` | Claude-powered autonomous investigation |
| `/home/azureuser/june10/projects/data-pipeline-debugger/backend/services/artifact_parser.py` | Log, schema, trace, dataset parsing |
| `/home/azureuser/june10/projects/data-pipeline-debugger/backend/pipeline_adapters/base_adapter.py` | Abstract pipeline adapter |
| `/home/azureuser/june10/projects/data-pipeline-debugger/backend/pipeline_adapters/airflow_adapter.py` | Airflow-specific adapter |
| `/home/azureuser/june10/projects/data-pipeline-debugger/backend/pipeline_adapters/dbt_adapter.py` | dbt-specific adapter |
| `/home/azureuser/june10/projects/data-pipeline-debugger/backend/pipeline_adapters/spark_adapter.py` | Spark-specific adapter |
| `/home/azureuser/june10/projects/data-pipeline-debugger/backend/requirements.txt` | Python dependencies |
| `/home/azureuser/june10/projects/data-pipeline-debugger/backend/tests/test_investigation.py` | Investigation engine tests |
| `/home/azureuser/june10/projects/data-pipeline-debugger/backend/tests/test_adapters.py` | Pipeline adapter tests |
| `/home/azureuser/june10/projects/data-pipeline-debugger/frontend/src/App.tsx` | Main frontend app |
| `/home/azureuser/june10/projects/data-pipeline-debugger/frontend/src/components/SessionCreator.tsx` | Session creation form |
| `/home/azureuser/june10/projects/data-pipeline-debugger/frontend/src/components/ArtifactUploader.tsx` | Artifact upload component |
| `/home/azureuser/june10/projects/data-pipeline-debugger/frontend/src/components/InvestigationStream.tsx` | SSE investigation stream display |
| `/home/azureuser/june10/projects/data-pipeline-debugger/frontend/src/components/FindingsDashboard.tsx` | Findings visual display |
| `/home/azureuser/june10/projects/data-pipeline-debugger/frontend/src/components/RemediationPanel.tsx` | Remediation recommendations display |
| `/home/azureuser/june10/projects/data-pipeline-debugger/frontend/src/api/client.ts` | API client with SSE |
| `/home/azureuser/june10/projects/data-pipeline-debugger/frontend/src/types/index.ts` | TypeScript type definitions |
| `/home/azureuser/june10/projects/data-pipeline-debugger/docker-compose.yml` | Docker Compose configuration |
| `/home/azureuser/june10/projects/data-pipeline-debugger/sample_data/*.log` | Realistic sample log files |
| `/home/azureuser/june10/projects/data-pipeline-debugger/.env.example` | Environment variable reference |

## Evaluation Criteria
- All backend routes return correct HTTP status codes for success and error cases
- SSE stream delivers investigation steps in real-time
- Claude API calls use only `claude-sonnet-4-20250514` model ID
- File upload validates types and sizes
- All pytest tests pass
- Frontend TypeScript compiles without errors
- Docker Compose builds and runs both services
- Sample log files are realistic and parseable
- The investigation flow completes end-to-end: session create → upload artifacts → start investigation → stream progress → view findings → export report

## Notes
- No GPU needed — pure CPU inference via Claude API
- ANTHROPIC_API_KEY must be in .env for Claude integration to work
- Frontend dev server runs on port 5173, backend on port 8000
- All Claude prompts use structured XML formatting for reliable parsing