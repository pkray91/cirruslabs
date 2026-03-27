# backend/main.py
"""
FastAPI application entry point for Neptune GraphRAG Chat Agent.
Exposes REST endpoints for document ingestion and chat with SSE streaming.
"""

import logging
import os
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.config import settings, setup_logging
from backend.api import health, documents, chat, diagnostics, compliance, dashboard, employees


# Setup logging
logger = setup_logging()

# Runtime embedding model configuration logging at process startup
logger.warning("[STARTUP] ENV BEDROCK_EMBEDDING_MODEL_ID=%s", os.getenv("BEDROCK_EMBEDDING_MODEL_ID"))


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    """
    Lifecycle manager for FastAPI application.
    Handles startup and shutdown events.
    """
    # Startup
    logger.info(
        "Starting GuardAI v2 - Neptune GraphRAG Chat Agent",
        extra={
            "environment": settings.environment,
            "api_version": settings.api_version,
            "neptune_graph_id": settings.neptune_graph_id,
            "backend_port": settings.backend_port,
        }
    )
    
    # Validate critical configuration
    try:
        # Check Neptune connectivity (optional - can be expensive)
        # await validate_neptune_connection()
        
        # Check Redis connectivity (optional for development)
        try:
            from backend.storage.session_store import session_store
            await session_store.ping()
            logger.info("Redis connection validated")
        except Exception as redis_error:
            logger.warning(f"Redis not available: {redis_error}. Sessions will not be persisted.")
        
    except Exception as e:
        logger.error(f"Startup validation failed: {e}", exc_info=True)
        # Continue startup but log warning
        logger.warning("Application starting with validation warnings")
    
    yield
    
    # Shutdown
    logger.info("Shutting down GuardAI v2 backend")
    
    # Close Redis connections
    try:
        from backend.storage.session_store import session_store
        await session_store.close()
        logger.info("Redis connections closed")
    except Exception as e:
        logger.error(f"Error during shutdown: {e}", exc_info=True)


# Create FastAPI application
app = FastAPI(
    title="GuardAI v2 - Neptune GraphRAG Chat Agent",
    description=(
        "Full-stack document Q&A chat application with hybrid RAG using "
        "AWS Neptune Analytics, OpenSearch Serverless, and Amazon Bedrock"
    ),
    version="2.0.0",
    lifespan=lifespan,
    root_path="/api",
    docs_url=f"{settings.api_prefix}/docs",
    redoc_url=f"{settings.api_prefix}/redoc",
    openapi_url=f"{settings.api_prefix}/openapi.json",
)


# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    """Handle uncaught exceptions."""
    logger.error(
        f"Unhandled exception: {exc}",
        exc_info=True,
        extra={"path": request.url.path, "method": request.method}
    )
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "message": str(exc) if settings.debug else "An unexpected error occurred",
        }
    )


# Include routers
app.include_router(
    health.router,
    prefix=settings.api_prefix,
    tags=["Health"]
)

app.include_router(
    documents.router,
    prefix=f"{settings.api_prefix}/documents",
    tags=["Documents"]
)

app.include_router(
    chat.router,
    prefix=f"{settings.api_prefix}/chat",
    tags=["Chat"]
)

app.include_router(
    diagnostics.router,
    prefix=f"{settings.api_prefix}/diagnostics",
    tags=["Diagnostics"]
)

app.include_router(
    compliance.router,
    prefix=f"{settings.api_prefix}/compliance",
    tags=["Compliance"]
)

app.include_router(
    dashboard.router,
    prefix=f"{settings.api_prefix}/dashboard",
    tags=["Dashboard"]
)

app.include_router(
    employees.router,
    prefix=f"{settings.api_prefix}/employees",
    tags=["Employees"]
)


# Root endpoint
@app.get("/")
async def root():
    """Root endpoint with API information."""
    return {
        "name": "GuardAI v2 - Neptune GraphRAG Chat Agent",
        "version": "2.0.0",
        "api_version": settings.api_version,
        "docs": f"{settings.api_prefix}/docs",
        "status": "running"
    }


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "backend.main:app",
        host=settings.backend_host,
        port=settings.backend_port,
        reload=settings.debug,
        log_level=settings.log_level.lower(),
    )
