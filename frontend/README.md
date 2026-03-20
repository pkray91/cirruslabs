# GuardAI v2 Streamlit Frontend

A user-friendly web interface for the Neptune GraphRAG Chat Agent.

## Features

- **📁 Document Upload** - Drag-and-drop PDF, DOCX, and TXT files
- **💬 Chat Interface** - Ask questions with real-time responses
- **📚 Source Citations** - View verbatim source references with relevance scores
- **🔄 Session Management** - Persistent conversation history
- **📋 Document Management** - List, view, and delete indexed documents

## Quick Start

### 1. Ensure Backend is Running

```powershell
# Terminal 1: Start FastAPI backend
python backend/main.py

# Terminal 2: Start Neptune MCP server
python backend/mcp_server.py

# Ensure Redis is running
redis-server
```

### 2. Start Streamlit Frontend

```powershell
streamlit run frontend/app.py
```

The app will open automatically in your browser at: **http://localhost:8501**

## Usage

### Upload Documents

1. Click **"Browse files"** in the sidebar
2. Select a PDF, DOCX, or TXT file
3. Click **"🚀 Upload & Process"**
4. Wait for processing to complete (progress bar shows status)

### Ask Questions

1. Type your question in the chat input at the bottom
2. Press Enter or click Send
3. View the AI response with source citations
4. Click **"📚 View Sources"** to see detailed references

### Manage Documents

- Click **"🔄 Refresh List"** to see all indexed documents
- Expand document entries to view details
- Click **"🗑️ Delete"** to remove documents

### Session Management

- Current session ID shown in sidebar
- Click **"🔄 New Session"** to start fresh conversation
- Chat history persists within a session

## Interface Overview

### Sidebar (Left)
- Document upload interface
- Document list and management
- Session controls

### Main Area (Center)
- Chat conversation display
- Message input box
- Source citation viewer

## Source Citations

Each answer includes structured citations:

```
[1] Document_Name.pdf
📑 Section Heading, Page 3
🎯 92.5% relevant

"Verbatim text from the source document preserving
exact wording and context..."
```

**Citation Details:**
- **Document name** - Source filename
- **Section** - Heading or clause identifier
- **Page number** - Location in document
- **Relevance score** - How relevant to the question (color-coded)
- **Verbatim text** - Exact quote from source

## Keyboard Shortcuts

- **Enter** - Send message
- **Shift+Enter** - New line in message
- **Ctrl+R** - Refresh page

## Troubleshooting

### "Backend is not accessible"

**Problem:** Frontend can't connect to backend

**Solution:**
```powershell
# Check if backend is running
# Terminal should show: INFO: Uvicorn running on http://0.0.0.0:8000

# Restart backend if needed
python backend/main.py
```

### Document Upload Stuck

**Problem:** Upload progress stays at 0%

**Solutions:**
1. Check Neptune Analytics is running (not paused)
2. Verify Redis is accessible
3. Check backend logs for errors
4. File size may be too large (>50MB not recommended)

### No Sources in Response

**Problem:** Agent responds but shows no citations

**Cause:** May need to upload documents first, or question not related to uploaded content

**Solution:**
1. Upload relevant documents
2. Ask questions specifically about uploaded content
3. Check that ingestion completed successfully

### Session Lost

**Problem:** Conversation history disappeared

**Solution:**
- Session expires after 24 hours (Redis TTL)
- Click "🔄 New Session" to restart
- Check Redis is running

## Configuration

Edit connection settings in `frontend/app.py`:

```python
# API Configuration
API_BASE_URL = "http://localhost:8000/api/v1"
TIMEOUT = 60.0  # Request timeout in seconds
```

## Tips

1. **Upload Strategy:**
   - Upload related documents together
   - Use descriptive filenames
   - Keep documents under 20MB for best performance

2. **Question Formulation:**
   - Be specific about what you want to know
   - Reference document topics when possible
   - Use follow-up questions to dive deeper

3. **Source Review:**
   - Check relevance scores (>80% = highly relevant)
   - Read full verbatim text for context
   - Verify page numbers match your documents

4. **Performance:**
   - First question in session may be slower (agent initialization)
   - Subsequent questions are faster (cached context)
   - Complex multi-hop questions take longer

## Cost Awareness

Frontend usage incurs backend costs:
- ~$0.01 per question (Bedrock tokens)
- Neptune must be running ($0.48/hr)
- Remember to pause Neptune when done!

```powershell
# Pause Neptune after use
cd aws
.\pause-neptune.ps1
```

## Advanced Features

### Multiple Document Queries

Ask questions that span multiple documents:
> "Compare the security policies in Document A and Document B"

### Specific Section Queries

Target specific sections:
> "What does section 3.2 say about data retention?"

### Factual Verification

Request specific evidence:
> "Show me the exact wording about password requirements"

## Screenshots

*(Screenshots placement - add later)*

## Support

If issues persist:
1. Check backend logs in terminal
2. Verify all services running (Redis, Neptune, Backend)
3. Review [docs/PHASE4_COMPLETE.md](../docs/PHASE4_COMPLETE.md)
4. Test with [test_chat.py](../test_chat.py) first

## Next Steps

After using the frontend:
- Test with your own documents
- Experiment with different question types
- Review citation accuracy
- Provide feedback for improvements
