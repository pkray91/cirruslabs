# Pause Neptune Analytics Graph to Stop Billing
# Saves ~$0.48/hour when not in use

param(
    [Parameter(Mandatory=$false)]
    [string]$GraphId,
    
    [Parameter(Mandatory=$false)]
    [string]$Region = "us-east-1"
)

$ErrorActionPreference = "Stop"

# Try to get GraphId from .env if not provided
if (-not $GraphId) {
    if (Test-Path "../.env") {
        $envContent = Get-Content "../.env"
        $graphIdLine = $envContent | Where-Object { $_ -match "^NEPTUNE_GRAPH_ID=(.+)$" }
        if ($graphIdLine -match "=(.+)$") {
            $GraphId = $Matches[1]
            Write-Host "Using Neptune Graph ID from .env: $GraphId" -ForegroundColor Cyan
        }
    }
    
    if (-not $GraphId) {
        Write-Host "Error: GraphId not provided and not found in .env" -ForegroundColor Red
        Write-Host "Usage: .\pause-neptune.ps1 -GraphId 'g-abc123...'" -ForegroundColor Yellow
        exit 1
    }
}

Write-Host "Pausing Neptune Analytics Graph..." -ForegroundColor Yellow
Write-Host "Graph ID: $GraphId" -ForegroundColor Cyan
Write-Host "Region: $Region" -ForegroundColor Cyan
Write-Host ""

try {
    # Check current status
    $status = (aws neptune-graph get-graph `
        --graph-identifier $GraphId `
        --region $Region `
        --query "status" `
        --output text)
    
    Write-Host "Current status: $status" -ForegroundColor Gray
    
    if ($status -eq "AVAILABLE") {
        # Stop the graph
        aws neptune-graph stop-graph `
            --graph-identifier $GraphId `
            --region $Region | Out-Null
        
        Write-Host "✓ Stop command sent successfully" -ForegroundColor Green
        Write-Host "⏳ Graph is transitioning to STOPPED state..." -ForegroundColor Yellow
        Write-Host ""
        Write-Host "This may take 5-10 minutes. Current status:" -ForegroundColor Gray
        
        # Monitor status for 2 minutes
        $maxAttempts = 6
        $attempt = 0
        do {
            Start-Sleep -Seconds 20
            $attempt++
            $currentStatus = (aws neptune-graph get-graph `
                --graph-identifier $GraphId `
                --region $Region `
                --query "status" `
                --output text)
            Write-Host "  Status: $currentStatus (check $attempt/$maxAttempts)" -ForegroundColor Gray
        } while ($currentStatus -ne "STOPPED" -and $attempt -lt $maxAttempts)
        
        if ($currentStatus -eq "STOPPED") {
            Write-Host ""
            Write-Host "✓ Neptune graph successfully paused!" -ForegroundColor Green
            Write-Host "💰 Billing stopped - saving `$0.48/hour" -ForegroundColor Green
        } else {
            Write-Host ""
            Write-Host "⏳ Graph is still stopping. Check status later with:" -ForegroundColor Yellow
            Write-Host "  aws neptune-graph get-graph --graph-identifier $GraphId --query status" -ForegroundColor Gray
        }
    }
    elseif ($status -eq "STOPPED") {
        Write-Host "ℹ Graph is already paused" -ForegroundColor Cyan
    }
    else {
        Write-Host "⚠ Cannot pause graph in current state: $status" -ForegroundColor Yellow
    }
}
catch {
    Write-Host "✗ Failed to pause Neptune graph: $_" -ForegroundColor Red
    exit 1
}
