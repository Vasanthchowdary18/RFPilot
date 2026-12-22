# Run from PowerShell. Keep this terminal open for the API.
param([ValidateRange(1,65535)][int]$MongoPort = 27017)
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    if ($MongoPort -eq 27017) {
        docker compose up -d --wait
    } else {
        docker compose up -d --wait redis
    }
    if ($LASTEXITCODE) { throw "Docker Compose startup failed" }
    if (Get-NetTCPConnection -State Listen -LocalPort 8000 -ErrorAction SilentlyContinue) {
        throw "Port 8000 is already in use. Close the previous API before restarting."
    }
    $previousMongo = $env:MONGODB_URL
    $previousRedis = $env:REDIS_URL
    try {
        # IPv4 loopback may belong to a separate Windows MongoDB service.
        $mongoHost = if ($MongoPort -eq 27017) { '[::1]' } else { '127.0.0.1' }
        $env:MONGODB_URL = "mongodb://${mongoHost}:${MongoPort}/?directConnection=true"
        $env:REDIS_URL = 'redis://127.0.0.1:6379'
        & .\backend\.venv\Scripts\python.exe scripts/create_indexes.py
        if ($LASTEXITCODE) { throw "Local Atlas search initialization failed" }
        & .\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --port 8000
    } finally {
        $env:MONGODB_URL = $previousMongo
        $env:REDIS_URL = $previousRedis
    }
} finally {
    Pop-Location
}
