$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = Join-Path $ProjectDir ".venv\Scripts\python.exe"
$Manage = Join-Path $ProjectDir "manage.py"
$PreferredPort = 8000
$MaxPort = 8099

function Test-LocalPort {
    param([int] $Port)

    $client = New-Object System.Net.Sockets.TcpClient

    try {
        $result = $client.BeginConnect("127.0.0.1", $Port, $null, $null)
        $connected = $result.AsyncWaitHandle.WaitOne(500, $false)

        if ($connected) {
            $client.EndConnect($result)
        }

        return $connected
    }
    catch {
        return $false
    }
    finally {
        $client.Close()
    }
}

function Get-FreePort {
    for ($candidate = $PreferredPort; $candidate -le $MaxPort; $candidate++) {
        if (-not (Test-LocalPort -Port $candidate)) {
            return $candidate
        }
    }

    throw "Nao ha porta livre entre $PreferredPort e $MaxPort."
}

function Stop-ProjectServer {
    $escapedProjectDir = [regex]::Escape($ProjectDir)

    $processes = Get-CimInstance Win32_Process `
        -Filter "Name LIKE 'python%'" `
        -ErrorAction SilentlyContinue |
        Where-Object {
            $_.CommandLine -match $escapedProjectDir -and
            $_.CommandLine -match "manage\.py" -and
            $_.CommandLine -match "runserver"
        }

    foreach ($process in $processes) {
        Write-Host "Encerrando servidor Django antigo do Chat CGENE (PID $($process.ProcessId))."
        Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue
    }

    if ($processes) {
        Start-Sleep -Seconds 1
    }
}

if (-not (Test-Path -LiteralPath $Python)) {
    Write-Error "Nenhum Python executavel foi encontrado em .venv. Recrie o ambiente virtual do projeto."
    exit 1
}

Set-Location -LiteralPath $ProjectDir
Stop-ProjectServer
$Port = Get-FreePort

Write-Host "Chat CGENE em modo desenvolvimento"
Write-Host "URL: http://127.0.0.1:$Port"
Write-Host "Mantenha esta janela aberta para ver logs, erros e recarregamentos."
Write-Host ""

Start-Process `
    -FilePath "powershell.exe" `
    -ArgumentList @(
        "-NoProfile",
        "-WindowStyle",
        "Hidden",
        "-Command",
        "Start-Sleep -Seconds 3; Start-Process 'http://127.0.0.1:$Port'"
    ) `
    -WindowStyle Hidden

& $Python $Manage runserver "127.0.0.1:$Port"