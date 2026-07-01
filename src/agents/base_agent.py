from abc import ABC, abstractmethod
from typing import Any


class BaseAgent(ABC):
    """Common interface for all agents."""

    @property
    @abstractmethod
    def name(self) -> str:
        pass

    @abstractmethod
    def run(self, payload: Any) -> Any:
        pass
