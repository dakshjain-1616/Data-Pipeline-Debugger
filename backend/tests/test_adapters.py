"""Tests for pipeline adapters — verifies prompt context, commands, and log parsing."""

import json
import pytest
from backend.pipeline_adapters.airflow_adapter import AirflowAdapter
from backend.pipeline_adapters.dbt_adapter import DbtAdapter
from backend.pipeline_adapters.spark_adapter import SparkAdapter


class TestAirflowAdapter:
    def setup_method(self):
        self.adapter = AirflowAdapter()

    def test_adapter_name(self):
        assert self.adapter.get_adapter_name() == "airflow"

    def test_suggest_diagnostic_commands(self):
        cmds = self.adapter.suggest_diagnostic_commands()
        assert len(cmds) > 0
        assert all("command" in c and "description" in c for c in cmds)
        assert any("airflow dags list" in c["command"] for c in cmds)
        assert any("airflow tasks test" in c["command"] for c in cmds)

    def test_get_investigation_prompt_context(self):
        artifacts = [
            {"name": "dag_log.txt", "file_type": "log", "content": "ERROR: Task failed"},
            {"name": "schema.json", "file_type": "schema", "content": '{"table": "orders"}'},
        ]
        context = self.adapter.get_investigation_prompt_context(artifacts)
        assert "Apache Airflow" in context
        assert "dag_log.txt" in context
        assert "schema.json" in context
        assert "<pipeline_type>" in context
        assert "<artifacts>" in context

    def test_get_investigation_prompt_context_empty(self):
        context = self.adapter.get_investigation_prompt_context([])
        assert "Apache Airflow" in context
        assert "<artifacts>" in context
        assert "</artifacts>" in context

    def test_parse_pipeline_logs(self):
        log_content = """[2025-06-10 14:30:00,001] {taskinstance.py:1000} ERROR - Task failed with exception
[2025-06-10 14:30:01,002] {dag.py:500} WARNING - DAG my_dag has 3 retries remaining
"""
        result = self.adapter.parse_pipeline_logs(log_content)
        assert result["format"] == "airflow"
        assert result["error_count"] >= 1
        assert result["warning_count"] >= 1
        assert "my_dag" in " ".join(result.get("dag_ids", []))


class TestDbtAdapter:
    def setup_method(self):
        self.adapter = DbtAdapter()

    def test_adapter_name(self):
        assert self.adapter.get_adapter_name() == "dbt"

    def test_suggest_diagnostic_commands(self):
        cmds = self.adapter.suggest_diagnostic_commands()
        assert len(cmds) > 0
        cmd_texts = [c["command"] for c in cmds]
        assert any("dbt debug" in c for c in cmd_texts)
        assert any("dbt test" in c for c in cmd_texts)
        assert any("dbt compile" in c for c in cmd_texts)

    def test_get_investigation_prompt_context(self):
        artifacts = [
            {"name": "dbt_run.log", "file_type": "log", "content": "FAIL: model.my_project.my_model"},
        ]
        context = self.adapter.get_investigation_prompt_context(artifacts)
        assert "dbt" in context.lower()
        assert "dbt_run.log" in context
        assert "model.my_project.my_model" in context


class TestSparkAdapter:
    def setup_method(self):
        self.adapter = SparkAdapter()

    def test_adapter_name(self):
        assert self.adapter.get_adapter_name() == "spark"

    def test_suggest_diagnostic_commands(self):
        cmds = self.adapter.suggest_diagnostic_commands()
        assert len(cmds) > 0
        cmd_texts = [c["command"] for c in cmds]
        assert any("Spark UI" in c for c in cmd_texts)
        assert any("spark-submit" in c for c in cmd_texts)

    def test_get_investigation_prompt_context(self):
        artifacts = [
            {"name": "spark_job.log", "file_type": "log", "content": "ERROR: Executor OOM"},
        ]
        context = self.adapter.get_investigation_prompt_context(artifacts)
        assert "Apache Spark" in context
        assert "spark_job.log" in context
        assert "executor OOM" in context.lower() or "OOM" in context