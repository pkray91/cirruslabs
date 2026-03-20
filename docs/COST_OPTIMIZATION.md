# Cost Optimization Guide

## Current Setup (Cost Optimized)

✅ **S3**: Pay per use (~$0.023/GB storage + minimal requests)
✅ **Neptune Analytics**: $0.48/hour ONLY when running (can pause!)
✅ **Bedrock**: Pay per token (Claude Haiku ~$0.01/1K tokens)
❌ **OpenSearch Serverless**: DELETED (would be constant $0.24/hour)

**Total cost when Neptune paused**: ~$0 (only S3 storage)
**Total cost when Neptune active**: ~$0.48/hour

---

## Vector Search Architecture Options

### Option 1: Neptune Native Vector Search (CURRENT - Recommended for Dev)

**Advantages:**
- ✅ Single service (graph + vectors)
- ✅ Can pause Neptune to stop ALL charges
- ✅ Simpler architecture
- ✅ No additional services needed

**Limitations:**
- Vector search performance may be slower than dedicated OpenSearch
- Less mature vector indexing compared to OpenSearch

**Configuration:**
```env
USE_NEPTUNE_VECTOR_SEARCH=true
OPENSEARCH_ENDPOINT=
OPENSEARCH_COLLECTION_ID=
```

**Estimated Monthly Cost (8 hours/day usage):**
- Neptune: 8 hrs * 30 days * $0.48 = $115.20
- S3: ~$5
- Bedrock: ~$10 (moderate usage)
- **Total: ~$130** ⚠️ Exceeds budget

**Recommended usage pattern:**
- Work in 2-3 hour blocks
- Pause Neptune immediately after each session
- Target: 50 hours/month = $24 + S3 + Bedrock ≈ $40/month ✅

---

### Option 2: OpenSearch Serverless (For Production)

**Advantages:**
- ✅ Optimized kNN performance
- ✅ Better for large-scale vector search
- ✅ AWS-managed, auto-scaling

**Disadvantages:**
- ❌ Constant billing ($0.24/hour = $172.80/month minimum)
- ❌ Cannot pause or stop
- ❌ Far exceeds $100 budget

**When to use:**
- Production deployments with consistent traffic
- When budget allows ($300+/month)
- When vector search performance is critical

**To recreate:**
```powershell
cd aws
.\setup-resources.ps1 -AccountId "876163988113" -CreateOpenSearchOnly
```

Then update config:
```env
USE_NEPTUNE_VECTOR_SEARCH=false
OPENSEARCH_ENDPOINT=https://xyz.us-east-1.aoss.amazonaws.com
OPENSEARCH_COLLECTION_ID=xyz123
```

---

## Budget Management Strategy

### Daily Development Workflow

**Morning (Start Session):**
```powershell
cd aws
.\resume-neptune.ps1
# Wait 5-10 minutes for graph to become AVAILABLE
```

**Work for 2-3 hours:**
- Upload documents
- Test ingestion pipeline
- Query with agent
- Iterate on features

**End Session (CRITICAL):**
```powershell
cd aws
.\pause-neptune.ps1
# Immediately stops billing
```

### Monthly Target

- **50 hours Neptune active**: $24
- **S3 storage (10GB)**: $0.23
- **Bedrock (moderate)**: $10-15
- **Safety buffer**: $10
- **Total**: ~$50/month ✅ Well under $100 budget

---

## Cost Alerts

Set up billing alerts:

1. Go to AWS Console → Billing → Budgets
2. Create budget: $100/month
3. Alert thresholds:
   - 50% ($50) - Email warning
   - 80% ($80) - Email urgent
   - 100% ($100) - Email critical

4. Add forecast alert:
   - Alert when forecasted to exceed $100

---

## Emergency Cost Control

If approaching budget limit:

**Immediate actions:**
```powershell
# 1. Pause Neptune
aws neptune-graph stop-graph --graph-identifier YOUR_GRAPH_ID

# 2. Delete OpenSearch collection (if recreated)
aws opensearchserverless delete-collection --id YOUR_COLLECTION_ID

# 3. Check current charges
aws ce get-cost-and-usage \
  --time-period Start=2026-03-01,End=2026-03-31 \
  --granularity DAILY \
  --metrics BlendedCost
```

**Nuclear option (stop all charges):**
```powershell
# Delete Neptune graph entirely (saves snapshots)
aws neptune-graph delete-graph --graph-identifier YOUR_GRAPH_ID

# Empty S3 bucket
aws s3 rm s3://guardai-documents-bucket --recursive
```

---

## Recommended Setup for $100 Budget

1. ✅ Use Neptune native vector search
2. ✅ Pause Neptune when not actively developing
3. ✅ Work in focused 2-3 hour blocks
4. ✅ Set billing alerts at $50, $80, $100
5. ✅ Monitor costs weekly
6. ❌ Do NOT recreate OpenSearch Serverless
7. ❌ Do NOT leave Neptune running overnight

**This strategy should keep you under $50-60/month comfortably.**
