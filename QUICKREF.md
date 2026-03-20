# GuardAI v2 - Quick Reference Card

## 🚀 Quick Start

```powershell
.\start.ps1
```

Then open: **http://localhost:8501**

---

## 💰 Critical Cost Commands

```powershell
# PAUSE Neptune (saves $0.48/hr)
cd aws
.\pause-neptune.ps1

# RESUME Neptune (starts billing)
cd aws
.\resume-neptune.ps1

# Check status
aws neptune-graph get-graph --graph-identifier YOUR_ID --query status
```

---

## 🔗 Service URLs

| Service | URL |
|---------|-----|
| Streamlit UI | http://localhost:8501 |
| FastAPI Docs | http://localhost:8000/api/v1/docs |
| Backend Health | http://localhost:8000/api/v1/health |
| MCP Server | http://localhost:8001/health |

---

## 📝 Common Tasks

### Upload Document
1. Click "Browse files" (sidebar)
2. Select PDF/DOCX/TXT
3. Click "🚀 Upload & Process"
4. Wait for 100% completion

### Ask Question
1. Type in chat input
2. Press Enter
3. View response + citations
4. Click "📚 View Sources"

### New Conversation
- Click "🔄 New Session" (sidebar)

### Delete Document
1. Click "🔄 Refresh List"
2. Expand document
3. Click "🗑️ Delete"

---

## 🐛 Quick Fixes

**"Backend not accessible"**
```powershell
python backend/main.py
```

**"Redis connection failed"**
```powershell
redis-server
```

**"Neptune connection failed"**
```powershell
cd aws
.\resume-neptune.ps1
```

**Reset everything**
```powershell
# Kill all Python processes
Get-Process python | Stop-Process -Force

# Restart
.\start.ps1
```

---

## 📊 Budget Tracking

**Target:** 50 hours/month = ~$35

**Current month usage:**
```powershell
aws ce get-cost-and-usage \
  --time-period Start=2026-03-01,End=2026-03-31 \
  --granularity MONTHLY \
  --metrics BlendedCost
```

---

## ✅ Checklist Before Shutdown

- [ ] Pause Neptune (`.\pause-neptune.ps1`)
- [ ] Verify status is STOPPED
- [ ] Close all PowerShell windows
- [ ] Check AWS billing dashboard

---

## 📚 Documentation

- [GETTING_STARTED.md](GETTING_STARTED.md) - Complete guide
- [frontend/README.md](frontend/README.md) - UI usage
- [docs/COST_OPTIMIZATION.md](docs/COST_OPTIMIZATION.md) - Budget tips

---

## 🆘 Emergency Stop

```powershell
# Stop all services NOW
Get-Process python,redis-server | Stop-Process -Force

# Pause Neptune NOW
aws neptune-graph stop-graph --graph-identifier YOUR_GRAPH_ID

# Verify billing stopped
aws neptune-graph get-graph --graph-identifier YOUR_GRAPH_ID --query status
```

---

**Remember:** 💰 Always pause Neptune when done! 💰
