from abc import ABC, abstractmethod
from typing import TypeVar

from pydantic import BaseModel


T = TypeVar("T", bound=BaseModel)


class LLMProvider(ABC):
    """
    Abstract interface for LLM providers.

    The application depends on this interface rather than
    a specific LLM vendor such as Groq, OpenAI, or Fal.
    """

    @abstractmethod
    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
    ) -> T:
        """
        Generate a structured response validated against
        the supplied Pydantic model.
        """
        raise NotImplementedError