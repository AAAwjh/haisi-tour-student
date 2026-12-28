# One-click launcher for the local development environment on this computer.
# Runtime tools are installed under C:\Users\Public\zhiguo-tour (Node, MySQL, uv).

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Runtime = 'C:\Users\Public\zhiguo-tour'
$NodeDir = Join-Path $Runtime 'node'
$MysqlHome = Join-Path $Runtime 'mysql\mysql-8.4.13.1-winx64'
$MysqlIni = Join-Path $Runtime 'mysql\my.ini'
$BinDir = Join-Path $Runtime 'bin'
$Python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'

$env:PATH = "$BinDir;$NodeDir;$MysqlHome\bin;$ProjectRoot\.venv\Scripts;$env:PATH"

function Test-LocalPort {
    param([int]$Port)
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $task = $client.ConnectAsync('127.0.0.1', $Port)
        if ($task.Wait(400)) {
            return $client.Connected
        }
        return $false
    }
    catch {
        return $false
    }
    finally {
        $client.Close()
    }
}

function Wait-LocalPort {
    param([int]$Port, [int]$Seconds)
    for ($index = 0; $index -lt $Seconds * 2; $index += 1) {
        if (Test-LocalPort $Port) {
            return $true
        }
        Start-Sleep -Milliseconds 500
    }
    return $false
}

if (-not (Test-Path -LiteralPath $Python)) {
    Write-Host "Python environment not found: $Python"
    Write-Host "Open PowerShell in $ProjectRoot and run: uv sync"
    exit 1
}

# Restart-friendly: close previous service windows and release the three dev ports.
# MySQL is left running so the database is never interrupted.
$hadServices = $false
$oldShells = Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" |
    Where-Object { $_.CommandLine -and $_.CommandLine -match 'Zhiguo Tour - (Backend|Admin|Client)' }
foreach ($oldShell in $oldShells) {
    $hadServices = $true
    Stop-Process -Id $oldShell.ProcessId -Force -ErrorAction SilentlyContinue
}
foreach ($port in 5000, 5173, 5174) {
    if (Test-LocalPort $port) {
        $hadServices = $true
        $listeners = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
        foreach ($listener in $listeners) {
            $owner = Get-Process -Id $listener.OwningProcess -ErrorAction SilentlyContinue
            if ($owner -and $owner.ProcessName -in @('node', 'python', 'pythonw')) {
                Stop-Process -Id $owner.Id -Force -ErrorAction SilentlyContinue
            }
        }
    }
}
if ($hadServices) {
    Write-Host 'Restarting services...'
    Start-Sleep -Seconds 2
}

if (-not (Test-LocalPort 3306)) {
    Write-Host 'Starting MySQL...'
    Start-Process -FilePath (Join-Path $MysqlHome 'bin\mysqld.exe') `
        -ArgumentList "--defaults-file=$MysqlIni" -WindowStyle Hidden
    if (-not (Wait-LocalPort 3306 30)) {
        Write-Host 'MySQL failed to start. Check C:\Users\Public\zhiguo-tour\mysql\mysql-error.log'
        exit 1
    }
}

function Open-ServiceWindow {
    param([string]$Title, [string]$Command)
    $script = "`$Host.UI.RawUI.WindowTitle='$Title'; Set-Location -LiteralPath '$ProjectRoot'; $Command"
    Start-Process -FilePath 'powershell.exe' -ArgumentList @(
        '-NoExit', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', $script
    )
}

Write-Host 'Starting backend...'
Open-ServiceWindow 'Zhiguo Tour - Backend' "& '$Python' 'apps\server\run.py'"
Write-Host 'Starting admin...'
Open-ServiceWindow 'Zhiguo Tour - Admin' 'npm run dev:admin'
Write-Host 'Starting client...'
Open-ServiceWindow 'Zhiguo Tour - Client' 'npm run dev:client'

$backendReady = Wait-LocalPort 5000 40
$adminReady = Wait-LocalPort 5173 40
$clientReady = Wait-LocalPort 5174 40

if ($backendReady -and $adminReady -and $clientReady) {
    Write-Host 'All services are ready.'
    if (-not $hadServices) {
        Write-Host 'Opening browser...'
        Start-Process 'http://127.0.0.1:5174/'
        Start-Process 'http://127.0.0.1:5173/'
    }
    else {
        Write-Host 'Services were restarted. Refresh the browser if a page was already open.'
    }
    Write-Host 'User site: http://127.0.0.1:5174'
    Write-Host 'Admin site: http://127.0.0.1:5173'
    Write-Host 'Keep the three PowerShell windows open while using the project.'
    Start-Sleep -Seconds 3
}
else {
    Write-Host 'Some services did not start in time. Read the error in the opened PowerShell windows.'
    exit 1
}
