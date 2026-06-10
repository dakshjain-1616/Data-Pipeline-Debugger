"""Airflow pipeline adapter."""

from typing import Dict, List, Any
from backend.pipeline_adapters.base_adapter import BasePipelineAdapter
from backend.services.artifact_parser import parse_log


class AirflowAdapter(BasePipelineAdapter):

    def get_investigation_prompt_context(self, artifacts: List[Dict[str, Any]]) -> str:
        lines = [
            "<pipeline_type>Apache Airflow</pipeline_type>",
            "<artifacts>",
        ]
        for art in artifacts:
            lines.append(f"  <artifact name=\"{art['name']}\" type=\"{art['file_type']}\">")
            truncated = art["content"][:2000]
            lines.append(f"    <![CDATA[{truncated}]]>")
            lines.append("  </artifact>")
        lines.append("</artifacts>")
        lines.append(
            "<investigation_context>"
            "This is an Airflow DAG execution debug session. "
            "Look for DAG scheduling issues, task dependency failures, "
            "resource exhaustion, connection errors, and operator-specific problems. "
            "Consider checking: DAG parse timing, task instance dependencies, "
            "pool/slot contention, executor backpressure, and metadata DB health."
            "</investigation_context>"
        )
        return "\n".join(lines)

    def suggest_diagnostic_commands(self) -> List[Dict[str, str]]:
        return [
            {"command": "airflow dags list", "description": "List all DAGs"},
            {"command": "airflow dags report", "description": "Show DAG parsing and scheduling health report"},
            {"command": "airflow tasks test <dag_id> <task_id> <execution_date>",
             "description": "Test a single task instance"},
            {"command": "airflow dags list-runs -d <dag_id>",
             "description": "List DAG runs with states"},
            {"command": "airflow db check", "description": "Check metadata database connectivity"},
            {"command": "airflow pools list", "description": "List resource pools and slot usage"},
        ]

    def parse_pipeline_logs(self, content: str) -> Dict[str, Any]:
        return parse_log(content, file_type=None)