# backend/api/chat.py
"""
Chat API endpoints with SSE streaming support.
"""

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, status
from sse_starlette.sse import EventSourceResponse

from backend.models.chat import (
    ChatRequest,
    ChatResponse,
    ChatMessage,
    MessageRole,
    SessionHistoryResponse
)
from backend.storage.session_store import session_store
from backend.services.agent_service import agent_service
from backend.services.citation_service import citation_service
from backend.config import settings


logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("", response_model=ChatResponse, status_code=status.HTTP_200_OK)
async def chat(request: ChatRequest):
    """
    Send a chat message and get response (non-streaming).
    
    Returns answer with structured source references.
    """
    try:
        # Get or create session
        session_id = request.session_id
        if not session_id:
            session_id = await session_store.create_session()
        elif not await session_store.session_exists(session_id):
            raise HTTPException(
                status_code=404,
                detail=f"Session {session_id} not found or expired"
            )
        
        # Get conversation history with token budget
        history = await session_store.get_history(
            session_id,
            max_tokens=settings.max_history_tokens
        )
        
        # Store user message
        user_message = ChatMessage(
            role=MessageRole.USER,
            content=request.message
        )
        await session_store.add_message(session_id, user_message)
        
        # Invoke agent
        response_text, sources = await agent_service.chat(
            message=request.message,
            conversation_history=history,
            max_sources=request.max_sources
        )
        
        # Append formatted citations to response (now a no-op - sources handled separately)
        if request.include_sources and sources:
            response_with_citations = citation_service.append_citations_to_response(
                response_text,
                sources
            )
        else:
            response_with_citations = response_text
        
        # Store assistant response
        assistant_message = ChatMessage(
            role=MessageRole.ASSISTANT,
            content=response_with_citations
        )
        await session_store.add_message(session_id, assistant_message)
        
        return ChatResponse(
            session_id=session_id,
            message=response_with_citations,
            sources=sources if request.include_sources else [],
            metadata={
                "history_messages": len(history),
                "source_count": len(sources)
            }
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Chat endpoint error: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Chat processing failed: {str(e)}"
        )


@router.get("/stream")
async def chat_stream(
    message: str,
    session_id: Optional[str] = None,
):
    """
    Stream chat response via Server-Sent Events (SSE).
    
    Query params:
        - message: User's question
        - session_id: Optional session ID
    """
    try:
        # Get or create session
        if not session_id:
            session_id = await session_store.create_session()
        elif not await session_store.session_exists(session_id):
            raise HTTPException(
                status_code=404,
                detail=f"Session {session_id} not found"
            )
        
        # Get history
        history = await session_store.get_history(
            session_id,
            max_tokens=settings.max_history_tokens
        )
        
        # Store user message
        user_message = ChatMessage(
            role=MessageRole.USER,
            content=message
        )
        await session_store.add_message(session_id, user_message)
        
        # Stream response
        async def event_generator():
            full_response = ""
            
            async for chunk in agent_service.stream_chat(message, history):
                full_response += chunk
                yield {"data": chunk}
            
            # Store complete response
            assistant_message = ChatMessage(
                role=MessageRole.ASSISTANT,
                content=full_response
            )
            await session_store.add_message(session_id, assistant_message)
            
            # Send completion event
            yield {"event": "done", "data": session_id}
        
        return EventSourceResponse(event_generator())
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Chat stream error: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Streaming failed: {str(e)}"
        )


@router.get("/sessions/{session_id}", response_model=SessionHistoryResponse)
async def get_session_history(session_id: str):
    """Get full conversation history for a session."""
    try:
        if not await session_store.session_exists(session_id):
            raise HTTPException(
                status_code=404,
                detail=f"Session {session_id} not found"
            )
        
        messages = await session_store.get_history(session_id)
        info = await session_store.get_session_info(session_id)
        
        if not info:
            raise HTTPException(
                status_code=404,
                detail=f"Session info not found for {session_id}"
            )
        
        return SessionHistoryResponse(
            session_id=session_id,
            messages=messages,
            info=info
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get session error: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve session: {str(e)}"
        )


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(session_id: str):
    """Delete a conversation session."""
    try:
        deleted = await session_store.delete_session(session_id)
        
        if not deleted:
            raise HTTPException(
                status_code=404,
                detail=f"Session {session_id} not found"
            )
        
        return None
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Delete session error: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to delete session: {str(e)}"
        )
