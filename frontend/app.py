# frontend/app.py
"""
GuardAI v2 - Streamlit Frontend
Document Q&A chat application with source citations.
"""

import streamlit as st
import httpx
import asyncio
from typing import List, Dict, Any, Optional
from datetime import datetime
import time


# Configuration
API_BASE_URL = "http://localhost:8000/api/v1"
TIMEOUT = 60.0


# Page configuration
st.set_page_config(
    page_title="GuardAI v2 - Document Q&A",
    page_icon="📚",
    layout="wide",
    initial_sidebar_state="expanded"
)


# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        font-weight: bold;
        color: #1f77b4;
        margin-bottom: 1rem;
    }
    .source-box {
        background-color: #f0f2f6;
        border-left: 4px solid #1f77b4;
        padding: 1rem;
        margin: 0.5rem 0;
        border-radius: 0.3rem;
    }
    .source-title {
        font-weight: bold;
        color: #1f77b4;
        margin-bottom: 0.3rem;
    }
    .source-metadata {
        font-size: 0.85rem;
        color: #666;
        margin-bottom: 0.5rem;
    }
    .source-content {
        font-style: italic;
        color: #333;
        padding: 0.5rem;
        background-color: white;
        border-radius: 0.2rem;
    }
    .relevance-badge {
        display: inline-block;
        padding: 0.2rem 0.5rem;
        background-color: #28a745;
        color: white;
        border-radius: 0.3rem;
        font-size: 0.8rem;
        font-weight: bold;
    }
    .stButton>button {
        width: 100%;
    }
    .upload-status {
        padding: 0.5rem;
        border-radius: 0.3rem;
        margin: 0.5rem 0;
    }
    .status-success {
        background-color: #d4edda;
        border-left: 4px solid #28a745;
        color: #155724;
    }
    .status-error {
        background-color: #f8d7da;
        border-left: 4px solid #dc3545;
        color: #721c24;
    }
    .status-processing {
        background-color: #fff3cd;
        border-left: 4px solid #ffc107;
        color: #856404;
    }
</style>
""", unsafe_allow_html=True)


# Initialize session state
if 'session_id' not in st.session_state:
    st.session_state.session_id = None
if 'messages' not in st.session_state:
    st.session_state.messages = []
if 'uploaded_docs' not in st.session_state:
    st.session_state.uploaded_docs = []


def check_backend_health() -> bool:
    """Check if backend is accessible."""
    try:
        response = httpx.get(f"{API_BASE_URL}/health", timeout=5.0)
        return response.status_code == 200
    except:
        return False


def upload_document(file) -> Dict[str, Any]:
    """Upload document to backend."""
    try:
        files = {"file": (file.name, file.getvalue(), file.type)}
        response = httpx.post(
            f"{API_BASE_URL}/documents/upload",
            files=files,
            timeout=TIMEOUT
        )
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError as e:
        st.error(f"Upload failed: {str(e)}")
        return None


def check_job_status(job_id: str) -> Dict[str, Any]:
    """Check document ingestion job status."""
    try:
        response = httpx.get(
            f"{API_BASE_URL}/documents/jobs/{job_id}",
            timeout=10.0
        )
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError as e:
        st.error(f"Failed to check job status: {str(e)}")
        return None


def send_message(message: str, session_id: Optional[str] = None) -> Dict[str, Any]:
    """Send chat message to backend."""
    try:
        payload = {
            "message": message,
            "session_id": session_id,
            "include_sources": True,
            "max_sources": 5
        }
        
        response = httpx.post(
            f"{API_BASE_URL}/chat",
            json=payload,
            timeout=TIMEOUT
        )
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError as e:
        st.error(f"Chat request failed: {str(e)}")
        return None


def list_documents() -> List[Dict[str, Any]]:
    """List all indexed documents."""
    try:
        response = httpx.get(
            f"{API_BASE_URL}/documents",
            timeout=10.0
        )
        response.raise_for_status()
        return response.json().get('documents', [])
    except httpx.HTTPError as e:
        st.error(f"Failed to list documents: {str(e)}")
        return []


def delete_document(document_id: str) -> bool:
    """Delete a document."""
    try:
        response = httpx.delete(
            f"{API_BASE_URL}/documents/{document_id}",
            timeout=30.0
        )
        response.raise_for_status()
        return True
    except httpx.HTTPError as e:
        st.error(f"Failed to delete document: {str(e)}")
        return False


def render_source_citation(source: Dict[str, Any], index: int):
    """Render a source citation in a nice format."""
    relevance_pct = source['relevance_score'] * 100
    
    # Color code relevance
    if relevance_pct >= 80:
        badge_color = "#28a745"
    elif relevance_pct >= 60:
        badge_color = "#ffc107"
    else:
        badge_color = "#dc3545"
    
    page_info = f", Page {source['page_number']}" if source.get('page_number') else ""
    
    st.markdown(f"""
    <div class="source-box">
        <div class="source-title">
            [{index}] {source['document_name']}
        </div>
        <div class="source-metadata">
            📑 {source['section_heading']}{page_info}
            <span class="relevance-badge" style="background-color: {badge_color};">
                {relevance_pct:.1f}% relevant
            </span>
        </div>
        <div class="source-content">
            "{source['verbatim_clause'][:300]}{'...' if len(source['verbatim_clause']) > 300 else ''}"
        </div>
    </div>
    """, unsafe_allow_html=True)


# Main app header
st.markdown('<div class="main-header">📚 GuardAI v2 - Document Q&A</div>', unsafe_allow_html=True)

# Check backend health
if not check_backend_health():
    st.error("⚠️ Backend is not accessible! Make sure the FastAPI server is running on port 8000.")
    st.code("python backend/main.py")
    st.stop()
else:
    st.success("✅ Backend connected")

# Sidebar
with st.sidebar:
    st.header("📁 Document Management")
    
    # Upload section
    st.subheader("Upload New Document")
    uploaded_file = st.file_uploader(
        "Choose a file",
        type=["pdf", "docx", "txt"],
        help="Upload PDF, DOCX, or TXT files"
    )
    
    if uploaded_file is not None:
        if st.button("🚀 Upload & Process"):
            with st.spinner("Uploading document..."):
                result = upload_document(uploaded_file)
                
                if result:
                    st.markdown(f"""
                    <div class="upload-status status-processing">
                        <strong>✓ Upload successful!</strong><br>
                        Job ID: {result['job_id']}<br>
                        Status: {result['status']}
                    </div>
                    """, unsafe_allow_html=True)
                    
                    # Track job status
                    progress_bar = st.progress(0)
                    status_text = st.empty()
                    
                    for i in range(30):  # Check for up to 30 seconds
                        time.sleep(1)
                        job_status = check_job_status(result['job_id'])
                        
                        if job_status:
                            progress = job_status['progress_percent']
                            progress_bar.progress(int(progress))
                            status_text.text(f"Status: {job_status['status']} ({progress}%)")
                            
                            if job_status['status'] == 'completed':
                                st.success(f"✅ Processing complete! {job_status['metadata'].get('chunks_created', 0)} chunks created.")
                                st.session_state.uploaded_docs.append(result['document_id'])
                                break
                            elif job_status['status'] == 'failed':
                                st.error(f"❌ Processing failed: {job_status.get('error_message', 'Unknown error')}")
                                break
    
    st.divider()
    
    # Document list
    st.subheader("📚 Indexed Documents")
    
    if st.button("🔄 Refresh List"):
        docs = list_documents()
        st.session_state.uploaded_docs = [doc['document_id'] for doc in docs]
    
    docs = list_documents()
    
    if docs:
        for doc in docs:
            with st.expander(f"📄 {doc['filename'][:30]}..."):
                st.write(f"**Document ID:** {doc['document_id']}")
                st.write(f"**Chunks:** {doc['chunk_count']}")
                st.write(f"**Status:** {doc['status']}")
                st.write(f"**Uploaded:** {doc['uploaded_at'][:10]}")
                
                if st.button(f"🗑️ Delete", key=f"del_{doc['document_id']}"):
                    if delete_document(doc['document_id']):
                        st.success("Deleted!")
                        st.rerun()
    else:
        st.info("No documents uploaded yet")
    
    st.divider()
    
    # Session management
    st.subheader("💬 Chat Session")
    
    if st.session_state.session_id:
        st.success(f"Active session: {st.session_state.session_id[:8]}...")
    else:
        st.info("No active session")
    
    if st.button("🔄 New Session"):
        st.session_state.session_id = None
        st.session_state.messages = []
        st.success("Session cleared!")
        st.rerun()

# Main chat interface
st.header("💬 Ask Questions About Your Documents")

# Display chat history
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        
        # Display sources if available
        if msg["role"] == "assistant" and msg.get("sources"):
            with st.expander(f"📚 View {len(msg['sources'])} Sources"):
                for idx, source in enumerate(msg["sources"], 1):
                    render_source_citation(source, idx)

# Chat input
if prompt := st.chat_input("Ask a question about your documents..."):
    # Add user message
    st.session_state.messages.append({"role": "user", "content": prompt})
    
    with st.chat_message("user"):
        st.markdown(prompt)
    
    # Get assistant response
    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            response = send_message(prompt, st.session_state.session_id)
            
            if response:
                # Update session ID
                if not st.session_state.session_id:
                    st.session_state.session_id = response['session_id']
                
                # Display response
                st.markdown(response['message'])
                
                # Display sources
                if response.get('sources'):
                    with st.expander(f"📚 View {len(response['sources'])} Sources", expanded=True):
                        for idx, source in enumerate(response['sources'], 1):
                            render_source_citation(source, idx)
                
                # Add to history
                st.session_state.messages.append({
                    "role": "assistant",
                    "content": response['message'],
                    "sources": response.get('sources', [])
                })
            else:
                st.error("Failed to get response from backend")

# Footer
st.divider()
st.caption("GuardAI v2 - Neptune GraphRAG Chat Agent | Powered by AWS Neptune Analytics, Bedrock, and LangGraph")
