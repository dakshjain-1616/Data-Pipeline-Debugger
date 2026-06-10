"""Apache Spark pipeline adapter."""

from typing import Dict, List, Any
from backend.pipeline_adapters.base_adapter import BasePipelineAdapter
from backend.services.artifact_parser import parse_log


class SparkAdapter(BasePipelineAdapter):

    def get_investigation_prompt_context(self, artifacts: List[Dict[str, Any]]) -> str:
        lines = [
            "<pipeline_type>Apache Spark</pipeline_type>",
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
            "This is an Apache Spark job debug session. "
            "Look for executor OOM, shuffle failures, data skew, "
            "broadcast timeout, serialization errors, "
            "stage retries, and resource allocation issues. "
            "Consider checking: Spark UI stage details, executor logs, "
            "shuffle spill metrics, partition sizing, and configuration tuning."
            "</investigation_context>"
        )
        return "\n".join(lines)

    def suggest_diagnostic_commands(self) -> List[Dict[str, str]]:
        return [
            {"command": "Check Spark UI → Stages tab for failed/slow stages",
             "description": "Identify failed stages and task retries"},
            {"command": "Check Spark UI → Executors tab",
             "description": "Check executor memory, GC time, and shuffle I/O"},
            {"command": "spark-submit --conf spark.sql.adaptive.enabled=true ...",
             "description": "Enable adaptive query execution"},
            {"command": "spark-submit --conf spark.sql.adaptive.coalescePartitions.enabled=true ...",
             "description": "Enable dynamic partition coalescing"},
            {"command": "Check spark.eventLog.dir for event logs",
             "description": "Analyze historical event logs via Spark History Server"},
        ]

    def parse_pipeline_logs(self, content: str) -> Dict[str, Any]:
        return parse_log(content, file_type=None)