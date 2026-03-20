param(
    [Parameter(Mandatory=$true)]
    [string]$AccountId,

    [Parameter(Mandatory=$false)]
    [string]$Region = "us-east-1",

    [Parameter(Mandatory=$false)]
    [switch]$DryRun = $false
)

$ErrorActionPreference = "Stop"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "GuardAI v2 IAM Setup" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Account ID: $AccountId" -ForegroundColor Yellow
Write-Host "Region: $Region" -ForegroundColor Yellow
Write-Host "Dry Run: $DryRun" -ForegroundColor Yellow
Write-Host ""

Write-Host "[1/6] Updating trust policy with Account ID..." -ForegroundColor Green
$trustPolicy = Get-Content "guardai-trust-policy.json" -Raw
$trustPolicy = $trustPolicy -replace "ACCOUNT_ID", $AccountId
$trustPolicy | Set-Content "guardai-trust-policy.tmp.json"

if ($DryRun) {
    Write-Host "  [DRY RUN] Would update trust policy" -ForegroundColor Gray
} else {
    Write-Host "  Trust policy updated" -ForegroundColor Green
}

Write-Host "[2/6] Creating GuardAI Application Role..." -ForegroundColor Green
if ($DryRun) {
    Write-Host "  [DRY RUN] Would create role: GuardAIAppRole" -ForegroundColor Gray
} else {
    try {
        aws iam create-role `
            --role-name GuardAIAppRole `
            --assume-role-policy-document file://guardai-trust-policy.tmp.json `
            --description "GuardAI v2 application role for AWS service access" `
            --region $Region | Out-Null
        Write-Host "  Role created: GuardAIAppRole" -ForegroundColor Green
    } catch {
        if ($_.Exception.Message -match "EntityAlreadyExists") {
            Write-Host "  Role already exists: GuardAIAppRole (will update policy)" -ForegroundColor Yellow
        } else {
            throw
        }
    }
}

Write-Host "[3/6] Attaching GuardAI Application Policy..." -ForegroundColor Green
if ($DryRun) {
    Write-Host "  [DRY RUN] Would attach policy: GuardAIAppPolicy" -ForegroundColor Gray
} else {
    aws iam put-role-policy `
        --role-name GuardAIAppRole `
        --policy-name GuardAIAppPolicy `
        --policy-document file://guardai-app-policy.json `
        --region $Region | Out-Null
    Write-Host "  Policy attached: GuardAIAppPolicy" -ForegroundColor Green
}

Write-Host "[4/6] Creating Neptune Analytics Service Role..." -ForegroundColor Green
if ($DryRun) {
    Write-Host "  [DRY RUN] Would create role: NeptuneAnalyticsServiceRole" -ForegroundColor Gray
} else {
    try {
        aws iam create-role `
            --role-name NeptuneAnalyticsServiceRole `
            --assume-role-policy-document file://neptune-trust-policy.json `
            --description "Service role for Neptune Analytics" `
            --region $Region | Out-Null
        Write-Host "  Role created: NeptuneAnalyticsServiceRole" -ForegroundColor Green
    } catch {
        if ($_.Exception.Message -match "EntityAlreadyExists") {
            Write-Host "  Role already exists: NeptuneAnalyticsServiceRole (will update policy)" -ForegroundColor Yellow
        } else {
            throw
        }
    }
}

Write-Host "[5/6] Attaching Neptune Service Policy..." -ForegroundColor Green
if ($DryRun) {
    Write-Host "  [DRY RUN] Would attach policy: NeptuneServicePolicy" -ForegroundColor Gray
} else {
    aws iam put-role-policy `
        --role-name NeptuneAnalyticsServiceRole `
        --policy-name NeptuneServicePolicy `
        --policy-document file://neptune-service-policy.json `
        --region $Region | Out-Null
    Write-Host "  Policy attached: NeptuneServicePolicy" -ForegroundColor Green
}

Write-Host "[6/6] Retrieving Role ARNs..." -ForegroundColor Green
if ($DryRun) {
    Write-Host "  [DRY RUN] Would retrieve role ARNs" -ForegroundColor Gray
} else {
    $appRoleArn = aws iam get-role --role-name GuardAIAppRole --query Role.Arn --output text 2>$null
    $neptuneRoleArn = aws iam get-role --role-name NeptuneAnalyticsServiceRole --query Role.Arn --output text 2>$null

    Write-Host ""
    Write-Host "========================================" -ForegroundColor Cyan
    Write-Host "IAM Setup Complete!" -ForegroundColor Green
    Write-Host "========================================" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "Role ARNs (add to .env file):" -ForegroundColor Yellow
    Write-Host "  GuardAIAppRole:" -ForegroundColor White
    Write-Host "    $appRoleArn" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "  NeptuneAnalyticsServiceRole:" -ForegroundColor White
    Write-Host "    $neptuneRoleArn" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "Update your .env file with:" -ForegroundColor Yellow
    Write-Host "  NEPTUNE_IAM_ROLE_ARN=$neptuneRoleArn" -ForegroundColor Gray
    Write-Host ""
}

if (Test-Path "guardai-trust-policy.tmp.json") {
    Remove-Item "guardai-trust-policy.tmp.json" -Force
}

if (-not $DryRun) {
    Write-Host "Next Steps:" -ForegroundColor Yellow
    Write-Host "  1. Update .env file with Neptune IAM role ARN" -ForegroundColor White
    Write-Host "  2. Proceed to Phase 2: AWS Resource Setup" -ForegroundColor White
    Write-Host "  3. Create S3 bucket, Neptune Analytics graph, OpenSearch collection" -ForegroundColor White
    Write-Host ""
}
