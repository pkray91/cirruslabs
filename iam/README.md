# IAM Setup for GuardAI v2 - Neptune GraphRAG Chat Agent

This directory contains IAM policies and setup scripts for AWS resource access.

## Overview

The application requires two IAM roles:

1. **GuardAI Application Role** (`GuardAIAppRole`)
   - Used by the FastAPI backend to access AWS services
   - Grants access to Neptune Analytics, OpenSearch Serverless, Bedrock, S3

2. **Neptune Analytics Service Role** (`NeptuneAnalyticsServiceRole`)
   - Used by Neptune Analytics to access VPC and networking resources
   - Required for Neptune graph provisioning

## Files

- `guardai-app-policy.json` - Main application IAM policy
- `guardai-trust-policy.json` - Trust relationship for application role
- `neptune-service-policy.json` - Neptune service IAM policy
- `neptune-trust-policy.json` - Trust relationship for Neptune service role
- `setup-iam.ps1` - PowerShell script to create all IAM resources

## Setup Instructions

### Prerequisites

1. AWS CLI installed and configured with admin credentials
2. PowerShell (Windows) or pwsh (cross-platform)
3. AWS account ID ready

### Step 1: Update Trust Policy with Account ID

Edit `guardai-trust-policy.json` and replace `ACCOUNT_ID` with your AWS account ID:

```json
"AWS": "arn:aws:iam::123456789012:root"
```

### Step 2: Run IAM Setup Script

```powershell
# Navigate to iam directory
cd iam

# Run setup script
.\setup-iam.ps1 -AccountId "123456789012" -Region "us-east-1"
```

Or manually create resources:

```powershell
# Set variables
$ACCOUNT_ID = "123456789012"
$REGION = "us-east-1"

# Create GuardAI Application Role
aws iam create-role `
    --role-name GuardAIAppRole `
    --assume-role-policy-document file://guardai-trust-policy.json `
    --description "GuardAI v2 application role for AWS service access" `
    --region $REGION

# Attach application policy
aws iam put-role-policy `
    --role-name GuardAIAppRole `
    --policy-name GuardAIAppPolicy `
    --policy-document file://guardai-app-policy.json `
    --region $REGION

# Create Neptune Service Role
aws iam create-role `
    --role-name NeptuneAnalyticsServiceRole `
    --assume-role-policy-document file://neptune-trust-policy.json `
    --description "Service role for Neptune Analytics" `
    --region $REGION

# Attach Neptune service policy
aws iam put-role-policy `
    --role-name NeptuneAnalyticsServiceRole `
    --policy-name NeptuneServicePolicy `
    --policy-document file://neptune-service-policy.json `
    --region $REGION
```

### Step 3: Verify Roles Created

```powershell
# List roles
aws iam list-roles --query 'Roles[?contains(RoleName, `GuardAI`) || contains(RoleName, `Neptune`)].RoleName'

# Get role ARNs
aws iam get-role --role-name GuardAIAppRole --query 'Role.Arn' --output text
aws iam get-role --role-name NeptuneAnalyticsServiceRole --query 'Role.Arn' --output text
```

### Step 4: Update .env File

Copy the role ARNs to your `.env` file:

```env
NEPTUNE_IAM_ROLE_ARN=arn:aws:iam::123456789012:role/NeptuneAnalyticsServiceRole
```

## IAM Permissions Breakdown

### GuardAI Application Policy

**Neptune Analytics:**
- Read/Write: Query execution, graph management
- Management: Start/Stop graph (with Environment tag condition)

**OpenSearch Serverless:**
- Collection management: Create, delete, update collections
- Data access: Full read/write to vector index

**Amazon Bedrock:**
- Model invocation: Titan Embed v2, Claude 3.5 Haiku, Nova Lite
- Model info: List and describe available models

**Amazon S3:**
- Read: Get objects from documents bucket
- Write: Put/Delete objects in `documents/` prefix only

**CloudWatch:**
- Logs: Create log groups, streams, put events
- Metrics: Put custom metrics under `GuardAI` namespace

### Neptune Service Policy

**VPC Networking:**
- Network interface management (required for Neptune Analytics)
- Subnet and security group discovery

**IAM:**
- Pass role to Neptune service

## Security Best Practices

1. **Least Privilege**: Policies grant minimum required permissions
2. **Resource Restrictions**: Most actions scoped to specific resources
3. **Condition Keys**: Start/Stop Neptune limited by Environment tag
4. **S3 Prefix Isolation**: Write access limited to `documents/*` prefix
5. **External ID**: Trust policy includes external ID for role assumption

## Cost Implications

⚠️ **IAM resources are free**, but the services they grant access to have costs:
- Neptune Analytics: $0.48/hr (16 mNCU) - **Must pause when idle**
- OpenSearch Serverless: $0.24/hr (1 OCU dev mode)
- Bedrock: Pay per token (Claude 3.5 Haiku cheapest for chat)

## Troubleshooting

### Error: "Role already exists"

If roles already exist, update policies instead:

```powershell
aws iam put-role-policy `
    --role-name GuardAIAppRole `
    --policy-name GuardAIAppPolicy `
    --policy-document file://guardai-app-policy.json
```

### Error: "Access Denied"

Ensure your AWS CLI credentials have admin permissions:

```powershell
# Check current identity
aws sts get-caller-identity

# Verify IAM permissions
aws iam get-user --user-name YOUR_USERNAME
```

### Error: "Malformed policy document"

Validate JSON syntax:

```powershell
# Test JSON validity
Get-Content guardai-app-policy.json | ConvertFrom-Json
```

## Next Steps

After IAM setup is complete:
1. ✅ Verify role ARNs in AWS console
2. ✅ Update `.env` file with Neptune role ARN
3. ➡️ Proceed to **Phase 2: AWS Resource Setup** (S3, Neptune, OpenSearch)
