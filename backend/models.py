"""SQLAlchemy ORM models for the debugger platform."""

import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from backend.database import Base


class DebugSession(Base):
    __tablename__ = "debug_sessions"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    pipeline_type = Column(String(50), nullable=False)  # airflow, dbt, spark, kafka, flink, dagster, custom_etl
    description = Column(Text, default="")
    status = Column(String(20), default="idle")  # idle, investigating, complete, failed
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    artifacts = relationship("Artifact", back_populates="session", cascade="all, delete-orphan")
    investigation_steps = relationship("InvestigationStep", back_populates="session", cascade="all, delete-orphan")
    findings = relationship("Finding", back_populates="session", cascade="all, delete-orphan")


class Artifact(Base):
    __tablename__ = "artifacts"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("debug_sessions.id"), nullable=False)
    name = Column(String(255), nullable=False)
    file_type = Column(String(20), nullable=False)  # log, schema, trace, dataset
    content = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    session = relationship("DebugSession", back_populates="artifacts")


class InvestigationStep(Base):
    __tablename__ = "investigation_steps"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("debug_sessions.id"), nullable=False)
    step_type = Column(String(30), nullable=False)  # hypothesis, evidence, validation, root_cause, remediation
    content = Column(Text, default="{}")  # JSON string
    step_number = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    session = relationship("DebugSession", back_populates="investigation_steps")


class Finding(Base):
    __tablename__ = "findings"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("debug_sessions.id"), nullable=False)
    finding_type = Column(String(30), nullable=False)  # root_cause, dismissed_hypothesis, remediation
    title = Column(String(255), default="")
    content = Column(Text, default="{}")  # JSON string
    confidence_score = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    session = relationship("DebugSession", back_populates="findings")