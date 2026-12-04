$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
. (Join-Path $ProjectDir "python_env.ps1")
. (Join-Path $ProjectDir "runtime_portability.ps1")
$Manage = Join-Path $ProjectDir "manage.py"
$PreferredPort = 8000
$MaxPort = 8099

Add-Type -AssemblyName System.Windows.Forms

function Write-Status {
    param([string] $Message)

    if (-not (Test-ChatStartupVerbose)) {
        return
    }

    Write-Host "[Chat CGENE] $Message"
}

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
    Write-Status "Verificando se existe servidor anterior em execucao..."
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
        Write-Status "Nenhum servidor anterior encontrado."
        return
    }

    foreach ($process in $processes) {
        Write-Status "Encerrando servidor anterior (PID $($process.ProcessId))."
        Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue
    }

    if ($processes) {
        Write-Status "Aguardando a liberacao da porta..."
        Start-Sleep -Seconds 1
    }
}

function Wait-LocalPort {
    param(
        [int] $Port,
        [int] $TimeoutSeconds = 30
    )

    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)

    while ((Get-Date) -lt $deadline) {
        if (Test-LocalPort -Port $Port) {
            return $true
        }

        Start-Sleep -Milliseconds 500
    }

    return $false
}

try {
    $Python = Get-ProjectPython -ProjectDir $ProjectDir
}
catch {
    Write-Status $_.Exception.Message
    [System.Windows.Forms.MessageBox]::Show(
        $_.Exception.Message,
        "Chat CGENE"
    ) | Out-Null
    exit 1
}

try {
    Ensure-FrontendAssets -ProjectDir $ProjectDir
}
catch {
    Write-Status $_.Exception.Message
    [System.Windows.Forms.MessageBox]::Show(
        $_.Exception.Message,
        "Chat CGENE"
    ) | Out-Null
    exit 1
}

Write-Status "Usando Python em $Python"
Write-Status "Iniciando o Chat CGENE. Aguarde..."
Stop-ProjectServer
Write-Status "Procurando uma porta livre para o servidor..."
$Port = Get-FreePort
$Log = Join-Path $ProjectDir "django-$Port.log"
$ErrLog = Join-Path $ProjectDir "django-$Port.err.log"

$Arguments = @(
    ('"{0}"' -f $Manage),
    "runserver",
    "127.0.0.1:$Port"
)

Write-Status "Iniciando o servidor Django na porta $Port..."
Start-Process `
    -FilePath $Python `
    -ArgumentList $Arguments `
    -WorkingDirectory $ProjectDir `
    -WindowStyle Hidden `
    -RedirectStandardOutput $Log `
    -RedirectStandardError $ErrLog

Write-Status "Aguardando o servidor responder..."
if (-not (Wait-LocalPort -Port $Port -TimeoutSeconds 30)) {
    Write-Status "Falha ao iniciar o Chat CGENE na porta $Port."
    [System.Windows.Forms.MessageBox]::Show(
        "O Chat CGENE nao iniciou na porta $Port. Veja o arquivo $ErrLog.",
        "Chat CGENE"
    ) | Out-Null
    exit 1
}

Write-Status "Abrindo o navegador em http://127.0.0.1:$Port"
Open-ChatBrowser -Url "http://127.0.0.1:$Port"
Write-Status "Chat CGENE iniciado com sucesso. Use CHAT_CGENE_BROWSER=edge ou CHAT_CGENE_BROWSER=chrome para preferir um navegador."