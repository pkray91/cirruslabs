# GuardAI v2 - Neptune GraphRAG Chat Agent

A production-grade document Q&A chat application powered by AWS Neptune Analytics, OpenSearch Serverless, and Amazon Bedrock.

## Architecture

```
S3 → Bedrock (Cohere Embed v4) → Neptune Analytics
  → FastAPI (port 8000) + Neptune MCP Server (port 8001)
  → LangGraph Agent (Claude 3.5 Sonnet)
  → Streamlit Frontend
```

## Key Features

- **Hybrid RAG**: Combines Neptune vector similarity search with graph traversal
- **Structured Citations**: Every answer includes verbatim source clauses with document name, section, page number
- **Session Management**: Redis-backed conversation sessions with token-budget trimming
- **Cost Optimized**: Auto-pause Neptune when idle, uses Haiku for chat, Nova Lite for extraction
- **Streaming Responses**: SSE-based streaming for real-time chat experience

## Tech Stack

### AWS Services
- **Neptune Analytics** (16 mNCU): Graph store for entities, relationships, and vector search
- **OpenSearch Serverless**: Vector store (optional, Neptune vector search used by default)
- **Amazon Bedrock**: Cohere Embed v4, Claude 3.5 Sonnet, Claude 3 Haiku, Gemini 2.5 Flash
- **Amazon S3**: Document storage
- **IAM**: Role-based access control

### Backend
- **FastAPI**: REST API with SSE streaming
- **LangGraph**: Agentic workflow framework with ReAct pattern
- **LangChain**: Tool integration and LLM orchestration
- **LlamaIndex**: Document chunking and node parsing
- **Redis**: Session storage with TTL
- **Python 3.11+**

### Frontend
- **Streamlit**: Document upload and chat interface

## Project Structure

```
backend/
├── main.py                 # FastAPI application entry point
├── mcp_server.py          # Neptune MCP server (port 8001)
├── config.py              # Pydantic settings management
├── api/
│   ├── health.py          # Health check endpoints
│   ├── documents.py       # Document CRUD endpoints
│   └── chat.py            # Chat endpoints with SSE streaming
├── services/
│   ├── agent_service.py        # Strands Agent orchestration
│   ├── ingestion_service.py    # Document chunking + indexing
│   ├── vector_service.py       # OpenSearch operations
│   ├── graph_service.py        # Neptune Analytics operations
│   └── document_service.py     # S3 document management
├── models/
│   ├── chat.py            # Chat request/response models
│   └── documents.py       # Document models
├── storage/
│   ├── job_store.py       # Background job tracking
│   └── session_store.py   # Redis session management
└── tools/
    ├── vector_search.py   # Vector search tool for agent
    └── graph_cypher.py    # Cypher query tool for agent
```

## Quick Start

**Already provisioned? Start the app:**

```powershell
.\start.ps1
```

Then open your browser to: **http://localhost:8501**

**First time?** See [GETTING_STARTED.md](GETTING_STARTED.md) for complete setup guide.

**Quick reference?** See [QUICKREF.md](QUICKREF.md) for common commands.

1. **AWS Account** with:
   - Neptune Analytics graph provisioned (16 mNCU, paused when idle)
   - OpenSearch Serverless collection (dev mode, 1 OCU)
   - S3 bucket for documents
   - Bedrock model access enabled (us-east-1)
   - IAM roles configured (see Phase 1)

2. **Local Environment**:
   - Python 3.11+
   - Redis server (localhost:6379)
   - AWS CLI configured with credentials

## Setup Instructions

### 1. Clone and Create Virtual Environment

```powershell
# Navigate to project directory
cd "c:\Users\TaqiuddinMohammed\OneDrive - cirruslabs.io\Documents\Projects\GuardAI v2"

# Activate virtual environment (already exists)
.\.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment Variables

```powershell
# Copy template and edit with your AWS resource IDs
cp .env.template .env

# Edit .env with your values:
# - AWS account ID
# - Neptune graph ID and endpoint
# - OpenSearch endpoint and collection ID (optional)
# - S3 bucket name
```

### 3. Start Redis (if not running)

```powershell
# Install Redis via Chocolatey (if needed)
choco install redis-64

# Start Redis
redis-server
```

### 4. Start Backend Services

```powershell
# Terminal 1: Start FastAPI backend
python -m backend.main

# Terminal 2: Start MCP server (Neptune graph access)
python backend/mcp_server.py
```

### 5. Access API Documentation

Open browser to: http://localhost:8000/api/v1/docs

## API Endpoints

### Document Ingestion
- `POST /api/v1/documents/upload` - Upload document for processing
- `GET /api/v1/documents/jobs/{job_id}` - Check ingestion job status
- `GET /api/v1/documents` - List all indexed documents
- `DELETE /api/v1/documents/{document_id}` - Delete document and embeddings

### Chat
- `POST /api/v1/chat` - Send chat message (non-streaming)
- `GET /api/v1/chat/stream` - Stream chat response via SSE
- `GET /api/v1/chat/sessions/{session_id}` - Get session history
- `DELETE /api/v1/chat/sessions/{session_id}` - Clear session

### Health
- `GET /api/v1/health` - Comprehensive health check
- `GET /api/v1/health/ready` - Readiness probe
- `GET /api/v1/health/live` - Liveness probe

## Cost Management

⚠️ **IMPORTANT: Budget = $100 total**

### Hourly Costs:
- Neptune Analytics (16 mNCU): **$0.48/hr** when running
- OpenSearch Serverless (1 OCU dev): **$0.24/hr** (optional, can be disabled)
- Bedrock Claude 3.5 Sonnet: ~$0.01 per 1000 input tokens

### Cost Optimization:
1. **Always pause Neptune when not in use**:
   ```bash
   aws neptune-graph stop-graph --graph-identifier <GRAPH_ID>
   ```

2. **Set budget alert** at $80 threshold in AWS Billing Console

3. **Use dev models during testing**:
   - Chat LLM: Claude 3.5 Haiku (cheapest)
   - Extraction: Nova Lite (cost-effective)

4. **Auto-pause enabled**: Neptune pauses after 60 minutes of inactivity (configurable in `.env`)

## Development Phases

- [x] **Phase 1**: IAM Roles & Policies ✅
- [x] **Phase 2**: AWS Resource Setup (S3, Neptune, OpenSearch) ✅
- [x] **Phase 3**: Document Ingestion Pipeline ✅
- [x] **Phase 4**: Hybrid RAG Agent with MCP Tools ✅
- [x] **Phase 5**: FastAPI Endpoints (documents, chat) ✅
- [x] **Phase 6**: Redis Session Management ✅
- [x] **Phase 7**: Streamlit Frontend ✅

**Status: PRODUCTION READY** 🎉

## Documentation

- **[GETTING_STARTED.md](GETTING_STARTED.md)** - Complete setup and usage guide
- **[QUICKREF.md](QUICKREF.md)** - Quick reference card for common tasks
- **[frontend/README.md](frontend/README.md)** - Streamlit UI documentation
- **[docs/COST_OPTIMIZATION.md](docs/COST_OPTIMIZATION.md)** - Budget management strategy
- **[docs/PHASE4_COMPLETE.md](docs/PHASE4_COMPLETE.md)** - Agent citation details
- **[docs/PHASE3_COMPLETE.md](docs/PHASE3_COMPLETE.md)** - Ingestion pipeline docs

## License

Proprietary - Cirrus Labs
