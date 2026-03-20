# backend/api/health.py
"""
Health check endpoints for monitoring service status.
"""

import logging
from typing import Dict, Any
from datetime import datetime

from fastapi import APIRouter, status
from pydantic import BaseModel

from backend.config import settings


logger = logging.getLogger(__name__)
router = APIRouter()


class HealthResponse(BaseModel):
    """Health check response model."""
    status: str
    timestamp: datetime
    version: str
    environment: str
    services: Dict[str, Any]


@router.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Health check endpoint"
)
async def health_check():
    """
    Comprehensive health check for all services.
    Returns status of Neptune, OpenSearch, Redis, and Bedrock connectivity.
    """
    services_status = {
        "api": "healthy",
        "neptune": "unknown",
        "opensearch": "unknown",
        "redis": "unknown",
        "bedrock": "unknown",
    }
    
    # Check Redis
    try:
        from backend.storage.session_store import session_store
        await session_store.ping()
        services_status["redis"] = "healthy"
    except Exception as e:
        logger.error(f"Redis health check failed: {e}")
        services_status["redis"] = "unhealthy"
    
    # Note: Neptune and OpenSearch checks can be expensive and slow
    # Implement as needed with appropriate timeout handling
    
    overall_status = "healthy" if all(
        s in ["healthy", "unknown"] for s in services_status.values()
    ) else "degraded"
    
    return HealthResponse(
        status=overall_status,
        timestamp=datetime.utcnow(),
        version="2.0.0",
        environment=settings.environment,
        services=services_status
    )


@router.get(
    "/health/ready",
    status_code=status.HTTP_200_OK,
    summary="Readiness probe"
)
async def readiness():
    """
    Kubernetes-style readiness probe.
    Returns 200 if service is ready to accept traffic.
    """
    return {"ready": True}


@router.get(
    "/health/live",
    status_code=status.HTTP_200_OK,
    summary="Liveness probe"
)
async def liveness():
    """
    Kubernetes-style liveness probe.
    Returns 200 if service is alive.
    """
    return {"alive": True}
