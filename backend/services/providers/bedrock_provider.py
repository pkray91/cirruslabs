"""
AWS Bedrock LLM provider implementation.
"""

import logging
from typing import Optional

from langchain_aws import ChatBedrockConverse

from backend.services.llm_provider import LLMProvider
from backend.config import settings, get_boto3_client


logger = logging.getLogger(__name__)


class BedrockProvider(LLMProvider):
    """AWS Bedrock provider wrapping existing LangChain integration."""
    
    def __init__(self):
        """Initialize Bedrock provider."""
        # Use properly configured boto3 client with credentials and timeouts
        bedrock_client = get_boto3_client('bedrock-runtime')
        
        self.llm = ChatBedrockConverse(
            client=bedrock_client,
            model=settings.bedrock_chat_model_id,
            region_name=settings.aws_region,
            temperature=0.1,
            max_tokens=4096,
        )
        
        logger.info(f"Initialized Bedrock provider with model: {settings.bedrock_chat_model_id}")
    
    async def generate_completion(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.1,
        max_tokens: int = 4096,
        response_format: Optional[str] = None
    ) -> str:
        """
        Generate completion using Bedrock (Claude/Nova).
        
        Args:
            prompt: User prompt
            system_prompt: Optional system prompt
            temperature: Sampling temperature
            max_tokens: Maximum output tokens
            response_format: Optional response format ("json" to force JSON output)
            
        Returns:
            Generated text response
        """
        try:
            # Update LLM config for this call
            self.llm.temperature = temperature
            self.llm.max_tokens = max_tokens
            
            # Handle JSON format
            if response_format == "json":
                if system_prompt:
                    system_prompt += "\n\nRespond with valid JSON only. Do not include any markdown formatting or code blocks."
                else:
                    system_prompt = "Respond with valid JSON only. Do not include any markdown formatting or code blocks."
            
            # Build messages
            messages = []
            if system_prompt:
                messages.append(("system", system_prompt))
            messages.append(("human", prompt))
            
            # Invoke LLM
            response = await self.llm.ainvoke(messages)
            
            result = response.content.strip()
            
            logger.info(
                "Bedrock completion generated",
                extra={
                    "model": settings.bedrock_chat_model_id,
                    "prompt_length": len(prompt),
                    "response_length": len(result),
                    "response_format": response_format
                }
            )
            
            return result
        
        except Exception as e:
            logger.error(f"Bedrock API error: {e}", exc_info=True)
            raise
    
    def get_provider_name(self) -> str:
        """Get provider name."""
        return "Bedrock"
