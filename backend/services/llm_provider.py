"""
Abstract LLM provider interface for compliance analysis.
Allows swapping between different LLM providers (Gemini, Bedrock, etc.).
"""

from abc import ABC, abstractmethod
from typing import Optional


class LLMProvider(ABC):
    """Abstract base class for LLM providers."""
    
    @abstractmethod
    async def generate_completion(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.1,
        max_tokens: int = 4096
    ) -> str:
        """
        Generate a completion from the LLM.
        
        Args:
            prompt: User prompt/question
            system_prompt: Optional system prompt for context
            temperature: Sampling temperature (0.0-2.0)
            max_tokens: Maximum tokens in response
        
        Returns:
            Generated text response
        
        Raises:
            Exception: If LLM call fails
        """
        ...
    
    @abstractmethod
    def get_provider_name(self) -> str:
        """
        Get the name of this provider.
        
        Returns:
            Provider name (e.g., "Gemini", "Bedrock")
        """
        ...
