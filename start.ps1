# Quick start script for GuardAI v2
# Checks all prerequisites and starts the application

param(
    [switch]$SkipNeptuneCheck = $false
)

$ErrorActionPreference = "Stop"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "GuardAI v2 - Startup Check" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Check 1: Virtual environment
Write-Host "[1/6] Checking virtual environment..." -ForegroundColor Green
if (Test-Path ".venv\Scripts\python.exe") {
    Write-Host "  ✓ Virtual environment found" -ForegroundColor Green
} else {
    Write-Host "  ✗ Virtual environment not found" -ForegroundColor Red
    Write-Host "  Run: python -m venv .venv" -ForegroundColor Yellow
    exit 1
}

# Check 2: Python dependencies
Write-Host "[2/6] Checking Python dependencies..." -ForegroundColor Green
try {
    & .\.venv\Scripts\python.exe -c "import fastapi, streamlit, langchain, boto3" 2>$null
    Write-Host "  ✓ Core dependencies installed" -ForegroundColor Green
} catch {
    Write-Host "  ✗ Missing dependencies" -ForegroundColor Red
    Write-Host "  Run: .\.venv\Scripts\pip install -r requirements.txt" -ForegroundColor Yellow
    exit 1
}

# Check 3: .env file
Write-Host "[3/6] Checking configuration..." -ForegroundColor Green
if (Test-Path ".env") {
    Write-Host "  ✓ .env file found" -ForegroundColor Green
} else {
    Write-Host "  ✗ .env file not found" -ForegroundColor Red
    Write-Host "  Copy .env.template to .env and fill in values" -ForegroundColor Yellow
    exit 1
}

# Check 4: Redis
Write-Host "[4/6] Checking Redis..." -ForegroundColor Green
try {
    $redisCheck = redis-cli ping 2>$null
    if ($redisCheck -eq "PONG") {
        Write-Host "  ✓ Redis is running" -ForegroundColor Green
    } else {
        throw "No PONG"
    }
} catch {
    Write-Host "  ✗ Redis is not running" -ForegroundColor Red
    Write-Host "  Start Redis: redis-server" -ForegroundColor Yellow
    exit 1
}

# Check 5: Neptune Analytics
if (-not $SkipNeptuneCheck) {
    Write-Host "[5/6] Checking Neptune Analytics..." -ForegroundColor Green
    
    # Get graph ID from .env
    $envContent = Get-Content ".env"
    $graphIdLine = $envContent | Where-Object { $_ -match "^NEPTUNE_GRAPH_ID=(.+)$" }
    
    if ($graphIdLine -match "=(.+)$") {
        $graphId = $Matches[1]
        
        try {
            $status = (aws neptune-graph get-graph --graph-identifier $graphId --query "status" --output text 2>$null)
            
            if ($status -eq "AVAILABLE") {
                Write-Host "  ✓ Neptune graph is AVAILABLE" -ForegroundColor Green
            } elseif ($status -eq "STOPPED") {
                Write-Host "  ⚠ Neptune graph is STOPPED" -ForegroundColor Yellow
                Write-Host "  Resume with: cd aws; .\resume-neptune.ps1" -ForegroundColor Gray
                
                $response = Read-Host "  Resume Neptune now? (y/N)"
                if ($response -eq "y") {
                    Write-Host "  Resuming Neptune (this takes 5-10 minutes)..." -ForegroundColor Yellow
                    cd aws
                    .\resume-neptune.ps1
                    cd ..
                } else {
                    Write-Host "  Exiting - Neptune must be running" -ForegroundColor Red
                    exit 1
                }
            } else {
                Write-Host "  ⚠ Neptune status: $status" -ForegroundColor Yellow
            }
        } catch {
            Write-Host "  ✗ Could not check Neptune status" -ForegroundColor Red
            Write-Host "  Make sure AWS CLI is configured" -ForegroundColor Yellow
        }
    }
} else {
    Write-Host "[5/6] Skipping Neptune check..." -ForegroundColor Gray
}

# Check 6: Backend port availability
Write-Host "[6/6] Checking port availability..." -ForegroundColor Green
$backendPort = Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue
$frontendPort = Get-NetTCPConnection -LocalPort 8501 -ErrorAction SilentlyContinue

if ($backendPort) {
    Write-Host "  ⚠ Port 8000 is already in use" -ForegroundColor Yellow
} else {
    Write-Host "  ✓ Port 8000 is available" -ForegroundColor Green
}

if ($frontendPort) {
    Write-Host "  ⚠ Port 8501 is already in use" -ForegroundColor Yellow
} else {
    Write-Host "  ✓ Port 8501 is available" -ForegroundColor Green
}

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "✓ All checks passed!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

Write-Host "Starting services..." -ForegroundColor Yellow
Write-Host ""

# Start backend in new window
Write-Host "Starting FastAPI backend (port 8000)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PWD'; .\.venv\Scripts\python.exe backend\main.py"
Start-Sleep -Seconds 3

# Start MCP server in new window
Write-Host "Starting Neptune MCP server (port 8001)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PWD'; .\.venv\Scripts\python.exe backend\mcp_server.py"
Start-Sleep -Seconds 2

# Start Streamlit frontend in new window
Write-Host "Starting Streamlit frontend (port 8501)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PWD'; .\.venv\Scripts\streamlit.exe run frontend\app.py"
Start-Sleep -Seconds 3

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "GuardAI v2 is starting!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Services:" -ForegroundColor Yellow
Write-Host "  • Backend API:  http://localhost:8000/api/v1/docs" -ForegroundColor White
Write-Host "  • MCP Server:   http://localhost:8001/health" -ForegroundColor White
Write-Host "  • Frontend UI:  http://localhost:8501" -ForegroundColor White
Write-Host ""
Write-Host "The Streamlit UI should open automatically in your browser." -ForegroundColor Cyan
Write-Host "If not, manually open: http://localhost:8501" -ForegroundColor Cyan
Write-Host ""
Write-Host "⚠ REMINDER: When done, pause Neptune to save costs!" -ForegroundColor Red
Write-Host "  cd aws; .\pause-neptune.ps1" -ForegroundColor Gray
Write-Host ""
