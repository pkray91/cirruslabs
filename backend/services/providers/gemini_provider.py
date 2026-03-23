"""
Google Gemini LLM provider implementation.
"""

import logging
from typing import Optional
import asyncio

import google.generativeai as genai

from backend.services.llm_provider import LLMProvider
from backend.config import settings


logger = logging.getLogger(__name__)


class GeminiProvider(LLMProvider):
    """Google Gemini provider for ISO compliance analysis."""
    
    def __init__(self):
        """Initialize Gemini provider with API key from settings."""
        if not settings.gemini_api_key:
            raise ValueError(
                "GEMINI_API_KEY not configured. "
                "Set the GEMINI_API_KEY environment variable."
            )
        
        genai.configure(api_key=settings.gemini_api_key)
        self.model_id = settings.gemini_model_id
        
        logger.info(f"Initialized Gemini provider with model: {self.model_id}")
    
    async def generate_completion(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.1,
        max_tokens: int = 4096,
        response_format: Optional[str] = None
    ) -> str:
        """
        Generate completion using Gemini API.
        
        Args:
            prompt: User prompt
            system_prompt: Optional system instruction
            temperature: Sampling temperature
            max_tokens: Maximum output tokens
            response_format: Optional response format ("json" to force JSON output)
        
        Returns:
            Generated text response
        """
        try:
            # Create generation config
            generation_config_params = {
                "temperature": temperature,
                "max_output_tokens": max_tokens,
                "top_p": 0.95,
                "top_k": 40,
            }
            
            # Force JSON output if requested (Gemini 1.5+ feature)
            if response_format == "json":
                generation_config_params["response_mime_type"] = "application/json"
            
            generation_config = genai.GenerationConfig(**generation_config_params)
            
            model = genai.GenerativeModel(
                model_name=self.model_id,
                generation_config=generation_config,
                system_instruction=system_prompt if system_prompt else None
            )
            
            # Generate content asynchronously
            # Note: genai library doesn't have native async, so we use run_in_executor
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: model.generate_content(prompt)
            )
            
            # Check for prompt feedback (safety blocks)
            if hasattr(response, 'prompt_feedback'):
                if response.prompt_feedback.block_reason:
                    logger.error(
                        f"Gemini blocked prompt",
                        extra={
                            "block_reason": str(response.prompt_feedback.block_reason),
                            "safety_ratings": str(response.prompt_feedback.safety_ratings) if hasattr(response.prompt_feedback, 'safety_ratings') else None
                        }
                    )
                    raise ValueError(f"Gemini blocked request: {response.prompt_feedback.block_reason}")
            
            # Check candidates and finish reasons
            if hasattr(response, 'candidates') and response.candidates:
                candidate = response.candidates[0]
                finish_reason = candidate.finish_reason if hasattr(candidate, 'finish_reason') else None
                
                # Log finish reason for debugging
                if finish_reason:
                    logger.info(f"Response finish reason: {finish_reason}")
                
                # Check for MAX_TOKENS (finish_reason=2)
                if finish_reason and str(finish_reason) == '2':
                    logger.error(
                        f"Gemini response truncated due to max_tokens limit",
                        extra={
                            "max_tokens": max_tokens,
                            "response_length": len(response.text) if response.text else 0
                        }
                    )
                    raise ValueError(
                        f"Response truncated: hit max_tokens limit of {max_tokens}. "
                        "Try increasing max_tokens or reducing prompt size."
                    )
                
                # Check for other problematic finish reasons
                if finish_reason and str(finish_reason) not in ['STOP', '1', 'FinishReason.STOP']:
                    logger.warning(
                        f"Unexpected finish reason: {finish_reason}",
                        extra={
                            "finish_reason": str(finish_reason),
                            "safety_ratings": str(candidate.safety_ratings) if hasattr(candidate, 'safety_ratings') else None
                        }
                    )
            
            # Extract text from response
            if not response or not response.text:
                logger.error("Gemini returned empty response")
                raise ValueError("Gemini API returned empty response")
            
            result = response.text.strip()
            
            logger.info(
                "Gemini completion generated",
                extra={
                    "model": self.model_id,
                    "prompt_length": len(prompt),
                    "response_length": len(result),
                    "response_format": response_format
                }
            )
            
            return result
        
        except Exception as e:
            logger.error(
                f"Gemini API error: {e}",
                exc_info=True,
                extra={"model": self.model_id}
            )
            raise
    
    def get_provider_name(self) -> str:
        """Get provider name."""
        return "Gemini"
