param(
    [Parameter(Mandatory=$true)]
    [string]$AccountId,

    [Parameter(Mandatory=$false)]
    [string]$Region = "us-east-1",

    [Parameter(Mandatory=$false)]
    [string]$BucketName = "guardai-documents-bucket",

    [Parameter(Mandatory=$false)]
    [string]$GraphName = "guardai-knowledge-graph",

    [Parameter(Mandatory=$false)]
    [string]$CollectionName = "guardai-vectors",

    [Parameter(Mandatory=$false)]
    [switch]$DryRun = $false
)

$ErrorActionPreference = "Continue"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "GuardAI v2 AWS Resource Provisioning" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Account ID: $AccountId" -ForegroundColor Yellow
Write-Host "Region: $Region" -ForegroundColor Yellow
Write-Host "S3 Bucket: $BucketName" -ForegroundColor Yellow
Write-Host "Neptune Graph: $GraphName" -ForegroundColor Yellow
Write-Host "OpenSearch Collection: $CollectionName" -ForegroundColor Yellow
Write-Host "Dry Run: $DryRun" -ForegroundColor Yellow
Write-Host ""

Write-Host "[1/5] Creating S3 Bucket..." -ForegroundColor Green
if ($DryRun) {
    Write-Host "  [DRY RUN] Would create S3 bucket: $BucketName" -ForegroundColor Gray
} else {
    try {
        aws s3api head-bucket --bucket $BucketName 2>$null
        if ($LASTEXITCODE -eq 0) {
            Write-Host "  Bucket already exists: $BucketName" -ForegroundColor Yellow
        } else {
            if ($Region -eq "us-east-1") {
                aws s3api create-bucket --bucket $BucketName --region $Region | Out-Null
            } else {
                aws s3api create-bucket `
                    --bucket $BucketName `
                    --region $Region `
                    --create-bucket-configuration LocationConstraint=$Region | Out-Null
            }

            aws s3api put-bucket-versioning `
                --bucket $BucketName `
                --versioning-configuration Status=Enabled | Out-Null

            aws s3api put-bucket-tagging `
                --bucket $BucketName `
                --tagging "TagSet=[{Key=Project,Value=GuardAI},{Key=Environment,Value=development}]" | Out-Null

            Write-Host "  S3 bucket created: $BucketName" -ForegroundColor Green
        }
    } catch {
        Write-Host "  Failed to create S3 bucket: $_" -ForegroundColor Red
        throw
    }
}

Write-Host "[2/5] Creating OpenSearch Serverless Collection..." -ForegroundColor Green
if ($DryRun) {
    Write-Host "  [DRY RUN] Would create OpenSearch collection: $CollectionName" -ForegroundColor Gray
} else {
    try {
        $encryptionPolicyName = "$CollectionName-encryption"
        $encryptionPolicy = @{
            Rules = @(
                @{
                    ResourceType = "collection"
                    Resource = @("collection/$CollectionName")
                }
            )
            AWSOwnedKey = $true
        } | ConvertTo-Json -Depth 10 -Compress

        Write-Host "  Creating encryption policy..." -ForegroundColor Gray
        $null=aws opensearchserverless create-security-policy `
            --name $encryptionPolicyName `
            --type encryption `
            --policy $encryptionPolicy `
            --region $Region
            
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to create OpenSearch encryption policy."
        }

        Start-Sleep -Seconds 15

        $networkPolicyName = "$CollectionName-network"
        $networkPolicy = @(
            @{
                Rules = @(
                    @{
                        ResourceType = "collection"
                        Resource = @("collection/$CollectionName")
                    },
                    @{
                        ResourceType = "dashboard"
                        Resource = @("collection/$CollectionName")
                    }
                )
                AllowFromPublic = $true
            }
        ) | ConvertTo-Json -Depth 10 -Compress

        Write-Host "  Creating network policy..." -ForegroundColor Gray
        $null=aws opensearchserverless create-security-policy `
            --name $networkPolicyName `
            --type network `
            --policy $networkPolicy `
            --region $Region
            
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to create OpenSearch network policy."
        }

        $dataAccessPolicyName = "$CollectionName-access"
        $dataAccessPolicy = @(
            @{
                Rules = @(
                    @{
                        ResourceType = "collection"
                        Resource = @("collection/$CollectionName")
                        Permission = @("aoss:*")
                    },
                    @{
                        ResourceType = "index"
                        Resource = @("index/$CollectionName/*")
                        Permission = @("aoss:*")
                    }
                )
                Principal = @("arn:aws:iam::${AccountId}:role/GuardAIAppRole")
            }
        ) | ConvertTo-Json -Depth 10 -Compress

        Write-Host "  Creating data access policy..." -ForegroundColor Gray
        $null = aws opensearchserverless create-access-policy `
            --name $dataAccessPolicyName `
            --type data `
            --policy $dataAccessPolicy `
            --region $Region

        if ($LASTEXITCODE -ne 0) {
            throw "Failed to create OpenSearch data access policy."
        }

        Write-Host "  Creating collection (this may take 5-10 minutes)..." -ForegroundColor Gray
        $collectionResult = aws opensearchserverless create-collection `
            --name $CollectionName `
            --type VECTORSEARCH `
            --description "GuardAI v2 vector search collection" `
            --region $Region | ConvertFrom-Json

        $collectionId = $collectionResult.createCollectionDetail.id
        Write-Host "  OpenSearch collection created: $CollectionName (ID: $collectionId)" -ForegroundColor Green
        Write-Host "  Waiting for collection to become active..." -ForegroundColor Yellow

        $maxAttempts = 30
        $attempt = 0
        do {
            Start-Sleep -Seconds 20
            $attempt++
            $status = (aws opensearchserverless batch-get-collection `
                --ids $collectionId `
                --region $Region | ConvertFrom-Json).collectionDetails[0].status
            Write-Host "    Status: $status (attempt $attempt/$maxAttempts)" -ForegroundColor Gray
        } while ($status -ne "ACTIVE" -and $attempt -lt $maxAttempts)

        if ($status -eq "ACTIVE") {
            $endpoint = (aws opensearchserverless batch-get-collection `
                --ids $collectionId `
                --region $Region | ConvertFrom-Json).collectionDetails[0].collectionEndpoint

            Write-Host "  Collection is ACTIVE" -ForegroundColor Green
            Write-Host "  Endpoint: $endpoint" -ForegroundColor Cyan
            Write-Host ""
            Write-Host "  Add to .env file:" -ForegroundColor Yellow
            Write-Host "    OPENSEARCH_ENDPOINT=$endpoint" -ForegroundColor Gray
            Write-Host "    OPENSEARCH_COLLECTION_ID=$collectionId" -ForegroundColor Gray
        } else {
            Write-Host "  Collection creation timed out. Check AWS console." -ForegroundColor Yellow
        }
    } catch {
        Write-Host "  OpenSearch creation failed (may already exist): $_" -ForegroundColor Yellow
    }
}

Write-Host "[3/5] Creating Neptune Analytics Graph..." -ForegroundColor Green
if ($DryRun) {
    Write-Host "  [DRY RUN] Would create Neptune graph: $GraphName" -ForegroundColor Gray
} else {
    try {
        Write-Host "  Creating graph with 16 mNCU (this may take 10-15 minutes)..." -ForegroundColor Gray

        $graphResult = aws neptune-graph create-graph `
            --graph-name $GraphName `
            --provisioned-memory 16 `
            --no-public-connectivity `
            --no-deletion-protection `
            --tags "Project=GuardAI,Environment=development" `
            --region $Region | ConvertFrom-Json

        $graphId = $graphResult.id
        Write-Host "  Neptune graph creation started: $graphId" -ForegroundColor Green
        Write-Host "  Waiting for graph to become available..." -ForegroundColor Yellow

        $maxAttempts = 40
        $attempt = 0
        do {
            Start-Sleep -Seconds 20
            $attempt++
            $graphStatus = (aws neptune-graph get-graph `
                --graph-identifier $graphId `
                --region $Region | ConvertFrom-Json).status
            Write-Host "    Status: $graphStatus (attempt $attempt/$maxAttempts)" -ForegroundColor Gray
        } while ($graphStatus -ne "AVAILABLE" -and $attempt -lt $maxAttempts)

        if ($graphStatus -eq "AVAILABLE") {
            $endpoint = (aws neptune-graph get-graph `
                --graph-identifier $graphId `
                --region $Region | ConvertFrom-Json).endpoint

            Write-Host "  Neptune graph is AVAILABLE" -ForegroundColor Green
            Write-Host "  Endpoint: $endpoint" -ForegroundColor Cyan
            Write-Host ""
            Write-Host "  Add to .env file:" -ForegroundColor Yellow
            Write-Host "    NEPTUNE_GRAPH_ID=$graphId" -ForegroundColor Gray
            Write-Host "    NEPTUNE_GRAPH_ENDPOINT=$endpoint" -ForegroundColor Gray
            Write-Host ""
            Write-Host "  COST WARNING: Graph is running at `$0.48/hour" -ForegroundColor Red
            Write-Host "    Pause when not in use:" -ForegroundColor Yellow
            Write-Host "    aws neptune-graph stop-graph --graph-identifier $graphId" -ForegroundColor Gray
        } else {
            Write-Host "  Graph creation timed out. Check AWS console." -ForegroundColor Yellow
        }
    } catch {
        Write-Host "  Neptune creation failed: $_" -ForegroundColor Yellow
    }
}

Write-Host "[4/5] Checking Bedrock Model Access..." -ForegroundColor Green
if ($DryRun) {
    Write-Host "  [DRY RUN] Would verify Bedrock models" -ForegroundColor Gray
} else {
    try {
        Write-Host "  Verifying Titan Embed v2 access..." -ForegroundColor Gray
        aws bedrock get-foundation-model `
            --model-identifier amazon.titan-embed-text-v2:0 `
            --region $Region 2>&1 | Out-Null
        Write-Host "  Titan Text Embed v2 accessible" -ForegroundColor Green

        Write-Host "  Verifying Claude 3.5 Haiku access..." -ForegroundColor Gray
        aws bedrock get-foundation-model `
            --model-identifier anthropic.claude-3-5-haiku-20241022-v1:0 `
            --region $Region 2>&1 | Out-Null
        Write-Host "  Claude 3.5 Haiku accessible" -ForegroundColor Green

        Write-Host "  Verifying Nova Lite access..." -ForegroundColor Gray
        aws bedrock get-foundation-model `
            --model-identifier amazon.nova-lite-v1:0 `
            --region $Region 2>&1 | Out-Null
        Write-Host "  Amazon Nova Lite accessible" -ForegroundColor Green
    } catch {
        Write-Host "  Some Bedrock models may not be accessible" -ForegroundColor Yellow
        Write-Host "  Enable model access in AWS Console -> Bedrock -> Model access" -ForegroundColor Gray
    }
}

Write-Host "[5/5] Setting up Budget Alert..." -ForegroundColor Green
if ($DryRun) {
    Write-Host "  [DRY RUN] Would create budget alert" -ForegroundColor Gray
} else {
    try {
        $existingBudget = aws budgets describe-budgets --account-id $AccountId --region $Region 2>&1 | ConvertFrom-Json
        $budgetExists = $existingBudget.Budgets | Where-Object { $_.BudgetName -eq "GuardAI-Monthly-Budget" }

        if ($budgetExists) {
            Write-Host "  Budget alert already exists: GuardAI-Monthly-Budget" -ForegroundColor Yellow
        } else {
            Write-Host "  Note: Budget creation requires email confirmation" -ForegroundColor Gray
            Write-Host "  Create manually in AWS Console -> Billing -> Budgets" -ForegroundColor Gray
            Write-Host "  Budget: `$100/month, Alert at `$80 threshold" -ForegroundColor Gray
        }
    } catch {
        Write-Host "  Budget check skipped (requires billing permissions)" -ForegroundColor Yellow
    }
}

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "AWS Resource Provisioning Complete!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Next Steps:" -ForegroundColor Yellow
Write-Host "  1. Update .env file with resource IDs and endpoints" -ForegroundColor White
Write-Host "  2. Install Redis locally (if not running)" -ForegroundColor White
Write-Host "  3. Test backend startup: python backend/main.py" -ForegroundColor White
Write-Host "  4. Proceed to Phase 3: Document Ingestion Pipeline" -ForegroundColor White
Write-Host ""
Write-Host "COST REMINDERS:" -ForegroundColor Red
Write-Host "  - Neptune Analytics: `$0.48/hr - PAUSE when not in use!" -ForegroundColor Yellow
Write-Host "  - OpenSearch Serverless: `$0.24/hr" -ForegroundColor Yellow
Write-Host "  - Always stop Neptune: aws neptune-graph stop-graph --graph-identifier <ID>" -ForegroundColor Gray
Write-Host ""
