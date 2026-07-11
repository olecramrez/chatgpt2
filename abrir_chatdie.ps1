$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = Join-Path $ProjectDir ".venv\Scripts\python.exe"
$Log = Join-Path $ProjectDir "streamlit.log"
$ErrLog = Join-Path $ProjectDir "streamlit.err.log"
$Port = 8502

Add-Type -AssemblyName System.Windows.Forms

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
            Stop-Process -Id $process.ProcessId -Force
        }
    }
}

if (-not (Test-Path -LiteralPath $Python)) {
    [System.Windows.Forms.MessageBox]::Show(
        "Ambiente .venv nao encontrado. Execute: py -3.14 -m venv .venv",
        "Chatdie-Marcelo"
    ) | Out-Null
    exit 1
}

Stop-ProcessUsingPort -Port $Port
Start-Sleep -Seconds 1

if (-not (Test-LocalPort -Port $Port)) {
    $Arguments = @(
        "-m",
        "streamlit",
        "run",
        "app.py",
        "--server.address",
        "127.0.0.1",
        "--server.port",
        "$Port",
        "--server.headless",
        "false",
        "--server.fileWatcherType",
        "poll",
        "--server.runOnSave",
        "true"
    )

    Start-Process `
        -FilePath $Python `
        -ArgumentList $Arguments `
        -WorkingDirectory $ProjectDir `
        -WindowStyle Hidden `
        -RedirectStandardOutput $Log `
        -RedirectStandardError $ErrLog

    Start-Sleep -Seconds 4
}

Start-Process "http://127.0.0.1:$Port"
