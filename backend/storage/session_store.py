# backend/storage/session_store.py
"""
Redis-backed session storage for conversation history.
Manages token-budget trimming and TTL-based expiration.
"""

import logging
import json
import uuid
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta

import redis.asyncio as redis
import tiktoken

from backend.config import settings
from backend.models.chat import ChatMessage, SessionInfo, MessageRole


logger = logging.getLogger(__name__)


class SessionStore:
    """Redis-backed session storage with token budget management."""
    
    def __init__(self):
        self.redis_client = redis.Redis(
            host=settings.redis_host,
            port=settings.redis_port,
            db=settings.redis_db,
            password=settings.redis_password,
            decode_responses=True
        )
        self.encoder = tiktoken.get_encoding("cl100k_base")  # GPT-4 tokenizer
    
    async def ping(self):
        """Test Redis connection."""
        return await self.redis_client.ping()
    
    def _session_key(self, session_id: str) -> str:
        """Get Redis key for session."""
        return f"session:{session_id}"
    
    def _session_info_key(self, session_id: str) -> str:
        """Get Redis key for session info."""
        return f"session_info:{session_id}"
    
    def _count_tokens(self, text: str) -> int:
        """Count tokens in text using tiktoken."""
        return len(self.encoder.encode(text))
    
    async def create_session(self) -> str:
        """Create a new session and return session ID."""
        session_id = str(uuid.uuid4())
        
        # Initialize session info
        info = SessionInfo(
            session_id=session_id,
            created_at=datetime.utcnow(),
            last_active=datetime.utcnow(),
            message_count=0,
            total_tokens=0
        )
        
        await self.redis_client.setex(
            self._session_info_key(session_id),
            settings.session_ttl_seconds,
            info.model_dump_json()
        )
        
        logger.info(f"Created session: {session_id}")
        return session_id
    
    async def add_message(
        self,
        session_id: str,
        message: ChatMessage
    ):
        """Add a message to session history."""
        key = self._session_key(session_id)
        
        # Append message
        message_json = message.model_dump_json()
        await self.redis_client.rpush(key, message_json)
        
        # Update TTL
        await self.redis_client.expire(key, settings.session_ttl_seconds)
        
        # Update session info
        info_key = self._session_info_key(session_id)
        info_json = await self.redis_client.get(info_key)
        
        if info_json:
            info = SessionInfo.model_validate_json(info_json)
            info.message_count += 1
            info.total_tokens += self._count_tokens(message.content)
            info.last_active = datetime.utcnow()
            
            await self.redis_client.setex(
                info_key,
                settings.session_ttl_seconds,
                info.model_dump_json()
            )
    
    async def get_history(
        self,
        session_id: str,
        max_tokens: Optional[int] = None
    ) -> List[ChatMessage]:
        """
        Get conversation history with optional token budget trimming.
        
        Args:
            session_id: Session identifier
            max_tokens: Maximum tokens to return (trims from oldest)
        
        Returns:
            List of chat messages, newest first if trimmed
        """
        key = self._session_key(session_id)
        messages_json = await self.redis_client.lrange(key, 0, -1)
        
        messages = [
            ChatMessage.model_validate_json(msg)
            for msg in messages_json
        ]
        
        # Apply token budget trimming if specified
        if max_tokens is not None:
            messages = self._trim_to_token_budget(messages, max_tokens)
        
        return messages
    
    def _trim_to_token_budget(
        self,
        messages: List[ChatMessage],
        max_tokens: int
    ) -> List[ChatMessage]:
        """
        Trim message history to fit within token budget.
        Keeps most recent messages that fit within budget.
        
        Args:
            messages: Full message history
            max_tokens: Maximum tokens allowed
        
        Returns:
            Trimmed message list
        """
        if not messages:
            return []
        
        # Count tokens from newest to oldest
        total_tokens = 0
        trimmed = []
        
        for message in reversed(messages):
            msg_tokens = self._count_tokens(message.content)
            
            if total_tokens + msg_tokens <= max_tokens:
                trimmed.insert(0, message)
                total_tokens += msg_tokens
            else:
                break
        
        if len(trimmed) < len(messages):
            logger.info(
                f"Trimmed history from {len(messages)} to {len(trimmed)} messages "
                f"({total_tokens} tokens)"
            )
        
        return trimmed
    
    async def get_session_info(self, session_id: str) -> Optional[SessionInfo]:
        """Get session metadata."""
        info_key = self._session_info_key(session_id)
        info_json = await self.redis_client.get(info_key)
        
        if info_json:
            return SessionInfo.model_validate_json(info_json)
        return None
    
    async def delete_session(self, session_id: str) -> bool:
        """Delete a session and all its messages."""
        key = self._session_key(session_id)
        info_key = self._session_info_key(session_id)
        
        deleted = await self.redis_client.delete(key, info_key)
        logger.info(f"Deleted session: {session_id}")
        
        return deleted > 0
    
    async def session_exists(self, session_id: str) -> bool:
        """Check if session exists."""
        return bool(await self.redis_client.exists(self._session_key(session_id)))
    
    async def get_all_session_keys(self) -> List[str]:
        """Get all active session keys."""
        try:
            # Get all session keys from Redis
            pattern = "session:*"
            keys = []
            async for key in self.redis_client.scan_iter(match=pattern):
                # Extract session_id from key "session:uuid"
                if key.startswith("session:") and not key.startswith("session_info:"):
                    session_id = key.replace("session:", "")
                    keys.append(session_id)
            return keys
        except Exception as e:
            logger.error(f"Failed to get session keys: {e}")
            return []
    
    async def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Get full session data including messages."""
        try:
            messages = await self.get_messages(session_id)
            info = await self.get_session_info(session_id)
            
            if messages or info:
                return {
                    'session_id': session_id,
                    'messages': [msg.model_dump() for msg in messages] if messages else [],
                    'info': info.model_dump() if info else None
                }
            return None
        except Exception as e:
            logger.error(f"Failed to get session data: {e}")
            return None
    
    async def close(self):
        """Close Redis connection."""
        await self.redis_client.close()


# Global session store instance
session_store = SessionStore()
