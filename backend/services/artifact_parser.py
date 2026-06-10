"""Artifact parsing service — parses logs, schemas, traces, and datasets."""

import csv
import io
import json
import re
from typing import Dict, List, Any, Optional
from datetime import datetime


# ── Log Parsing ─────────────────────────────────────────────────────

def _parse_airflow_log(content: str) -> Dict[str, Any]:
    """Parse Airflow-style log lines."""
    lines = content.splitlines()
    errors = []
    warnings = []
    task_ids = set()
    dag_ids = set()
    timestamps = []

    for line in lines:
        ts_match = re.search(r"\[(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}[,\.]\d{3})\]", line)
        if ts_match:
            timestamps.append(ts_match.group(1))

        if re.search(r"ERROR|CRITICAL", line, re.IGNORECASE):
            errors.append(line.strip())
        elif re.search(r"WARNING|WARN", line, re.IGNORECASE):
            warnings.append(line.strip())

        dag_match = re.search(r"(?:DAG|dag)\s*[:\]]\s*(\S+)", line, re.IGNORECASE)
        if dag_match:
            dag_ids.add(dag_match.group(1))
        # Also match "DAG my_dag" (space-separated)
        dag_match2 = re.search(r"(?:DAG|dag)\s+(\S+)", line, re.IGNORECASE)
        if dag_match2:
            dag_ids.add(dag_match2.group(1))

        task_match = re.search(r"(?:task|Task)\s*[:\]]\s*(\S+)", line)
        if task_match:
            task_ids.add(task_match.group(1))

    return {
        "format": "airflow",
        "line_count": len(lines),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors[:20],
        "warnings": warnings[:20],
        "dag_ids": list(dag_ids),
        "task_ids": list(task_ids),
        "timestamps": timestamps[:10],
        "summary": f"Airflow log: {len(errors)} errors, {len(warnings)} warnings, "
                   f"{len(dag_ids)} DAG(s), {len(task_ids)} task(s)",
    }


def _parse_dbt_log(content: str) -> Dict[str, Any]:
    """Parse dbt-run-style log output."""
    lines = content.splitlines()
    errors = []
    warnings = []
    model_names = set()
    test_names = set()
    timestamps = []

    for line in lines:
        ts_match = re.search(r"\d{2}:\d{2}:\d{2}", line)
        if ts_match:
            timestamps.append(ts_match.group())

        if re.search(r"ERROR|Failure|fail|✗", line):
            errors.append(line.strip())
        elif re.search(r"WARN|warn", line):
            warnings.append(line.strip())

        model_match = re.search(r"(?:model|ref)\.([\w_.]+)", line)
        if model_match:
            # Take the last component (e.g., "my_project.orders" -> "orders")
            parts = model_match.group(1).split(".")
            model_names.add(parts[-1] if len(parts) > 1 else parts[0])

        test_match = re.search(r"(?:test|singular|generic)\.([\w_]+)", line, re.IGNORECASE)
        if test_match:
            test_names.add(test_match.group(1))

    return {
        "format": "dbt",
        "line_count": len(lines),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors[:20],
        "warnings": warnings[:20],
        "model_names": list(model_names),
        "test_names": list(test_names),
        "timestamps": timestamps[:10],
        "summary": f"dbt log: {len(errors)} errors, {len(warnings)} warnings, "
                   f"{len(model_names)} model(s), {len(test_names)} test(s)",
    }


def _parse_spark_log(content: str) -> Dict[str, Any]:
    """Parse Spark-style log lines."""
    lines = content.splitlines()
    errors = []
    warnings = []
    stages = set()
    jobs = set()
    timestamps = []

    for line in lines:
        ts_match = re.search(r"\d{2}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2}", line)
        if ts_match:
            timestamps.append(ts_match.group())

        if re.search(r"ERROR|Exception|Failed|Traceback", line):
            errors.append(line.strip())
        elif re.search(r"WARN|warn", line):
            warnings.append(line.strip())

        stage_match = re.search(r"Stage\s*(\d+)", line, re.IGNORECASE)
        if stage_match:
            stages.add(stage_match.group(1))

        job_match = re.search(r"Job\s*(\d+)", line, re.IGNORECASE)
        if job_match:
            jobs.add(job_match.group(1))

    return {
        "format": "spark",
        "line_count": len(lines),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors[:20],
        "warnings": warnings[:20],
        "stages": sorted(stages, key=int),
        "jobs": sorted(jobs, key=int),
        "timestamps": timestamps[:10],
        "summary": f"Spark log: {len(errors)} errors, {len(warnings)} warnings, "
                   f"{len(stages)} stage(s), {len(jobs)} job(s)",
    }


LOG_PARSERS = {
    "airflow": _parse_airflow_log,
    "dbt": _parse_dbt_log,
    "spark": _parse_spark_log,
}


def detect_log_format(content: str) -> str:
    """Detect which pipeline tool produced the log."""
    # Airflow indicators
    if re.search(r"\[.*\]\s*\{.*\}\s+.*(?:INFO|ERROR|WARNING)", content):
        if re.search(r"(?:DAG|dag_id|task_id|airflow)", content, re.IGNORECASE):
            return "airflow"

    # dbt indicators
    if re.search(r"\d{2}:\d{2}:\d{2}\s+(?:Running|Completed|FAIL|PASS)", content) or \
       re.search(r"(?:dbt\s+(?:run|test|debug)|model\.|ref\.|source\.)", content):
        return "dbt"

    # Spark indicators
    if re.search(r"(?:SparkContext|SparkSession|Stage\s+\d+|Job\s+\d+|sc\.|spark\.)", content):
        return "spark"

    return "unknown"


def parse_log(content: str, file_type: Optional[str] = None) -> Dict[str, Any]:
    """
    Parse log file content.  If *file_type* is ``None``, auto-detect the format.
    """
    fmt = file_type if file_type and file_type in LOG_PARSERS else detect_log_format(content)
    parser = LOG_PARSERS.get(fmt)
    if parser:
        return parser(content)
    return {
        "format": "unknown",
        "line_count": len(content.splitlines()),
        "summary": "Unknown log format",
    }


# ── Schema Parsing ──────────────────────────────────────────────────

def parse_schema(content: str) -> Dict[str, Any]:
    """Parse a JSON or YAML schema definition."""
    data = {}
    errors = []
    tables = []

    # Try JSON first
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        # Try basic YAML-like (indented key-value pairs)
        lines = content.splitlines()
        for line in lines:
            if ":" in line and not line.strip().startswith("#"):
                parts = line.split(":", 1)
                key = parts[0].strip()
                val = parts[1].strip().strip('"').strip("'") if len(parts) > 1 else ""
                data[key] = val

    if isinstance(data, dict):
        for key, val in data.items():
            if isinstance(val, dict):
                tables.append({
                    "name": key,
                    "columns": [
                        {"name": ck, "type": str(cv)[:50]}
                        for ck, cv in val.items()
                    ],
                })

    return {
        "type": "schema",
        "table_count": len(tables),
        "tables": tables,
        "raw_fields": list(data.keys()),
        "error_count": len(errors),
        "errors": errors,
    }


# ── Trace Parsing ───────────────────────────────────────────────────

def parse_trace(content: str) -> Dict[str, Any]:
    """Parse execution trace data (JSON lines or structured text)."""
    steps = []
    errors = []

    for line in content.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            steps.append(obj)
        except json.JSONDecodeError:
            # text-based trace line
            if ":" in line:
                parts = line.split(":", 1)
                steps.append({"step": parts[0].strip(), "detail": parts[1].strip()})
            else:
                steps.append({"detail": line})

    return {
        "type": "trace",
        "step_count": len(steps),
        "steps": steps[:50],
        "error_count": len(errors),
        "errors": errors,
    }


# ── Dataset Parsing ────────────────────────────────────────────────

def parse_dataset(content: str) -> Dict[str, Any]:
    """Parse a CSV or JSON dataset.  Return column info, row count, and anomalies."""
    content = content.strip()

    # Try JSON array
    if content.startswith("[") or content.startswith("{"):
        try:
            records = json.loads(content)
            if isinstance(records, dict):
                records = [records]
            if isinstance(records, list) and records:
                columns = list(records[0].keys())
                return {
                    "type": "dataset",
                    "format": "json",
                    "row_count": len(records),
                    "columns": columns,
                    "sample": records[:5],
                }
        except json.JSONDecodeError:
            pass

    # Try CSV
    try:
        reader = csv.DictReader(io.StringIO(content))
        rows = list(reader)
        columns = reader.fieldnames if reader.fieldnames else []
        anomalies = []
        for i, row in enumerate(rows):
            for col, val in row.items():
                if val is None or val.strip() == "":
                    anomalies.append({"row": i, "column": col, "issue": "empty"})
        return {
            "type": "dataset",
            "format": "csv",
            "row_count": len(rows),
            "columns": columns,
            "sample": rows[:5],
            "anomalies": anomalies[:20],
        }
    except Exception:
        pass

    return {
        "type": "dataset",
        "format": "unknown",
        "row_count": len(content.splitlines()),
        "columns": [],
        "sample": [],
    }