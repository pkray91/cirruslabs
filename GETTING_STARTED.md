# GuardAI v2 - Complete Setup and Usage Guide

## Project Overview

GuardAI v2 is a production-grade document Q&A chat application using AWS Neptune Analytics (GraphRAG), Amazon Bedrock, and LangGraph. Every answer includes verbatim source citations with document name, section, page number, and relevance score.

---

## Quick Start (TL;DR)

```powershell
# 1. Resume Neptune (if paused)
cd aws
.\resume-neptune.ps1

# 2. Start all services
cd ..
.\start.ps1

# 3. Open browser to http://localhost:8501
# 4. Upload documents and start chatting!

# 5. IMPORTANT: Pause Neptune when done
cd aws
.\pause-neptune.ps1
```

---

## Architecture

```
S3 → Bedrock (Titan Embed v2) → Neptune Analytics (Graph + Vectors)
→ FastAPI (8000) + Neptune MCP Server (8001)
→ LangGraph Agent (Claude 3.5 Haiku)
→ Streamlit Frontend (8501)
```

**Services:**
- **Neptune Analytics** - Graph database + native vector search (pausable!)
- **Amazon Bedrock** - Embeddings (Titan v2) + LLM (Claude 3.5 Haiku)
- **Amazon S3** - Document storage
- **Redis** - Session management
- **FastAPI** - REST API backend
- **Streamlit** - Web frontend

---

## Prerequisites

### AWS Resources (Already Provisioned)
- ✅ S3 bucket: `guardai-documents-bucket`
- ✅ Neptune Analytics graph: `guardai-knowledge-graph`
- ✅ IAM roles configured
- ✅ Bedrock model access enabled

### Local Setup
```powershell
# Python 3.11+ with virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt

# Install Redis (if not installed)
choco install redis-64

# Configure AWS credentials
$env:AWS_ACCESS_KEY_ID="your-key"
$env:AWS_SECRET_ACCESS_KEY="your-secret"
$env:AWS_DEFAULT_REGION="us-east-1"
```

---

## Startup Guide

### Option 1: Automated Startup (Recommended)

```powershell
.\start.ps1
```

This script:
- Checks all prerequisites
- Verifies Neptune status (offers to resume if paused)
- Starts backend, MCP server, and frontend in separate windows
- Opens Streamlit UI automatically

### Option 2: Manual Startup

```powershell
# Terminal 1: Start Redis
redis-server

# Terminal 2: Start FastAPI backend
.\.venv\Scripts\Activate.ps1
python backend/main.py

# Terminal 3: Start MCP server
.\.venv\Scripts\Activate.ps1
python backend/mcp_server.py

# Terminal 4: Start Streamlit frontend
.\.venv\Scripts\Activate.ps1
streamlit run frontend/app.py
```

---

## Using the Application

### 1. Upload Documents

**Via Streamlit UI:**
1. Open http://localhost:8501
2. Click "Browse files" in sidebar
3. Select PDF, DOCX, or TXT file
4. Click "🚀 Upload & Process"
5. Wait for processing (progress bar shows status)

**Supported formats:**
- PDF (with page extraction)
- DOCX (with section extraction)
- TXT (plain text)

**Processing pipeline:**
- Text extraction with metadata preservation
- Chunking (512 tokens, 128 overlap)
- Embedding generation (Titan Text Embed v2)
- Indexing in Neptune (graph + vectors)

### 2. Ask Questions

**In the chat interface:**
1. Type your question in the input box
2. Press Enter
3. View AI response with citations
4. Click "📚 View Sources" to see detailed references

**Example questions:**
- "What is the laptop security policy?"
- "What are the password requirements?"
- "What should I do if my laptop is lost?"
- "Compare the policies in sections 2 and 3"

### 3. View Source Citations

Every answer includes:
- **Document name** - Source filename
- **Section heading** - Extracted section/clause
- **Page number** - Location in document
- **Verbatim text** - Exact quote (no paraphrasing!)
- **Relevance score** - Color-coded (green >80%, yellow >60%, red <60%)

---

## API Documentation

### REST API Endpoints

**Base URL:** http://localhost:8000/api/v1

#### Document Endpoints
- `POST /documents/upload` - Upload document
- `GET /documents/jobs/{job_id}` - Check ingestion status
- `GET /documents` - List all documents
- `DELETE /documents/{document_id}` - Delete document

#### Chat Endpoints
- `POST /chat` - Send message (non-streaming)
- `GET /chat/stream` - Stream response via SSE
- `GET /chat/sessions/{session_id}` - Get session history
- `DELETE /chat/sessions/{session_id}` - Clear session

#### Health Endpoints
- `GET /health` - Comprehensive health check
- `GET /health/ready` - Readiness probe
- `GET /health/live` - Liveness probe

**Interactive docs:** http://localhost:8000/api/v1/docs

---

## Cost Management

### Current Costs

**When Neptune is RUNNING:**
- Neptune Analytics: $0.48/hour (16 mNCU)
- Bedrock: ~$0.01 per 1K tokens (Claude 3.5 Haiku)
- S3: ~$0.023/GB/month
- **Total: ~$0.48/hour + minimal Bedrock**

**When Neptune is PAUSED:**
- S3 only: ~$0.023/GB/month
- **Total: ~$0.23/month for 10GB**

### Budget Strategy (Stay Under $100)

**Recommended usage:**
- Work in 2-3 hour focused sessions
- Target: 50 hours/month = $24 + $10 Bedrock = $34/month ✅

**Critical:** Always pause Neptune when done!

```powershell
cd aws
.\pause-neptune.ps1
```

### Cost Monitoring

```powershell
# Check current charges
aws ce get-cost-and-usage \
  --time-period Start=2026-03-01,End=2026-03-31 \
  --granularity MONTHLY \
  --metrics BlendedCost
```

---

## Troubleshooting

### Backend Not Accessible

**Symptoms:** Streamlit shows "Backend is not accessible"

**Solutions:**
```powershell
# Check if backend is running
# Should see: INFO: Uvicorn running on http://0.0.0.0:8000

# Restart backend
python backend/main.py
```

### Neptune Connection Errors

**Symptoms:** "Neptune Analytics connection failed"

**Solutions:**
1. Check Neptune status:
   ```powershell
   aws neptune-graph get-graph --graph-identifier YOUR_GRAPH_ID --query status
   ```

2. If STOPPED, resume:
   ```powershell
   cd aws
   .\resume-neptune.ps1
   ```

3. Wait 5-10 minutes for graph to become AVAILABLE

### Document Upload Failures

**Symptoms:** Upload stuck or fails

**Common causes:**
1. Neptune is paused
2. File too large (>50MB)
3. Unsupported file type
4. Redis not running

**Solutions:**
```powershell
# Check Redis
redis-cli ping  # Should return PONG

# Check backend logs for specific error
# Look in terminal where main.py is running
```

### No Sources in Response

**Symptoms:** Agent responds but shows 0 sources

**Causes:**
1. No documents uploaded yet
2. Question not related to uploaded content
3. Vector search not finding relevant chunks

**Solutions:**
1. Upload relevant documents first
2. Ask questions specifically about document content
3. Check that ingestion completed successfully

### Redis Connection Error

**Symptoms:** "Redis connection failed"

**Solution:**
```powershell
# Start Redis
redis-server

# Or install if not present
choco install redis-64
```

---

## Development Workflow

### Making Code Changes

```powershell
# Backend changes
# Edit files in backend/
# Backend auto-reloads if DEBUG=true in .env

# Frontend changes
# Edit frontend/app.py
# Streamlit auto-reloads on file save

# Test changes
python test_chat.py
```

### Adding New Features

1. **New API endpoint:** Add to `backend/api/`
2. **New service:** Add to `backend/services/`
3. **New model:** Add to `backend/models/`
4. **Frontend component:** Edit `frontend/app.py`

### Running Tests

```powershell
# Test chat API
python test_chat.py

# Test document upload via API
curl -X POST http://localhost:8000/api/v1/documents/upload \
  -F "file=@test.pdf"
```

---

## Project Structure

```
GuardAI v2/
├── backend/
│   ├── main.py              # FastAPI app
│   ├── mcp_server.py        # Neptune MCP server
│   ├── config.py            # Settings
│   ├── api/                 # REST endpoints
│   ├── services/            # Business logic
│   ├── models/              # Pydantic models
│   ├── storage/             # Redis/job store
│   └── tools/               # Agent tools (future)
├── frontend/
│   └── app.py               # Streamlit UI
├── aws/
│   ├── setup-resources.ps1  # Provision AWS
│   ├── pause-neptune.ps1    # Pause graph
│   └── resume-neptune.ps1   # Resume graph
├── iam/
│   ├── setup-iam.ps1        # Create IAM roles
│   └── *.json               # Policy documents
├── docs/
│   ├── PHASE3_COMPLETE.md   # Ingestion docs
│   ├── PHASE4_COMPLETE.md   # Agent docs
│   └── COST_OPTIMIZATION.md # Budget guide
├── .env                     # Configuration
├── requirements.txt         # Dependencies
├── start.ps1                # Startup script
└── test_chat.py             # API test script
```

---

## Phase Completion Status

- [x] **Phase 1:** IAM Roles & Policies
- [x] **Phase 2:** AWS Resource Provisioning
- [x] **Phase 3:** Document Ingestion Pipeline
- [x] **Phase 4:** Agent Source Reference Extraction
- [x] **Phase 5:** Streamlit Frontend
- [ ] **Phase 6:** Production Hardening (optional)
- [ ] **Phase 7:** Advanced Features (optional)

---

## Shutdown Procedure

### Safe Shutdown

```powershell
# 1. Close Streamlit (Ctrl+C in terminal or close window)

# 2. Stop FastAPI backend (Ctrl+C or close window)

# 3. Stop MCP server (Ctrl+C or close window)

# 4. CRITICAL: Pause Neptune
cd aws
.\pause-neptune.ps1

# 5. Stop Redis (optional if using for other projects)
# Ctrl+C in Redis terminal
```

### Cost Verification

```powershell
# After pausing, verify Neptune is stopped
aws neptune-graph get-graph --graph-identifier YOUR_GRAPH_ID --query status
# Should return: STOPPED

# Check current billing
# AWS Console → Billing Dashboard
```

---

## Best Practices

### Document Upload
- Use descriptive filenames
- Keep documents under 20MB
- Upload related documents together
- Verify ingestion completes before asking questions

### Question Formulation
- Be specific about what you want
- Reference document topics clearly
- Use follow-up questions to dig deeper
- Ask for specific sections or pages when needed

### Cost Optimization
- Work in focused sessions (2-3 hours)
- Pause Neptune immediately after work
- Monitor AWS budget regularly
- Delete unused documents to save S3 costs

### Session Management
- Sessions expire after 24 hours
- Start new session for topic changes
- Review history before asking follow-ups

---

## Support & Documentation

**Key Documents:**
- [Frontend README](frontend/README.md) - UI usage
- [Cost Optimization](docs/COST_OPTIMIZATION.md) - Budget strategy
- [Phase 4 Complete](docs/PHASE4_COMPLETE.md) - Citation details
- [Phase 3 Complete](docs/PHASE3_COMPLETE.md) - Ingestion pipeline

**Testing:**
- API docs: http://localhost:8000/api/v1/docs
- Test script: `python test_chat.py`
- Health check: http://localhost:8000/api/v1/health

---

## Next Steps

1. **Try the frontend:** Upload a document and ask questions
2. **Test different document types:** PDF, DOCX, TXT
3. **Experiment with queries:** Different question styles
4. **Review citations:** Verify accuracy and relevance
5. **Monitor costs:** Check AWS billing dashboard

**Remember:** Pause Neptune when done! 💰

---

**Project:** GuardAI v2 - Neptune GraphRAG Chat Agent  
**Status:** Production-ready with cost optimization  
**Budget:** $100 total, ~$35-40/month recommended usage  
**Last Updated:** March 15, 2026
