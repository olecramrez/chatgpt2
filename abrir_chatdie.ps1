$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = Join-Path $ProjectDir ".venv\Scripts\python.exe"
$Log = Join-Path $ProjectDir "streamlit.log"
$ErrLog = Join-Path $ProjectDir "streamlit.err.log"
$Port = 8501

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

if (-not (Test-Path -LiteralPath $Python)) {
    [System.Windows.Forms.MessageBox]::Show(
        "Ambiente .venv nao encontrado. Execute: py -3.14 -m venv .venv",
        "Chat DIE"
    ) | Out-Null
    exit 1
}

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
