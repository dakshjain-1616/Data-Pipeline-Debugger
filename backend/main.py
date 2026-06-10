"""FastAPI main application — all routes, CORS, and error handling."""

import json
import logging
import os
import asyncio


def _safe_json(raw: str | object) -> object:
    """Parse a JSON string, returning the raw value on failure."""
    if not isinstance(raw, str):
        return raw
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return {"error": "malformed_content", "raw": raw[:500]}
from typing import Optional
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session as DBSession, selectinload

from backend.database import init_db, get_db
from backend.models import DebugSession, Artifact, InvestigationStep, Finding
from backend.schemas import (
    SessionCreate,
    SessionResponse,
    SessionListResponse,
    ArtifactResponse,
    InvestigationStepResponse,
    FindingResponse,
    ReportResponse,
    InvestigationStartResponse,
)
from backend.services.investigation_engine import (
    run_investigation,
    ProgressCallback,
)
from backend.services.artifact_parser import detect_log_format

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Data Pipeline Debugger API",
    version="1.0.0",
    description="Autonomous debugging platform for complex data pipelines",
)

# ── CORS ─────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

MAX_UPLOAD_SIZE = 10 * 1024 * 1024  # 10 MB
ALLOWED_FILE_TYPES = {"log", "schema", "trace", "dataset"}
ALLOWED_MIME_TYPES = {
    "text/plain",
    "application/json",
    "text/csv",
    "application/x-yaml",
    "text/x-yaml",
    "application/octet-stream",
}
ALLOWED_EXTENSIONS = {".log", ".txt", ".json", ".yaml", ".yml", ".csv", ".trace"}


@app.on_event("startup")
def startup():
    """Initialize database tables."""
    init_db()
    logger.info("Database initialized")


# ── Session Routes ──────────────────────────────────────────────────

@app.post("/api/sessions", response_model=SessionResponse, status_code=201)
def create_session(body: SessionCreate, db: DBSession = Depends(get_db)):
    """Create a new debug session."""
    session = DebugSession(
        name=body.name,
        pipeline_type=body.pipeline_type,
        description=body.description,
        status="idle",
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return _session_to_response(session)


@app.get("/api/sessions", response_model=SessionListResponse)
def list_sessions(db: DBSession = Depends(get_db)):
    """List all debug sessions."""
    sessions = (
        db.query(DebugSession)
        .options(
            selectinload(DebugSession.artifacts),
            selectinload(DebugSession.findings),
        )
        .order_by(DebugSession.created_at.desc())
        .all()
    )
    return SessionListResponse(
        sessions=[_session_to_response(s) for s in sessions]
    )


@app.get("/api/sessions/{session_id}", response_model=SessionResponse)
def get_session(session_id: int, db: DBSession = Depends(get_db)):
    """Get a single debug session with details."""
    session = db.query(DebugSession).filter(DebugSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return _session_to_response(session)


# ── Artifact Routes ─────────────────────────────────────────────────

@app.post(
    "/api/sessions/{session_id}/artifacts",
    response_model=ArtifactResponse,
    status_code=201,
)
async def upload_artifact(
    session_id: int,
    file: Optional[UploadFile] = File(None),
    file_type: str = Form(...),
    name: str = Form(...),
    content: str = Form(""),
    db: DBSession = Depends(get_db),
):
    """Upload an artifact (file or text) to a debug session."""
    session = db.query(DebugSession).filter(DebugSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    if file_type not in ALLOWED_FILE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file_type. Must be one of: {', '.join(ALLOWED_FILE_TYPES)}",
        )

    # Read from file upload or text content
    if file:
        raw_content = await file.read()
        if len(raw_content) > MAX_UPLOAD_SIZE:
            raise HTTPException(status_code=413, detail="File too large (max 10 MB)")
        file_content = raw_content.decode("utf-8", errors="replace")
    else:
        if not content.strip():
            raise HTTPException(status_code=400, detail="Content must not be empty")
        file_content = content

    artifact = Artifact(
        session_id=session_id,
        name=name,
        file_type=file_type,
        content=file_content,
    )
    db.add(artifact)
    db.commit()
    db.refresh(artifact)
    return ArtifactResponse(
        id=artifact.id,
        session_id=artifact.session_id,
        name=artifact.name,
        file_type=artifact.file_type,
        content=artifact.content,
        created_at=artifact.created_at,
    )


@app.delete(
    "/api/sessions/{session_id}/artifacts/{artifact_id}",
    status_code=204,
)
def delete_artifact(session_id: int, artifact_id: int, db: DBSession = Depends(get_db)):
    """Delete an artifact from a session."""
    artifact = (
        db.query(Artifact)
        .filter(Artifact.id == artifact_id, Artifact.session_id == session_id)
        .first()
    )
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")
    db.delete(artifact)
    db.commit()


# ── Investigation Routes ───────────────────────────────────────────

_investigation_progress: dict[int, ProgressCallback] = {}


@app.post("/api/sessions/{session_id}/investigate", status_code=202, response_model=InvestigationStartResponse)
async def start_investigation(session_id: int, db: DBSession = Depends(get_db)):
    """Start an investigation for a debug session (runs in background)."""
    session = db.query(DebugSession).filter(DebugSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.status == "investigating":
        raise HTTPException(status_code=409, detail="Investigation already in progress")

    # Create a progress callback for SSE streaming
    cb = ProgressCallback()
    _investigation_progress[session_id] = cb

    # Run investigation in background
    api_key = os.environ.get("OPENROUTER_API_KEY") or os.environ.get("ANTHROPIC_API_KEY", "")

    async def _run():
        from backend.database import SessionLocal
        db_session = SessionLocal()
        try:
            await run_investigation(
                session_id=session_id,
                db=db_session,
                progress_callback=cb,
                anthropic_api_key=api_key,
            )
        finally:
            db_session.close()
            if session_id in _investigation_progress:
                del _investigation_progress[session_id]

    asyncio.create_task(_run())

    return {"status": "started", "session_id": session_id}


@app.get("/api/sessions/{session_id}/investigation/stream")
async def stream_investigation(session_id: int):
    """SSE endpoint that streams investigation progress in real-time."""
    cb = _investigation_progress.get(session_id)
    if not cb is None:
        # Investigation already started — stream events from the callback
        async def event_generator():
            queue: asyncio.Queue[Optional[str]] = asyncio.Queue()

            def handler(event: str, data: Optional[dict] = None):
                payload = {"event": event, **({} if data is None else data)}
                queue.put_nowait(json.dumps(payload))

            cb.add_handler(handler)

            # Send initial connection event
            yield f"data: {json.dumps({'event': 'connected'})}\n\n"

            while True:
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=60)
                    if msg is None:
                        break
                    yield f"data: {msg}\n\n"
                    payload = json.loads(msg)
                    if payload.get("event") in ("done", "error"):
                        yield f"data: {json.dumps({'event': 'close'})}\n\n"
                        break
                except asyncio.TimeoutError:
                    yield f": keepalive\n\n"

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    # No investigation in progress — check DB for existing steps
    db = next(get_db())
    try:
        session = db.query(DebugSession).filter(DebugSession.id == session_id).first()
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")

        steps = (
            db.query(InvestigationStep)
            .filter(InvestigationStep.session_id == session_id)
            .order_by(InvestigationStep.step_number)
            .all()
        )

        async def existing_steps_generator():
            yield f"data: {json.dumps({'event': 'connected'})}\n\n"
            for step in steps:
                content = _safe_json(step.content)
                payload = {
                    "event": "step",
                    "step_type": step.step_type,
                    "step_number": step.step_number,
                    "content": content,
                }
                yield f"data: {json.dumps(payload)}\n\n"
            yield f"data: {json.dumps({'event': 'done', 'message': 'Investigation complete', 'step_count': len(steps)})}\n\n"
            yield f"data: {json.dumps({'event': 'close'})}\n\n"

        return StreamingResponse(
            existing_steps_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )
    finally:
        db.close()


# ── Finding / Report Routes ────────────────────────────────────────

@app.get("/api/sessions/{session_id}/investigation/steps")
def get_investigation_steps(session_id: int, db: DBSession = Depends(get_db)):
    """Get all investigation steps for a session."""
    session = db.query(DebugSession).filter(DebugSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    steps = (
        db.query(InvestigationStep)
        .filter(InvestigationStep.session_id == session_id)
        .order_by(InvestigationStep.step_number)
        .all()
    )
    return [
        InvestigationStepResponse(
            id=s.id,
            session_id=s.session_id,
            step_type=s.step_type,
            content=_safe_json(s.content),
            step_number=s.step_number,
            created_at=s.created_at,
        )
        for s in steps
    ]


@app.get("/api/sessions/{session_id}/findings")
def get_findings(session_id: int, db: DBSession = Depends(get_db)):
    """Get all findings (root cause, dismissed hypotheses, remediation) for a session."""
    session = db.query(DebugSession).filter(DebugSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    findings = (
        db.query(Finding)
        .filter(Finding.session_id == session_id)
        .order_by(Finding.confidence_score.desc())
        .all()
    )
    return [
        FindingResponse(
            id=f.id,
            session_id=f.session_id,
            finding_type=f.finding_type,
            title=f.title,
            content=_safe_json(f.content),
            confidence_score=f.confidence_score,
            created_at=f.created_at,
        )
        for f in findings
    ]


@app.get("/api/sessions/{session_id}/report")
def get_report(session_id: int, db: DBSession = Depends(get_db)):
    """Generate a structured Markdown report for a session."""
    session = db.query(DebugSession).filter(DebugSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    if session.status != "complete":
        raise HTTPException(status_code=400, detail="Investigation not yet complete")

    steps = (
        db.query(InvestigationStep)
        .filter(InvestigationStep.session_id == session_id)
        .order_by(InvestigationStep.step_number)
        .all()
    )

    findings = (
        db.query(Finding)
        .filter(Finding.session_id == session_id)
        .order_by(Finding.confidence_score.desc())
        .all()
    )

    report_lines = [
        f"# Pipeline Debug Report: {session.name}",
        "",
        f"**Pipeline Type**: {session.pipeline_type}",
        f"**Status**: {session.status}",
        f"**Description**: {session.description}",
        "",
        "---",
        "## Investigation Steps",
        "",
    ]

    for step in steps:
        step_type_label = step.step_type.replace("_", " ").title()
        report_lines.append(f"### Step {step.step_number}: {step_type_label}")
        content = _safe_json(step.content)
        text = content.get("text", str(content)) if isinstance(content, dict) else str(content)
        report_lines.append(text)
        report_lines.append("")

    report_lines.append("---")
    report_lines.append("## Findings Summary")
    report_lines.append("")

    for f in findings:
        confidence_str = f" (Confidence: {f.confidence_score:.0f}%)" if f.confidence_score is not None else ""
        report_lines.append(f"### {f.finding_type.replace('_', ' ').title()}{confidence_str}")
        report_lines.append(f"**{f.title}**")
        content = _safe_json(f.content)
        text = content.get("text", str(content)) if isinstance(content, dict) else str(content)
        report_lines.append(text)
        report_lines.append("")

    report_md = "\n".join(report_lines)

    return ReportResponse(
        session_id=session.id,
        session_name=session.name,
        pipeline_type=session.pipeline_type,
        report_markdown=report_md,
    )


# ── Health ──────────────────────────────────────────────────────────

@app.get("/api/health")
def health():
    return {"status": "ok"}


# ── Helpers ─────────────────────────────────────────────────────────

def _session_to_response(session: DebugSession) -> SessionResponse:
    return SessionResponse(
        id=session.id,
        name=session.name,
        pipeline_type=session.pipeline_type,
        description=session.description or "",
        status=session.status or "idle",
        created_at=session.created_at,
        updated_at=session.updated_at or session.created_at,
        artifact_count=len(session.artifacts) if session.artifacts else 0,
        finding_count=len(session.findings) if session.findings else 0,
    )