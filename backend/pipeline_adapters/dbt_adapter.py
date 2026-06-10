"""dbt pipeline adapter."""

from typing import Dict, List, Any
from backend.pipeline_adapters.base_adapter import BasePipelineAdapter
from backend.services.artifact_parser import parse_log


class DbtAdapter(BasePipelineAdapter):

    def get_investigation_prompt_context(self, artifacts: List[Dict[str, Any]]) -> str:
        lines = [
            "<pipeline_type>dbt (data build tool)</pipeline_type>",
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
            "This is a dbt execution debug session. "
            "Look for model compilation errors, SQL syntax issues, "
            "test failures, data quality constraint violations, "
            "source freshness errors, and Jinja/ref resolution problems. "
            "Consider checking: dbt_project.yml config, schema.yml tests, "
            "model materialization strategy, and warehouse connection."
            "</investigation_context>"
        )
        return "\n".join(lines)

    def suggest_diagnostic_commands(self) -> List[Dict[str, str]]:
        return [
            {"command": "dbt debug", "description": "Check dbt project configuration and warehouse connection"},
            {"command": "dbt test", "description": "Run all data quality tests"},
            {"command": "dbt run --full-refresh", "description": "Full refresh of all models"},
            {"command": "dbt compile", "description": "Compile models without running them"},
            {"command": "dbt list --resource-type model",
             "description": "List all models with their config"},
            {"command": "dbt docs generate", "description": "Generate project documentation"},
        ]

    def parse_pipeline_logs(self, content: str) -> Dict[str, Any]:
        return parse_log(content, file_type=None)