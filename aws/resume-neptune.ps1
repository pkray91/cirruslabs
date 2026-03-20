# Resume Neptune Analytics Graph
# Restarts billing at ~$0.48/hour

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
        Write-Host "Usage: .\resume-neptune.ps1 -GraphId 'g-abc123...'" -ForegroundColor Yellow
        exit 1
    }
}

Write-Host "Resuming Neptune Analytics Graph..." -ForegroundColor Yellow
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
    
    if ($status -eq "STOPPED") {
        # Start the graph
        aws neptune-graph start-graph `
            --graph-identifier $GraphId `
            --region $Region | Out-Null
        
        Write-Host "✓ Start command sent successfully" -ForegroundColor Green
        Write-Host "⏳ Graph is transitioning to AVAILABLE state..." -ForegroundColor Yellow
        Write-Host ""
        Write-Host "⚠ BILLING RESUMED at `$0.48/hour" -ForegroundColor Red
        Write-Host ""
        Write-Host "This may take 5-10 minutes. Current status:" -ForegroundColor Gray
        
        # Monitor status for 5 minutes
        $maxAttempts = 15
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
        } while ($currentStatus -ne "AVAILABLE" -and $attempt -lt $maxAttempts)
        
        if ($currentStatus -eq "AVAILABLE") {
            $endpoint = (aws neptune-graph get-graph `
                --graph-identifier $GraphId `
                --region $Region `
                --query "endpoint" `
                --output text)
            
            Write-Host ""
            Write-Host "✓ Neptune graph is now AVAILABLE!" -ForegroundColor Green
            Write-Host "Endpoint: $endpoint" -ForegroundColor Cyan
            Write-Host ""
            Write-Host "Remember to pause when done:" -ForegroundColor Yellow
            Write-Host "  .\pause-neptune.ps1" -ForegroundColor Gray
        } else {
            Write-Host ""
            Write-Host "⏳ Graph is still starting. Check status later with:" -ForegroundColor Yellow
            Write-Host "  aws neptune-graph get-graph --graph-identifier $GraphId --query status" -ForegroundColor Gray
        }
    }
    elseif ($status -eq "AVAILABLE") {
        Write-Host "ℹ Graph is already running" -ForegroundColor Cyan
        Write-Host "💰 Currently billing at `$0.48/hour" -ForegroundColor Yellow
    }
    else {
        Write-Host "⚠ Cannot resume graph in current state: $status" -ForegroundColor Yellow
    }
}
catch {
    Write-Host "✗ Failed to resume Neptune graph: $_" -ForegroundColor Red
    exit 1
}
