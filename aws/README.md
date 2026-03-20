# AWS Resource Management Scripts

This directory contains PowerShell scripts for provisioning and managing AWS resources.

## Scripts

### `setup-resources.ps1`
Main provisioning script that creates:
- S3 bucket for document storage
- OpenSearch Serverless collection for vector search
- Neptune Analytics graph for knowledge graph
- Verifies Bedrock model access

### `pause-neptune.ps1`
Utility script to pause Neptune Analytics graph to avoid hourly charges.

### `resume-neptune.ps1`
Utility script to resume Neptune Analytics graph when needed.

## Usage

### Initial Resource Setup

```powershell
# Navigate to aws directory
cd aws

# Run provisioning script
.\setup-resources.ps1 -AccountId "876163988113" -Region "us-east-1"
```

**What it creates:**
1. **S3 Bucket**: `guardai-documents-bucket`
   - Versioning enabled
   - Tagged for cost tracking
   
2. **OpenSearch Serverless Collection**: `guardai-vectors`
   - VECTORSEARCH type (optimized for kNN)
   - Encryption, network, and data access policies
   - Public access for development (restrict in production)
   - **Cost**: ~$0.24/hour (1 OCU minimum)

3. **Neptune Analytics Graph**: `guardai-knowledge-graph`
   - 16 mNCU provisioned memory
   - OpenCypher and Gremlin support
   - **Cost**: $0.48/hour when RUNNING

4. **Bedrock Model Access** (verification only)
   - Titan Text Embed v2
   - Claude 3.5 Haiku
   - Amazon Nova Lite

### Cost Management

**Pause Neptune when not in use:**

```powershell
.\pause-neptune.ps1 -GraphId "g-abc123..."
```

**Resume Neptune when needed:**

```powershell
.\resume-neptune.ps1 -GraphId "g-abc123..."
```

**Check current status:**

```powershell
aws neptune-graph get-graph --graph-identifier "g-abc123..." --query "status" --output text
```

## Expected Output

After successful execution, you'll receive resource IDs and endpoints to add to your `.env` file:

```
OPENSEARCH_ENDPOINT=https://abc123.us-east-1.aoss.amazonaws.com
OPENSEARCH_COLLECTION_ID=abc123def456
NEPTUNE_GRAPH_ID=g-xyz789...
NEPTUNE_GRAPH_ENDPOINT=g-xyz789.us-east-1.neptune-graph.amazonaws.com
```

## Troubleshooting

### OpenSearch Collection Creation Fails

**Error**: "Encryption policy already exists"

```powershell
# Delete existing policies
aws opensearchserverless delete-security-policy --name guardai-vectors-encryption --type encryption
aws opensearchserverless delete-security-policy --name guardai-vectors-network --type network
aws opensearchserverless delete-access-policy --name guardai-vectors-access --type data

# Retry
.\setup-resources.ps1 -AccountId "876163988113"
```

### Neptune Graph Creation Timeout

The script waits up to 13 minutes. If it times out:

```powershell
# Check status manually
aws neptune-graph get-graph --graph-identifier "g-xyz..." --query "status"

# Wait and check again
# Status progression: CREATING -> AVAILABLE
```

### Bedrock Models Not Accessible

1. Go to AWS Console → Amazon Bedrock → Model access
2. Enable access for:
   - Amazon Titan Text Embeddings v2
   - Anthropic Claude 3.5 Haiku
   - Amazon Nova Lite
3. Wait for approval (usually instant for these models)

### S3 Bucket Name Already Taken

Bucket names are globally unique. If `guardai-documents-bucket` is taken:

```powershell
# Use a unique name with your account ID
.\setup-resources.ps1 `
    -AccountId "876163988113" `
    -BucketName "guardai-docs-876163988113"
```

## Cost Tracking

Monitor your AWS spend:

```powershell
# Get current month's charges (requires billing permissions)
aws ce get-cost-and-usage `
    --time-period Start=2026-03-01,End=2026-03-31 `
    --granularity MONTHLY `
    --metrics BlendedCost `
    --group-by Type=SERVICE
```

## Cleanup (When Done)

**⚠️ WARNING: This deletes all data!**

```powershell
# Delete Neptune graph
aws neptune-graph delete-graph --graph-identifier "g-xyz..." --skip-snapshot

# Delete OpenSearch collection
aws opensearchserverless delete-collection --id "abc123..."

# Empty and delete S3 bucket
aws s3 rm s3://guardai-documents-bucket --recursive
aws s3api delete-bucket --bucket guardai-documents-bucket

# Delete IAM roles (if needed)
aws iam delete-role-policy --role-name GuardAIAppRole --policy-name GuardAIAppPolicy
aws iam delete-role --role-name GuardAIAppRole
```

## Next Steps

After resource provisioning:
1. ✅ Update `.env` with resource IDs/endpoints
2. ✅ Test Redis connection: `redis-cli ping`
3. ✅ Verify config loading: `python -c "from backend.config import settings; print(settings.neptune_graph_id)"`
4. ➡️ Proceed to Phase 3: Document Ingestion Pipeline
