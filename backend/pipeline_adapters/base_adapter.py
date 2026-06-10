"""Abstract base class for pipeline adapters."""

from abc import ABC, abstractmethod
from typing import Dict, List, Any


class BasePipelineAdapter(ABC):
    """Base adapter that every pipeline-specific adapter must implement."""

    @abstractmethod
    def get_investigation_prompt_context(self, artifacts: List[Dict[str, Any]]) -> str:
        """Return a structured prompt context block based on the uploaded artifacts."""
        ...

    @abstractmethod
    def suggest_diagnostic_commands(self) -> List[Dict[str, str]]:
        """Return a list of diagnostic commands relevant to this pipeline type.
        Each entry: {"command": "...", "description": "..."}
        """
        ...

    @abstractmethod
    def parse_pipeline_logs(self, content: str) -> Dict[str, Any]:
        """Parse pipeline-specific log format and return structured data."""
        ...

    def get_adapter_name(self) -> str:
        """Return the human-readable name of this adapter."""
        return self.__class__.__name__.replace("Adapter", "").lower()