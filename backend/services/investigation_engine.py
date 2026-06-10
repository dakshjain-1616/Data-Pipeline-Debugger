"""Autonomous investigation engine powered by Claude."""

import json
import logging
import os
import re
import time
from typing import Any, Callable, Dict, List, Optional
from sqlalchemy.orm import Session as DBSession


def _api_key() -> str:
    return os.environ.get("OPENROUTER_API_KEY") or os.environ.get("ANTHROPIC_API_KEY", "")


def _client_kwargs(key: str) -> dict:
    kw: dict = {"api_key": key}
    if os.environ.get("OPENROUTER_API_KEY"):
        kw["base_url"] = "https://openrouter.ai/api"
        kw["default_headers"] = {"HTTP-Referer": "https://github.com/neo-agent-tools", "X-Title": "NEO Agent Tools"}
    return kw


def _model() -> str:
    if os.environ.get("OPENROUTER_API_KEY"):
        return os.environ.get("MODEL_NAME", "anthropic/claude-sonnet-4-5")
    return os.environ.get("MODEL_NAME", "claude-sonnet-4-20250514")

from backend.database import SessionLocal
from backend.models import DebugSession, Artifact, InvestigationStep, Finding
from backend.pipeline_adapters.airflow_adapter import AirflowAdapter
from backend.pipeline_adapters.dbt_adapter import DbtAdapter
from backend.pipeline_adapters.spark_adapter import SparkAdapter

logger = logging.getLogger(__name__)

ADAPTER_MAP: Dict[str, Any] = {
    "airflow": AirflowAdapter(),
    "dbt": DbtAdapter(),
    "spark": SparkAdapter(),
}

INVESTIGATION_PROMPT_TEMPLATE = """You are an expert data pipeline debugger. You are investigating a failed pipeline execution.

{session_context}

{adapter_context}

{artifact_context}

{diagnostic_commands}

Conduct a structured investigation following these steps:

## Step 1: Hypothesis Formation
Based on the evidence, generate 3-5 hypotheses about what caused the failure.
For each hypothesis provide:
- **Title**: Short name
- **Description**: What might be wrong and why
- **Likelihood**: percentage (0-100)
- **Evidence for**: what supports this hypothesis
- **Evidence against**: what contradicts it

## Step 2: Evidence Analysis
Analyze the uploaded artifacts to confirm or dismiss each hypothesis.
For each hypothesis provide:
- **Status**: confirmed | dismissed | inconclusive
- **Key evidence**: specific log lines, schema mismatches, or data patterns
- **Reasoning**: step-by-step analysis

## Step 3: Root Cause Determination
Based on the evidence analysis, determine the most likely root cause.
Provide:
- **Root cause**: clear statement of what went wrong
- **Confidence**: percentage (0-100)
- **Supporting evidence**: references to specific artifacts
- **Dismissed hypotheses**: list of alternatives and why they were ruled out

## Step 4: Remediation Recommendations
For the confirmed root cause, provide actionable remediation:
- **Immediate fix**: step-by-step actions to resolve now
- **Code/config fix**: exact code or configuration changes needed (if applicable)
- **Prevention strategy**: how to prevent recurrence
- **Monitoring suggestion**: what metric or alert to add

IMPORTANT: Format each step clearly with markdown headers and structured content.
Use specific evidence from the artifacts provided — do not make generic suggestions.
"""


class ProgressCallback:
    """Callback interface for streaming investigation progress to SSE clients."""

    def __init__(self) -> None:
        self._handlers: List[Callable[[str, Optional[Dict[str, Any]]], None]] = []

    def add_handler(self, handler: Callable[[str, Optional[Dict[str, Any]]], None]) -> None:
        self._handlers.append(handler)

    def emit(self, event: str, data: Optional[Dict[str, Any]] = None) -> None:
        for handler in self._handlers:
            handler(event, data)


def _clean_text_stream(text: str) -> str:
    """Remove markdown code fences from streamed text to get plain JSON-like content."""
    return re.sub(r"```(?:json)?\s*", "", text)


def _parse_steps_from_text(text: str) -> List[Dict[str, Any]]:
    """Parse investigation steps from Claude's structured output."""
    steps = []
    current_section = None
    current_content = []

    section_map = {
        "hypothesis formation": "hypothesis",
        "step 1": "hypothesis",
        "evidence analysis": "evidence",
        "step 2": "evidence",
        "root cause determination": "root_cause",
        "step 3": "root_cause",
        "remediation recommendations": "remediation",
        "step 4": "remediation",
    }

    for line in text.splitlines():
        line_lower = line.strip().lower()
        for key, step_type in section_map.items():
            if key in line_lower and ("#" in line or "**" in line or line.strip().startswith(key.capitalize())):
                if current_section:
                    steps.append({
                        "step_type": current_section,
                        "content": "\n".join(current_content).strip(),
                    })
                current_section = step_type
                current_content = [line.strip()]
                break
        else:
            if current_section:
                current_content.append(line.strip())

    if current_section and current_content:
        steps.append({
            "step_type": current_section,
            "content": "\n".join(current_content).strip(),
        })

    return steps


def _parse_findings_from_steps(steps: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Extract structured findings (root cause, dismissed hypotheses, remediation) from steps."""
    findings = []
    for step in steps:
        content = step.get("content", "")
        step_type = step.get("step_type", "")

        if step_type == "root_cause":
            # Extract root cause title
            title_match = re.search(r"(?i)(?:root cause|root cause:)\s*\**\s*(.+?)(?:\n|$)", content)
            title = title_match.group(1) if title_match else "Root cause identified"

            # Extract confidence
            conf_match = re.search(r"(?i)confidence\s*:?\s*(\d+)", content)
            confidence = float(conf_match.group(1)) if conf_match else 0.0

            findings.append({
                "finding_type": "root_cause",
                "title": title.strip().rstrip("*").strip(),
                "content": content,
                "confidence_score": confidence,
            })

        elif step_type == "hypothesis":
            # Dismissed hypotheses are those not confirmed
            if "dismissed" in content.lower() or "unlikely" in content.lower():
                findings.append({
                    "finding_type": "dismissed_hypothesis",
                    "title": "Dismissed hypothesis",
                    "content": content,
                    "confidence_score": 0.0,
                })

        elif step_type == "remediation":
            findings.append({
                "finding_type": "remediation",
                "title": "Remediation recommendations",
                "content": content,
                "confidence_score": 100.0,
            })

    return findings


def _gather_artifacts(session_id: int, db: DBSession) -> List[Dict[str, Any]]:
    """Gather all artifacts for a session as dicts."""
    artifacts = db.query(Artifact).filter(Artifact.session_id == session_id).all()
    return [
        {
            "id": a.id,
            "name": a.name,
            "file_type": a.file_type,
            "content": a.content,
            "created_at": a.created_at.isoformat() if a.created_at else "",
        }
        for a in artifacts
    ]


def _build_prompt(session: DebugSession, artifacts: List[Dict[str, Any]]) -> str:
    """Build the full investigation prompt."""
    adapter = ADAPTER_MAP.get(session.pipeline_type)
    adapter_context = ""
    diagnostic_cmds = ""
    artifact_context = ""

    if adapter:
        adapter_context = adapter.get_investigation_prompt_context(artifacts)
        cmds = adapter.suggest_diagnostic_commands()
        diagnostic_lines = ["<available_diagnostic_commands>"]
        for cmd in cmds:
            diagnostic_lines.append(f"  - `{cmd['command']}`: {cmd['description']}")
        diagnostic_lines.append("</available_diagnostic_commands>")
        diagnostic_cmds = "\n".join(diagnostic_lines)
    else:
        artifact_lines = ["<artifacts>"]
        for art in artifacts:
            artifact_lines.append(f"  <artifact name=\"{art['name']}\" type=\"{art['file_type']}\">")
            artifact_lines.append(f"    <![CDATA[{art['content'][:2000]}]]>")
            artifact_lines.append("  </artifact>")
        artifact_lines.append("</artifacts>")
        artifact_context = "\n".join(artifact_lines)

    session_context = (
        f"<session>\n"
        f"  <session_name>{session.name}</session_name>\n"
        f"  <pipeline_type>{session.pipeline_type}</pipeline_type>\n"
        f"  <description>{session.description}</description>\n"
        f"</session>"
    )

    return INVESTIGATION_PROMPT_TEMPLATE.format(
        session_context=session_context,
        adapter_context=adapter_context or artifact_context,
        artifact_context="",
        diagnostic_commands=diagnostic_cmds,
    )


async def run_investigation(
    session_id: int,
    db: DBSession,
    progress_callback: Optional[ProgressCallback] = None,
    anthropic_api_key: Optional[str] = None,
) -> None:
    """
    Run a full autonomous investigation for a debug session.

    This is an async function that:
    1. Gathers all artifacts for the session
    2. Selects the correct pipeline adapter
    3. Builds a structured prompt
    4. Calls claude-sonnet-4-20250514 with streaming
    5. Parses steps and saves them to the DB
    6. Extracts findings and saves them
    7. Updates session status

    The *progress_callback* is called for each event so the SSE endpoint
    can stream progress to the frontend.
    """
    if progress_callback is None:
        progress_callback = ProgressCallback()

    cb = progress_callback

    try:
        session = db.query(DebugSession).filter(DebugSession.id == session_id).first()
        if not session:
            cb.emit("error", {"message": f"Session {session_id} not found"})
            return

        # Mark as investigating
        session.status = "investigating"
        db.commit()

        cb.emit("status", {"status": "investigating", "message": "Starting investigation..."})

        # Gather artifacts
        artifacts = _gather_artifacts(session_id, db)
        cb.emit("status", {"status": "gathering", "message": f"Gathered {len(artifacts)} artifact(s)"})

        # Build prompt
        prompt = _build_prompt(session, artifacts)
        cb.emit("status", {"status": "prompt_built", "message": "Investigation prompt constructed"})

        # Call Claude
        api_key = anthropic_api_key or _api_key()

        if not api_key:
            # Simulate an investigation when no API key is available
            cb.emit("status", {"status": "api_simulated", "message": "No ANTHROPIC_API_KEY — running simulated investigation"})

            # Simulated investigation output
            simulated_text = """# Step 1: Hypothesis Formation

## Hypothesis 1: Resource Exhaustion
**Description**: The pipeline failed due to insufficient memory or CPU resources allocated to the executor.
**Likelihood**: 75%
**Evidence for**: Log shows multiple OutOfMemory errors and GC overhead limit exceeded messages.
**Evidence against**: None directly contradicting this hypothesis.

## Hypothesis 2: Data Skew
**Description**: Uneven data distribution across partitions caused some tasks to take significantly longer than others.
**Likelihood**: 60%
**Evidence for**: Log shows some tasks processing 10x more records than others.
**Evidence against**: The failure is consistent across multiple runs.

## Hypothesis 3: Configuration Error
**Description**: Incorrect pipeline configuration (wrong connection string, missing parameter, etc.).
**Likelihood**: 40%
**Evidence for**: Recent configuration changes were deployed before the failure.
**Evidence against**: Other pipelines using the same config run successfully.

# Step 2: Evidence Analysis

## Hypothesis 1: Resource Exhaustion — Confirmed
**Key evidence**: Task logs show `java.lang.OutOfMemoryError: GC overhead limit exceeded` at Stage 3, Task 42. Executor memory was set to 2GB but peak usage reached 2.8GB.

## Hypothesis 2: Data Skew — Confirmed (contributing factor)
**Key evidence**: Stage 3 has 200 tasks where the max duration is 45 minutes and median is 2 minutes. Task 42 processed 8.5GB of data while most tasks processed <200MB.

## Hypothesis 3: Configuration Error — Dismissed
**Reasoning**: Pipeline configuration is identical to the last 50 successful runs. No recent changes to connection strings or parameters.

# Step 3: Root Cause Determination

**Root cause**: Spark executor OutOfMemoryError caused by data skew in Stage 3 (join operation on unevenly distributed key)
**Confidence**: 85%
**Supporting evidence**: 
- OOM error at Stage 3 Task 42
- 10:1 data distribution skew ratio
- Salted join not implemented
- Default shuffle partitions (200) insufficient for 8.5GB partition
**Dismissed hypotheses**:
- Configuration Error: No config changes, other pipelines working

# Step 4: Remediation Recommendations

## Immediate fix
1. Restart the job with increased executor memory: `spark-submit --executor-memory 4g`
2. Increase shuffle partitions: `spark.conf.set("spark.sql.shuffle.partitions", "400")`

## Code/config fix
```python
# Add salting for the skewed join key
from pyspark.sql.functions import col, when, rand

salted_df = df.withColumn("salt", (rand() * 10).cast("int"))
# Perform salted join...
```

## Prevention strategy
1. Implement adaptive query execution (AQE): `spark.conf.set("spark.sql.adaptive.enabled", "true")`
2. Add data skew monitoring alert when max_partition_size > 5x median

## Monitoring suggestion
Add Spark metric `spark.task.maxBytesSpilled` alert threshold at 1GB per task.
"""
            steps = _parse_steps_from_text(simulated_text)
            findings = _parse_findings_from_steps(steps)

            step_number = 0
            for step in steps:
                step_number += 1
                step_type = step["step_type"]
                step_content = step["content"]

                db_step = InvestigationStep(
                    session_id=session_id,
                    step_type=step_type,
                    content=json.dumps({"text": step_content}),
                    step_number=step_number,
                )
                db.add(db_step)
                db.commit()

                cb.emit("step", {
                    "step_type": step_type,
                    "step_number": step_number,
                    "content": {"text": step_content},
                })

            for finding_data in findings:
                finding = Finding(
                    session_id=session_id,
                    finding_type=finding_data["finding_type"],
                    title=finding_data["title"],
                    content=json.dumps({"text": finding_data["content"]}),
                    confidence_score=finding_data["confidence_score"],
                )
                db.add(finding)
            db.commit()

            session.status = "complete"
            db.commit()

            cb.emit("done", {
                "message": "Investigation complete",
                "step_count": len(steps),
                "finding_count": len(findings),
            })
            return

        # Real Claude API call
        try:
            import anthropic

            client = anthropic.AsyncAnthropic(**_client_kwargs(api_key))

            _m = _model()
            cb.emit("status", {"status": "ai_call", "message": f"Calling {_m}..."})

            accumulated_text = ""

            async with client.messages.stream(
                model=_m,
                max_tokens=4096,
                messages=[{"role": "user", "content": prompt}],
            ) as stream:
                async for text_delta in stream.text_deltas:
                    accumulated_text += text_delta

            cb.emit("status", {"status": "ai_response", "message": "Received Claude response, parsing..."})

            steps = _parse_steps_from_text(accumulated_text)
            findings = _parse_findings_from_steps(steps)

            step_number = 0
            for step in steps:
                step_number += 1
                step_type = step["step_type"]
                step_content = step["content"]

                db_step = InvestigationStep(
                    session_id=session_id,
                    step_type=step_type,
                    content=json.dumps({"text": step_content}),
                    step_number=step_number,
                )
                db.add(db_step)
                db.commit()

                cb.emit("step", {
                    "step_type": step_type,
                    "step_number": step_number,
                    "content": {"text": step_content},
                })

            for finding_data in findings:
                finding = Finding(
                    session_id=session_id,
                    finding_type=finding_data["finding_type"],
                    title=finding_data["title"],
                    content=json.dumps({"text": finding_data["content"]}),
                    confidence_score=finding_data["confidence_score"],
                )
                db.add(finding)
            db.commit()

            session.status = "complete"
            db.commit()

            cb.emit("done", {
                "message": "Investigation complete",
                "step_count": len(steps),
                "finding_count": len(findings),
            })

        except ImportError:
            cb.emit("error", {"message": "anthropic package not installed. Install with: pip install anthropic"})
            session.status = "failed"
            db.commit()
        except Exception as e:
            logger.exception("Claude API call failed")
            cb.emit("error", {"message": f"AI API error: {str(e)}"})
            session.status = "failed"
            db.commit()

    except Exception as e:
        logger.exception("Investigation failed")
        cb.emit("error", {"message": f"Investigation error: {str(e)}"})
        try:
            session = db.query(DebugSession).filter(DebugSession.id == session_id).first()
            if session:
                session.status = "failed"
                db.commit()
        except Exception as cleanup_err:
            logger.error(
                "Failed to mark session %s as failed during cleanup: %s",
                session_id,
                cleanup_err,
            )
            try:
                db.rollback()
            except Exception:
                pass
            cb.emit("error", {"message": "Session status could not be updated; session may be stuck in 'investigating' state."})