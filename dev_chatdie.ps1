$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = Join-Path $ProjectDir ".venv\Scripts\python.exe"
$Port = 8502

function Stop-ProcessUsingPort {
    param([int] $Port)

    $connections = Get-NetTCPConnection `
        -LocalPort $Port `
        -State Listen `
        -ErrorAction SilentlyContinue

    foreach ($connection in $connections) {
        $process = Get-CimInstance Win32_Process `
            -Filter "ProcessId = $($connection.OwningProcess)" `
            -ErrorAction SilentlyContinue

        if (
            $process -and
            $process.Name -like "python*" -and
            $process.CommandLine -match "streamlit"
        ) {
            Write-Host "Encerrando Streamlit antigo na porta $Port (PID $($process.ProcessId))."
            Stop-Process -Id $process.ProcessId -Force
        }
    }
}

if (-not (Test-Path -LiteralPath $Python)) {
    Write-Error "Ambiente .venv nao encontrado. Execute: py -3.14 -m venv .venv"
    exit 1
}

Set-Location -LiteralPath $ProjectDir
Stop-ProcessUsingPort -Port $Port
Start-Sleep -Seconds 1

Write-Host "Chatdie em modo desenvolvimento"
Write-Host "URL: http://127.0.0.1:$Port"
Write-Host "Mantenha esta janela aberta para ver logs, erros e recarregamentos."
Write-Host ""

& $Python -m streamlit run app.py `
    --server.address 127.0.0.1 `
    --server.port $Port `
    --server.headless false `
    --server.fileWatcherType poll `
    --server.runOnSave true
