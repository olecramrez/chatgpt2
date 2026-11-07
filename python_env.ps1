Set-StrictMode -Version Latest

$script:ChatCgeneMinPythonVersion = [Version]"3.12"
$script:ChatCgenePreferredPythonVersions = @("3.14", "3.13", "3.12")
$script:ChatCgeneRequiredModules = @(
    "django",
    "openai",
    "pandas",
    "pymupdf",
    "pytesseract",
    "PIL",
    "docx",
    "pptx",
    "openpyxl",
    "tabulate",
    "tiktoken",
    "markdown",
    "bleach",
    "py7zr",
    "rarfile",
    "requests"
)

function Write-ChatPythonStatus {
    param([string] $Message)

    Write-Host "[Chat CGENE] $Message"
}

function Get-PythonVersionInfo {
    param([string] $PythonPath)

    if (-not $PythonPath) {
        return $null
    }

    try {
        $resolvedPath = [System.IO.Path]::GetFullPath($PythonPath)
    }
    catch {
        $resolvedPath = $PythonPath
    }

    if (-not (Test-Path -LiteralPath $resolvedPath)) {
        return $null
    }

    try {
        $lines = @(& $resolvedPath -c "import sys; print(sys.executable); print(f'{sys.version_info[0]}.{sys.version_info[1]}.{sys.version_info[2]}')" 2>$null)
        if ($LASTEXITCODE -ne 0 -or $lines.Count -lt 2) {
            return $null
        }

        return [pscustomobject]@{
            Path = $lines[0].Trim()
            Version = [Version] $lines[1].Trim()
        }
    }
    catch {
        return $null
    }
}

function Add-PythonCandidate {
    param(
        [hashtable] $Candidates,
        [string] $PythonPath,
        [string] $Source
    )

    $info = Get-PythonVersionInfo -PythonPath $PythonPath
    if (-not $info) {
        return
    }

    $key = $info.Path.ToLowerInvariant()
    if ($Candidates.ContainsKey($key)) {
        return
    }

    $Candidates[$key] = [pscustomobject]@{
        Path = $info.Path
        Version = $info.Version
        Source = $Source
    }
}

function Get-AvailablePythonCandidates {
    param([string] $ProjectDir)

    $candidates = @{}
    $venvPython = Join-Path $ProjectDir ".venv\Scripts\python.exe"

    Add-PythonCandidate -Candidates $candidates -PythonPath $venvPython -Source "ambiente virtual do projeto"

    $pyLauncher = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($pyLauncher) {
        foreach ($preferredVersion in $script:ChatCgenePreferredPythonVersions) {
            try {
                $resolvedPath = @(& $pyLauncher.Source "-$preferredVersion" -c "import sys; print(sys.executable)" 2>$null)[0]
                if ($LASTEXITCODE -eq 0 -and $resolvedPath) {
                    Add-PythonCandidate -Candidates $candidates -PythonPath $resolvedPath.Trim() -Source "py -$preferredVersion"
                }
            }
            catch {
            }
        }
    }

    $pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($pythonCommand) {
        Add-PythonCandidate -Candidates $candidates -PythonPath $pythonCommand.Source -Source "python.exe no PATH"
    }

    $searchPatterns = @(
        "C:\Program Files\Python*\python.exe",
        (Join-Path $env:LocalAppData "Programs\Python\Python*\python.exe")
    )

    foreach ($pattern in $searchPatterns) {
        Get-ChildItem -Path $pattern -File -ErrorAction SilentlyContinue |
            ForEach-Object {
                Add-PythonCandidate -Candidates $candidates -PythonPath $_.FullName -Source "instalacao detectada"
            }
    }

    return @($candidates.Values | Sort-Object -Property @{ Expression = "Version"; Descending = $true }, @{ Expression = "Path"; Descending = $false })
}

function Get-CompatiblePythonCandidates {
    param([string] $ProjectDir)

    return @(Get-AvailablePythonCandidates -ProjectDir $ProjectDir | Where-Object {
            $_.Version -ge $script:ChatCgeneMinPythonVersion
        })
}

function Format-PythonCandidates {
    param([object[]] $Candidates)

    if (-not $Candidates -or $Candidates.Count -eq 0) {
        return "nenhum Python detectado"
    }

    return ($Candidates | ForEach-Object {
            "$($_.Version) [$($_.Source)] -> $($_.Path)"
        }) -join "; "
}

function Get-MissingRequiredModules {
    param([string] $PythonPath)

    $requiredModulesLiteral = ($script:ChatCgeneRequiredModules | ForEach-Object { "'$_'" }) -join ", "
    $pythonCode = "import importlib.util; required=[$requiredModulesLiteral]; missing=[name for name in required if importlib.util.find_spec(name) is None]; print('|'.join(missing))"

    try {
        $missing = @(& $PythonPath -c $pythonCode 2>$null)
        if ($LASTEXITCODE -ne 0) {
            return @($script:ChatCgeneRequiredModules)
        }

        $joined = ($missing -join "").Trim()
        if (-not $joined) {
            return @()
        }

        return @($joined.Split('|') | Where-Object { $_ })
    }
    catch {
        return @($script:ChatCgeneRequiredModules)
    }
}

function Ensure-PipAvailable {
    param([string] $PythonPath)

    & $PythonPath -m pip --version *> $null
    if ($LASTEXITCODE -eq 0) {
        return
    }

    Write-ChatPythonStatus "Instalando pip no ambiente virtual..."
    & $PythonPath -m ensurepip --upgrade | Out-Host
    if ($LASTEXITCODE -ne 0) {
        throw "Falha ao instalar pip no ambiente virtual."
    }
}

function Get-RequirementsHash {
    param([string] $RequirementsFile)

    if (-not (Test-Path -LiteralPath $RequirementsFile)) {
        return ""
    }

    return (Get-FileHash -LiteralPath $RequirementsFile -Algorithm SHA256).Hash
}

function Install-ProjectRequirements {
    param(
        [string] $PythonPath,
        [string] $RequirementsFile,
        [string] $StampFile
    )

    Write-ChatPythonStatus "Instalando dependencias do projeto..."
    & $PythonPath -m pip install --disable-pip-version-check -r $RequirementsFile | Out-Host
    if ($LASTEXITCODE -ne 0) {
        throw "Falha ao instalar as dependencias do projeto."
    }

    Set-Content -LiteralPath $StampFile -Value (Get-RequirementsHash -RequirementsFile $RequirementsFile) -Encoding ASCII
}

function Ensure-ProjectRequirements {
    param(
        [string] $ProjectDir,
        [string] $PythonPath
    )

    $requirementsFile = Join-Path $ProjectDir "requirements.txt"
    $stampFile = Join-Path $ProjectDir ".venv\.requirements.sha256"
    $expectedHash = Get-RequirementsHash -RequirementsFile $requirementsFile
    $installedHash = ""

    if (Test-Path -LiteralPath $stampFile) {
        $installedHash = (Get-Content -LiteralPath $stampFile -Raw).Trim()
    }

    $missingModules = @(Get-MissingRequiredModules -PythonPath $PythonPath)
    $needsInstall = ($expectedHash -ne $installedHash) -or ($missingModules.Count -gt 0)

    if (-not $needsInstall) {
        return
    }

    if ($missingModules.Count -gt 0) {
        Write-ChatPythonStatus "Dependencias ausentes detectadas: $($missingModules -join ', ')"
    }

    Install-ProjectRequirements -PythonPath $PythonPath -RequirementsFile $requirementsFile -StampFile $stampFile

    $remainingMissingModules = @(Get-MissingRequiredModules -PythonPath $PythonPath)
    if ($remainingMissingModules.Count -gt 0) {
        throw "Ainda faltam dependencias apos a instalacao: $($remainingMissingModules -join ', ')"
    }
}

function Move-IncompatibleVirtualEnv {
    param(
        [string] $ProjectDir,
        [Version] $CurrentVersion
    )

    $venvDir = Join-Path $ProjectDir ".venv"
    $backupDir = Join-Path $ProjectDir (".venv-incompativel-{0}" -f (Get-Date -Format "yyyyMMdd-HHmmss"))

    Write-ChatPythonStatus "O ambiente virtual atual usa Python $CurrentVersion. Movendo para $([System.IO.Path]::GetFileName($backupDir)) antes de recriar."
    Move-Item -LiteralPath $venvDir -Destination $backupDir
}

function Get-ProjectPython {
    param([string] $ProjectDir)

    $venvDir = Join-Path $ProjectDir ".venv"
    $venvPython = Join-Path $venvDir "Scripts\python.exe"
    $venvInfo = Get-PythonVersionInfo -PythonPath $venvPython

    if ($venvInfo -and $venvInfo.Version -lt $script:ChatCgeneMinPythonVersion) {
        Move-IncompatibleVirtualEnv -ProjectDir $ProjectDir -CurrentVersion $venvInfo.Version
        $venvInfo = $null
    }

    if (-not $venvInfo) {
        $compatibleCandidates = @(Get-CompatiblePythonCandidates -ProjectDir $ProjectDir)
        if (-not $compatibleCandidates -or $compatibleCandidates.Count -eq 0) {
            $detectedCandidates = @(Get-AvailablePythonCandidates -ProjectDir $ProjectDir)
            $detectedMessage = Format-PythonCandidates -Candidates $detectedCandidates
            throw "Nenhum Python compativel foi encontrado. O Chat CGENE precisa do Python 3.12 ou superior. Detectado: $detectedMessage"
        }

        $selectedCandidate = $compatibleCandidates[0]
        Write-ChatPythonStatus "Criando o ambiente virtual com Python $($selectedCandidate.Version) via $($selectedCandidate.Source)."
        & $selectedCandidate.Path -m venv $venvDir | Out-Host
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $venvPython)) {
            throw "Falha ao criar o ambiente virtual em .venv usando $($selectedCandidate.Path)."
        }

        $venvInfo = Get-PythonVersionInfo -PythonPath $venvPython
        if (-not $venvInfo) {
            throw "Falha ao validar o Python do ambiente virtual recem-criado."
        }
    }

    Ensure-PipAvailable -PythonPath $venvPython
    Ensure-ProjectRequirements -ProjectDir $ProjectDir -PythonPath $venvPython

    return $venvPython
}
