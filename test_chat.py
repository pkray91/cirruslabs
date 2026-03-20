"""
Quick test script for the chat API with source citations.
Tests the complete Phase 4 implementation.
"""

import asyncio
import httpx
import json
from datetime import datetime


BASE_URL = "http://localhost:8000/api/v1"


async def test_chat():
    """Test chat endpoint with source citations."""
    
    print("=" * 60)
    print("GuardAI v2 - Chat API Test")
    print("=" * 60)
    print()
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        # Test 1: Simple chat query
        print("Test 1: Asking about laptop security policy...")
        print("-" * 60)
        
        chat_request = {
            "message": "What is the laptop security policy?",
            "include_sources": True,
            "max_sources": 3
        }
        
        try:
            response = await client.post(
                f"{BASE_URL}/chat",
                json=chat_request
            )
            response.raise_for_status()
            
            result = response.json()
            
            print(f"✓ Response received")
            print(f"  Session ID: {result['session_id']}")
            print(f"  Sources found: {len(result['sources'])}")
            print()
            
            print("Agent Response:")
            print("-" * 60)
            print(result['message'])
            print()
            
            if result['sources']:
                print("Structured Sources (JSON):")
                print("-" * 60)
                for idx, source in enumerate(result['sources'], 1):
                    print(f"\n[{idx}] {source['document_name']}")
                    print(f"    Section: {source['section_heading']}")
                    print(f"    Page: {source.get('page_number', 'N/A')}")
                    print(f"    Relevance: {source['relevance_score']:.2%}")
                    print(f"    Excerpt: {source['verbatim_clause'][:100]}...")
            
            print()
            print("=" * 60)
            print("✓ Test passed!")
            print("=" * 60)
            
            # Save session_id for potential follow-up
            return result['session_id']
            
        except httpx.HTTPError as e:
            print(f"✗ Test failed: {e}")
            if hasattr(e, 'response'):
                print(f"  Response: {e.response.text}")
            return None


async def test_follow_up(session_id: str):
    """Test follow-up question in same session."""
    
    if not session_id:
        print("Skipping follow-up test (no session_id)")
        return
    
    print()
    print("Test 2: Follow-up question (same session)...")
    print("-" * 60)
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        chat_request = {
            "message": "What happens if the laptop is lost?",
            "session_id": session_id,
            "include_sources": True,
            "max_sources": 2
        }
        
        try:
            response = await client.post(
                f"{BASE_URL}/chat",
                json=chat_request
            )
            response.raise_for_status()
            
            result = response.json()
            
            print(f"✓ Follow-up response received")
            print(f"  Same session: {result['session_id'] == session_id}")
            print(f"  Sources found: {len(result['sources'])}")
            print()
            
            print("Response (first 500 chars):")
            print("-" * 60)
            print(result['message'][:500])
            print()
            
        except httpx.HTTPError as e:
            print(f"✗ Follow-up test failed: {e}")


async def test_health():
    """Test health endpoint."""
    
    print("Checking backend health...")
    print("-" * 60)
    
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            response = await client.get(f"{BASE_URL}/health")
            response.raise_for_status()
            
            health = response.json()
            
            print(f"✓ Backend is {health['status']}")
            print(f"  Version: {health['version']}")
            print(f"  Environment: {health['environment']}")
            print()
            
            # Check services
            for service, status in health['services'].items():
                icon = "✓" if status in ["healthy", "unknown"] else "✗"
                print(f"  {icon} {service}: {status}")
            
            print()
            
        except httpx.HTTPError as e:
            print(f"✗ Health check failed: {e}")
            print()


async def main():
    """Run all tests."""
    
    # Check health first
    await test_health()
    
    # Test chat with source citations
    session_id = await test_chat()
    
    # Test follow-up question
    if session_id:
        await test_follow_up(session_id)
    
    print()
    print("=" * 60)
    print("All tests complete!")
    print("=" * 60)


if __name__ == "__main__":
    print()
    print("Make sure backend is running:")
    print("  python backend/main.py")
    print()
    
    asyncio.run(main())
