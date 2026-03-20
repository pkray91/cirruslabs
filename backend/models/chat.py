# backend/models/chat.py
"""
Pydantic models for chat API requests and responses.
"""

from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field
from enum import Enum


class MessageRole(str, Enum):
    """Chat message roles."""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class ChatMessage(BaseModel):
    """A single chat message."""
    role: MessageRole
    content: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    metadata: Optional[Dict[str, Any]] = None


class SourceReference(BaseModel):
    """
    Structured source reference with verbatim clause citation.
    This is the sacred contract - every answer MUST include these.
    """
    document_name: str = Field(..., description="Source document filename")
    section_heading: str = Field(..., description="Section or clause heading")
    page_number: Optional[int] = Field(None, description="Page number in source document")
    verbatim_clause: str = Field(..., description="Exact verbatim text from source")
    relevance_score: float = Field(..., ge=0.0, le=1.0, description="Relevance score 0-1")
    chunk_id: Optional[str] = Field(None, description="Internal chunk identifier")


class ChatRequest(BaseModel):
    """Request to send a chat message."""
    message: str = Field(..., min_length=1, max_length=4000)
    session_id: Optional[str] = Field(None, description="Session ID for conversation continuity")
    include_sources: bool = Field(default=True, description="Include source references in response")
    max_sources: int = Field(default=5, ge=1, le=20, description="Maximum source references to return")
    stream: bool = Field(default=False, description="Stream response via SSE")


class ChatResponse(BaseModel):
    """Response from chat endpoint."""
    session_id: str = Field(..., description="Session ID for this conversation")
    message: str = Field(..., description="Assistant's response message")
    sources: List[SourceReference] = Field(default=[], description="Source references")
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = Field(
        default={},
        description="Additional metadata (tokens used, execution time, etc.)"
    )


class SessionInfo(BaseModel):
    """Information about a chat session."""
    session_id: str
    created_at: datetime
    last_active: datetime
    message_count: int
    total_tokens: int


class SessionHistoryResponse(BaseModel):
    """Response containing session history."""
    session_id: str
    messages: List[ChatMessage]
    info: SessionInfo
