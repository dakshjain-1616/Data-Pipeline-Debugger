"""Tests for the investigation engine — artifact parsing, prompt building, and investigation flow."""

import json
import pytest
from unittest.mock import patch, MagicMock, AsyncMock
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

from backend.database import Base
from backend.models import DebugSession, Artifact, InvestigationStep, Finding
from backend.services.artifact_parser import (
    parse_log,
    parse_schema,
    parse_trace,
    parse_dataset,
    detect_log_format,
)
from backend.services.investigation_engine import (
    _parse_steps_from_text,
    _parse_findings_from_steps,
    _gather_artifacts,
    _build_prompt,
    ProgressCallback,
    run_investigation,
)

# ── In-memory SQLite test DB ────────────────────────────────────────

@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestSession = sessionmaker(bind=engine)
    session = TestSession()
    yield session
    session.close()


# ── Artifact Parser Tests ───────────────────────────────────────────

class TestParseLog:
    def test_detect_airflow_log(self):
        content = """[2025-06-10 14:30:00,001] {taskinstance.py:1000} INFO - Running task
[2025-06-10 14:30:01,002] {taskinstance.py:1000} ERROR - Task failed with exception
DAG: my_scheduled_dag
task_id: extract_data
"""
        fmt = detect_log_format(content)
        assert fmt == "airflow"

    def test_detect_dbt_log(self):
        content = """09:00:01  Running dbt...
09:00:02  Completed model.my_project.my_model
09:00:03  FAIL: test.my_project.unique_id
"""
        fmt = detect_log_format(content)
        assert fmt == "dbt"

    def test_detect_spark_log(self):
        content = """25/06/10 14:30:00 INFO SparkContext: Running Spark version 3.5.0
25/06/10 14:30:01 ERROR Executor: Exception in task
Stage 3 failed due to OOM
"""
        fmt = detect_log_format(content)
        assert fmt == "spark"

    def test_detect_unknown_log(self):
        content = "Just some random text without any pipeline indicators"
        fmt = detect_log_format(content)
        assert fmt == "unknown"

    def test_parse_airflow_log(self):
        content = """[2025-06-10 14:30:00,001] {taskinstance.py:1000} INFO - Starting task
[2025-06-10 14:30:01,002] {taskinstance.py:1000} ERROR - Task failed
[2025-06-10 14:30:02,003] {dag.py:500} WARNING - DAG my_dag retrying
"""
        result = parse_log(content)
        assert result["format"] == "airflow"
        assert result["error_count"] >= 1
        assert result["warning_count"] >= 1
        assert result["line_count"] == 3

    def test_parse_dbt_log(self):
        content = """09:00:01  Running model.my_project.orders
09:00:02  Completed model.my_project.orders
09:00:03  FAIL: test.my_project.not_null_orders_id
✗ test failed
"""
        result = parse_log(content)
        assert result["format"] == "dbt"
        assert result["error_count"] >= 1
        assert result["model_names"] == ["orders"]

    def test_parse_spark_log(self):
        content = """25/06/10 14:30:00 INFO SparkContext: Running Spark
25/06/10 14:30:01 WARN TaskSetManager: Stage 3 contains tasks of very large size
25/06/10 14:30:02 ERROR Executor: Exception in task 42
Traceback (most recent call last):
  File "executor.py", line 100, in run
    raise Exception("OOM")
"""
        result = parse_log(content)
        assert result["format"] == "spark"
        assert result["error_count"] >= 1
        assert result["warning_count"] >= 1


class TestParseSchema:
    def test_parse_json_schema(self):
        content = json.dumps({
            "orders": {
                "id": "integer",
                "customer_id": "integer",
                "amount": "float",
                "created_at": "timestamp",
            },
            "customers": {
                "id": "integer",
                "name": "string",
                "email": "string",
            },
        })
        result = parse_schema(content)
        assert result["type"] == "schema"
        assert result["table_count"] == 2
        table_names = [t["name"] for t in result["tables"]]
        assert "orders" in table_names
        assert "customers" in table_names

    def test_parse_yaml_like_schema(self):
        content = """tables:
  orders:
    id: integer
    amount: float
"""
        result = parse_schema(content)
        assert result["type"] == "schema"
        assert result["table_count"] >= 1 or len(result["raw_fields"]) > 0


class TestParseTrace:
    def test_parse_json_trace(self):
        content = '{"step": "extract", "duration_ms": 1200}\n{"step": "transform", "duration_ms": 3400}\n{"step": "load", "duration_ms": 500}'
        result = parse_trace(content)
        assert result["type"] == "trace"
        assert result["step_count"] == 3


class TestParseDataset:
    def test_parse_csv(self):
        content = "id,name,amount\n1,Alice,100.0\n2,Bob,200.0\n3,Charlie,\n"
        result = parse_dataset(content)
        assert result["type"] == "dataset"
        assert result["format"] == "csv"
        assert result["row_count"] == 3
        assert "id" in result["columns"]
        assert len(result["anomalies"]) >= 1

    def test_parse_json_dataset(self):
        content = '[{"id": 1, "name": "Alice"}, {"id": 2, "name": "Bob"}]'
        result = parse_dataset(content)
        assert result["type"] == "dataset"
        assert result["format"] == "json"
        assert result["row_count"] == 2


# ── Investigation Engine Tests ─────────────────────────────────────

class TestParseSteps:
    def test_parse_simple_steps(self):
        text = """# Step 1: Hypothesis Formation

## Hypothesis 1: Resource Exhaustion
**Description**: Something failed
**Likelihood**: 75%

# Step 2: Evidence Analysis

## Hypothesis 1: Confirmed
**Key evidence**: Log shows OOM

# Step 3: Root Cause Determination

**Root cause**: OOM error
**Confidence**: 85%

# Step 4: Remediation Recommendations

## Immediate fix
Increase memory
"""
        steps = _parse_steps_from_text(text)
        assert len(steps) >= 4
        step_types = [s["step_type"] for s in steps]
        assert "hypothesis" in step_types
        assert "evidence" in step_types
        assert "root_cause" in step_types
        assert "remediation" in step_types

    def test_parse_findings_from_steps(self):
        steps = [
            {"step_type": "hypothesis", "content": "Hypothesis dismissed: unlikely"},
            {"step_type": "root_cause", "content": "**Root cause**: OOM\n**Confidence**: 85"},
            {"step_type": "remediation", "content": "Increase memory"},
        ]
        findings = _parse_findings_from_steps(steps)
        finding_types = [f["finding_type"] for f in findings]
        assert "root_cause" in finding_types
        assert "remediation" in finding_types


class TestGatherArtifacts:
    def test_gather_empty(self, db_session):
        session = DebugSession(name="test", pipeline_type="airflow", description="")
        db_session.add(session)
        db_session.commit()

        artifacts = _gather_artifacts(session.id, db_session)
        assert artifacts == []

    def test_gather_with_artifacts(self, db_session):
        session = DebugSession(name="test", pipeline_type="airflow", description="")
        db_session.add(session)
        db_session.commit()

        artifact = Artifact(
            session_id=session.id,
            name="test.log",
            file_type="log",
            content="ERROR: failure",
        )
        db_session.add(artifact)
        db_session.commit()

        artifacts = _gather_artifacts(session.id, db_session)
        assert len(artifacts) == 1
        assert artifacts[0]["name"] == "test.log"
        assert artifacts[0]["file_type"] == "log"


class TestBuildPrompt:
    def test_build_prompt_airflow(self, db_session):
        session = DebugSession(name="Test Session", pipeline_type="airflow", description="Testing build")
        db_session.add(session)
        db_session.commit()

        artifacts = [
            {"name": "dag.log", "file_type": "log", "content": "ERROR: Task failed", "created_at": "2025-01-01T00:00:00"}
        ]
        prompt = _build_prompt(session, artifacts)
        assert "Apache Airflow" in prompt
        assert "dag.log" in prompt
        assert "claude-sonnet-4-20250514" not in prompt  # Model name is in SDK call, not prompt

    def test_build_prompt_dbt(self, db_session):
        session = DebugSession(name="Test", pipeline_type="dbt", description="")
        db_session.add(session)
        db_session.commit()

        prompt = _build_prompt(session, [])
        assert "dbt" in prompt.lower()


class TestProgressCallback:
    def test_emit_and_handle(self):
        cb = ProgressCallback()
        received = []

        def handler(event, data):
            received.append((event, data))

        cb.add_handler(handler)
        cb.emit("test_event", {"key": "value"})
        assert len(received) == 1
        assert received[0] == ("test_event", {"key": "value"})

    def test_multiple_handlers(self):
        cb = ProgressCallback()
        events = []

        cb.add_handler(lambda e, d: events.append((e, d)))
        cb.add_handler(lambda e, d: events.append((e, d)))

        cb.emit("ping", {"data": 1})
        assert len(events) == 2


@pytest.mark.asyncio
async def test_run_investigation_no_api_key(db_session):
    """Test that investigation runs in simulated mode when no API key is provided."""
    session = DebugSession(name="Investigation Test", pipeline_type="airflow", description="")
    db_session.add(session)
    db_session.commit()

    artifact = Artifact(
        session_id=session.id,
        name="test.log",
        file_type="log",
        content="[2025-06-10 14:30:00,001] {taskinstance.py:1000} ERROR - Task failed\nDAG: my_dag",
    )
    db_session.add(artifact)
    db_session.commit()

    cb = ProgressCallback()
    events = []
    cb.add_handler(lambda e, d: events.append((e, d)))

    await run_investigation(
        session_id=session.id,
        db=db_session,
        progress_callback=cb,
        anthropic_api_key="",
    )

    # Verify session status updated
    db_session.refresh(session)
    assert session.status == "complete"

    # Verify investigation steps were created
    steps = db_session.query(InvestigationStep).filter(
        InvestigationStep.session_id == session.id
    ).all()
    assert len(steps) >= 4  # hypothesis, evidence, root_cause, remediation

    # Verify findings were created
    findings = db_session.query(Finding).filter(
        Finding.session_id == session.id
    ).all()
    assert len(findings) >= 1

    # Verify progress events emitted
    event_types = [e[0] for e in events]
    assert "status" in event_types
    assert "step" in event_types or "done" in event_types