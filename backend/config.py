# backend/config.py
"""
Configuration management using pydantic-settings.
Loads from environment variables with .env file support.
"""

from typing import List, Optional
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
import os
from pathlib import Path


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )
    
    # AWS Configuration
    aws_access_key_id: Optional[str] = Field(None, description="AWS access key ID")
    aws_secret_access_key: Optional[str] = Field(None, description="AWS secret access key")
    aws_region: str = Field(default="us-east-1", description="AWS region")
    aws_account_id: str = Field(..., description="AWS account ID")
    
    # S3 Configuration
    s3_bucket_name: str = Field(..., description="S3 bucket for document storage")
    s3_prefix: str = Field(default="documents/", description="S3 key prefix")
    
    # Neptune Analytics Configuration
    neptune_graph_id: str = Field(..., description="Neptune Analytics graph identifier")
    neptune_graph_endpoint: str = Field(..., description="Neptune Analytics endpoint URL")
    neptune_iam_role_arn: str = Field(..., description="IAM role ARN for Neptune access")
    
    # OpenSearch Serverless Configuration (Optional - can use Neptune vector search)
    opensearch_endpoint: Optional[str] = Field(None, description="OpenSearch Serverless endpoint")
    opensearch_index_name: str = Field(
        default="guardai-vectors",
        description="OpenSearch index name"
    )
    opensearch_collection_id: Optional[str] = Field(None, description="OpenSearch collection ID")
    use_neptune_vector_search: bool = Field(
        default=True,
        description="Use Neptune Analytics vector search instead of OpenSearch"
    )
    
    # Bedrock Configuration
    bedrock_embedding_model_id: str = Field(
        default="amazon.titan-embed-text-v2:0",
        description="Bedrock embedding model ID"
    )
    bedrock_chat_model_id: str = Field(
        default="us.amazon.nova-pro-v1:0",
        description="Bedrock chat model ID for agent LLM"
    )
    bedrock_extraction_model_id: str = Field(
        default="amazon.nova-lite-v1:0",
        description="Bedrock model for entity extraction"
    )
    embedding_dimension: int = Field(
        default=1024,
        description="Embedding vector dimension"
    )
    
    # Gemini Configuration (for ISO compliance analysis)
    gemini_api_key: Optional[str] = Field(
        None,
        description="Google Gemini API key for compliance analysis"
    )
    gemini_model_id: str = Field(
        default="gemini-2.5-flash",
        description="Gemini model ID for compliance analysis"
    )
    gemini_temperature: float = Field(
        default=0.1,
        ge=0.0,
        le=2.0,
        description="Temperature for Gemini compliance analysis"
    )
    gemini_max_tokens: int = Field(
        default=16384,
        ge=1,
        description="Max output tokens for Gemini responses"
    )
    
    # MCP Server Configuration
    mcp_server_host: str = Field(default="localhost", description="MCP server host")
    mcp_server_port: int = Field(default=8001, description="MCP server port")
    
    # FastAPI Backend Configuration
    backend_host: str = Field(default="0.0.0.0", description="Backend server host")
    backend_port: int = Field(default=8000, description="Backend server port")
    api_version: str = Field(default="v1", description="API version prefix")
    log_level: str = Field(default="INFO", description="Logging level")
    
    # Redis Configuration
    redis_host: str = Field(default="localhost", description="Redis host")
    redis_port: int = Field(default=6379, description="Redis port")
    redis_db: int = Field(default=0, description="Redis database number")
    redis_password: Optional[str] = Field(default=None, description="Redis password")
    session_ttl_hours: int = Field(
        default=24,
        description="Session TTL in hours"
    )
    
    # Token Budget Configuration
    max_history_tokens: int = Field(
        default=4000,
        description="Max tokens for conversation history"
    )
    max_rag_context_tokens: int = Field(
        default=8000,
        description="Max tokens for RAG context"
    )
    system_prompt_tokens: int = Field(
        default=500,
        description="Estimated tokens for system prompt"
    )
    response_buffer_tokens: int = Field(
        default=2000,
        description="Buffer tokens for response generation"
    )
    
    # Chunking Configuration
    chunk_size: int = Field(default=512, description="Default chunk size in tokens")
    chunk_overlap: int = Field(default=128, description="Chunk overlap in tokens")
    section_chunk_size: int = Field(
        default=1024,
        description="Chunk size for section-level chunking"
    )
    
    # Cost Management
    neptune_auto_pause_enabled: bool = Field(
        default=True,
        description="Enable Neptune auto-pause"
    )
    neptune_auto_pause_minutes: int = Field(
        default=60,
        description="Minutes of inactivity before Neptune auto-pause"
    )
    aws_budget_alert_threshold: int = Field(
        default=80,
        description="Budget alert threshold in USD"
    )
    
    # CORS Configuration
    allowed_origins: List[str] = Field(
        default=["http://localhost:8501", "http://localhost:3000"],
        description="Allowed CORS origins"
    )
    
    # Environment
    environment: str = Field(default="development", description="Environment name")
    debug: bool = Field(default=False, description="Debug mode flag")
    
    @field_validator("allowed_origins", mode="before")
    @classmethod
    def parse_allowed_origins(cls, v):
        """Parse comma-separated string into list."""
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",")]
        return v
    
    @property
    def mcp_server_url(self) -> str:
        """Get full MCP server URL."""
        return f"http://{self.mcp_server_host}:{self.mcp_server_port}"
    
    @property
    def api_prefix(self) -> str:
        """Get API route prefix."""
        return f"/api/{self.api_version}"
    
    @property
    def session_ttl_seconds(self) -> int:
        """Get session TTL in seconds."""
        return self.session_ttl_hours * 3600
    
    @property
    def total_context_budget(self) -> int:
        """Calculate total context window budget."""
        return (
            self.system_prompt_tokens +
            self.max_history_tokens +
            self.max_rag_context_tokens +
            self.response_buffer_tokens
        )


# Global settings instance
settings = Settings()


def get_boto3_client(service_name: str, **kwargs):
    """
    Create a boto3 client with configured AWS credentials.
    
    Args:
        service_name: AWS service name (e.g., 's3', 'bedrock-runtime', 'neptune-graph')
        **kwargs: Additional arguments to pass to boto3.client()
    
    Returns:
        Configured boto3 client
    """
    import boto3
    from botocore.config import Config
    
    # Configure timeouts and connection pool for Bedrock to handle concurrent embedding requests
    if service_name == 'bedrock-runtime':
        botocore_config = Config(
            region_name=settings.aws_region,
            read_timeout=300,  # 5 minutes for embedding operations
            connect_timeout=30,
            max_pool_connections=50,  # Increased from default 10
            retries={
                'max_attempts': 5,
                'mode': 'standard'
            }
        )
        kwargs['config'] = botocore_config
    
    client_config = {
        'region_name': settings.aws_region,
        **kwargs
    }
    
    # Add credentials if configured (optional - falls back to default AWS credential chain)
    if settings.aws_access_key_id and settings.aws_secret_access_key:
        client_config['aws_access_key_id'] = settings.aws_access_key_id
        client_config['aws_secret_access_key'] = settings.aws_secret_access_key
    
    return boto3.client(service_name, **client_config)


# Logging configuration
def setup_logging():
    """Configure application logging."""
    import logging
    from pythonjsonlogger import jsonlogger
    
    log_level = getattr(logging, settings.log_level.upper(), logging.INFO)
    
    # Console handler with JSON formatting
    handler = logging.StreamHandler()
    formatter = jsonlogger.JsonFormatter(
        fmt="%(asctime)s %(name)s %(levelname)s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    handler.setFormatter(formatter)
    
    # Root logger configuration
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)
    root_logger.addHandler(handler)
    
    # Suppress verbose third-party loggers
    logging.getLogger("boto3").setLevel(logging.WARNING)
    logging.getLogger("botocore").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("opensearch").setLevel(logging.WARNING)
    
    return root_logger
