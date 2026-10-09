$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path

Add-Type -AssemblyName System.Windows.Forms

function Write-Status {
    param([string] $Message)

    Write-Host "[Chat CGENE] $Message"
}

function Stop-ProjectServer {
    Write-Status "Verificando se existe servidor do Chat CGENE em execucao..."
    $escapedProjectDir = [regex]::Escape($ProjectDir)

    $processes = @(
        Get-CimInstance Win32_Process `
            -Filter "Name LIKE 'python%'" `
            -ErrorAction SilentlyContinue |
            Where-Object {
                $_.CommandLine -match $escapedProjectDir -and
                $_.CommandLine -match "manage\.py" -and
                $_.CommandLine -match "runserver"
            }
    )

    if (-not $processes) {
        Write-Status "Nenhum servidor em execucao foi encontrado."
        return $false
    }

    foreach ($process in $processes) {
        Write-Status "Encerrando servidor Django (PID $($process.ProcessId)). Aguarde..."
        Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue
    }

    Write-Status "Aguardando a finalizacao do processo..."
    Start-Sleep -Seconds 1
    return $true
}

Write-Status "Iniciando o encerramento do Chat CGENE. Aguarde..."
$stopped = Stop-ProjectServer

if ($stopped) {
    Write-Status "Chat CGENE encerrado com sucesso."
    [System.Windows.Forms.MessageBox]::Show(
        "O servidor do Chat CGENE foi encerrado com sucesso.",
        "Chat CGENE"
    ) | Out-Null
    exit 0
}

Write-Status "Nao havia servidor do Chat CGENE em execucao."
[System.Windows.Forms.MessageBox]::Show(
    "Nao havia servidor do Chat CGENE em execucao.",
    "Chat CGENE"
) | Out-Null
exit 0
