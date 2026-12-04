param(
    [string] $OpenBrowserUrl = "",
    [int] $DelaySeconds = 0
)

Set-StrictMode -Version Latest

function Test-ChatStartupVerbose {
    $envItem = Get-Item Env:CHAT_CGENE_VERBOSE_STARTUP -ErrorAction SilentlyContinue
    if (-not $envItem) {
        return $false
    }

    $value = ("{0}" -f $envItem.Value).Trim().ToLowerInvariant()
    return @("1", "true", "yes", "on") -contains $value
}

function Write-ChatRuntimeStatus {
    param([string] $Message)

    if (-not (Test-ChatStartupVerbose)) {
        return
    }

    Write-Host "[Chat CGENE] $Message"
}

function Get-BrowserPreference {
    $supported = @("auto", "edge", "chrome", "default")
    $envItem = Get-Item Env:CHAT_CGENE_BROWSER -ErrorAction SilentlyContinue
    $preference = if ($envItem) { ("{0}" -f $envItem.Value).Trim().ToLowerInvariant() } else { "" }

    if (-not $preference) {
        return "auto"
    }

    if ($supported -contains $preference) {
        return $preference
    }

    return "auto"
}

function Find-BrowserExecutable {
    param([string] $Preference = "auto")

    $programFilesX86 = [Environment]::GetEnvironmentVariable("ProgramFiles(x86)")
    $browsers = @(
        [pscustomobject]@{
            Name = "edge"
            DisplayName = "Microsoft Edge"
            Commands = @("msedge.exe")
            Paths = @(
                "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
                "$programFilesX86\Microsoft\Edge\Application\msedge.exe",
                "$env:LocalAppData\Microsoft\Edge\Application\msedge.exe"
            )
        },
        [pscustomobject]@{
            Name = "chrome"
            DisplayName = "Google Chrome"
            Commands = @("chrome.exe")
            Paths = @(
                "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
                "$programFilesX86\Google\Chrome\Application\chrome.exe",
                "$env:LocalAppData\Google\Chrome\Application\chrome.exe"
            )
        }
    )

    $orderedBrowsers = switch ($Preference) {
        "edge" { @($browsers | Where-Object { $_.Name -eq "edge" }) + @($browsers | Where-Object { $_.Name -ne "edge" }) }
        "chrome" { @($browsers | Where-Object { $_.Name -eq "chrome" }) + @($browsers | Where-Object { $_.Name -ne "chrome" }) }
        default { $browsers }
    }

    foreach ($browser in $orderedBrowsers) {
        foreach ($commandName in $browser.Commands) {
            $command = Get-Command $commandName -ErrorAction SilentlyContinue
            if ($command -and $command.Source) {
                return [pscustomobject]@{
                    Name = $browser.Name
                    DisplayName = $browser.DisplayName
                    Path = $command.Source
                }
            }
        }

        foreach ($candidatePath in $browser.Paths) {
            if ($candidatePath -and (Test-Path -LiteralPath $candidatePath)) {
                return [pscustomobject]@{
                    Name = $browser.Name
                    DisplayName = $browser.DisplayName
                    Path = $candidatePath
                }
            }
        }
    }

    return $null
}

function Open-ChatBrowser {
    param([string] $Url)

    if (-not $Url) {
        return
    }

    $preference = Get-BrowserPreference
    if ($preference -eq "default") {
        Start-Process $Url
        return
    }

    $browser = Find-BrowserExecutable -Preference $preference
    if ($browser) {
        Write-ChatRuntimeStatus "Abrindo em $($browser.DisplayName)."
        Start-Process -FilePath $browser.Path -ArgumentList $Url
        return
    }

    Write-ChatRuntimeStatus "Nenhum Edge/Chrome encontrado. Abrindo no navegador padrao do Windows."
    Start-Process $Url
}

function Get-NpmCommand {
    $candidates = @("npm.cmd", "npm.exe")
    foreach ($candidate in $candidates) {
        $command = Get-Command $candidate -ErrorAction SilentlyContinue
        if ($command -and $command.Source) {
            return $command.Source
        }
    }

    return $null
}

function Get-FrontendManifestPath {
    param([string] $ProjectDir)

    return Join-Path $ProjectDir "static\frontend\.vite\manifest.json"
}

function Get-FrontendSourceNewestTimestamp {
    param([string] $ProjectDir)

    $paths = @(
        (Join-Path $ProjectDir "frontend"),
        (Join-Path $ProjectDir "package.json"),
        (Join-Path $ProjectDir "vite.config.js")
    ) | Where-Object { Test-Path -LiteralPath $_ }

    $latest = $null
    foreach ($path in $paths) {
        $items = @(Get-ChildItem -LiteralPath $path -Recurse -File -ErrorAction SilentlyContinue)
        if (-not $items -and (Test-Path -LiteralPath $path -PathType Leaf)) {
            $items = @(Get-Item -LiteralPath $path)
        }

        foreach ($item in $items) {
            if (-not $latest -or $item.LastWriteTimeUtc -gt $latest) {
                $latest = $item.LastWriteTimeUtc
            }
        }
    }

    if (-not $latest) {
        return [datetime]::MinValue
    }

    return $latest
}

function Test-FrontendBuildAvailable {
    param([string] $ProjectDir)

    $manifestPath = Get-FrontendManifestPath -ProjectDir $ProjectDir
    if (-not (Test-Path -LiteralPath $manifestPath)) {
        return $false
    }

    try {
        $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    }
    catch {
        return $false
    }

    $entry = $manifest.'index.html'
    if (-not $entry) {
        return $false
    }

    $entryFile = $entry.file
    if (-not $entryFile) {
        return $false
    }

    $entryPath = Join-Path $ProjectDir (Join-Path 'static\frontend' $entryFile)
    if (-not (Test-Path -LiteralPath $entryPath)) {
        return $false
    }

    return $true
}

function Invoke-FrontendBuild {
    param([string] $ProjectDir)

    $npmCommand = Get-NpmCommand
    if (-not $npmCommand) {
        throw "Node/npm nao encontrado para gerar os assets do frontend."
    }

    Write-ChatRuntimeStatus "Gerando assets do frontend com npm run build..."
    Push-Location -LiteralPath $ProjectDir
    try {
        & $npmCommand run build | Out-Host
        if ($LASTEXITCODE -ne 0) {
            throw "Falha ao executar npm run build."
        }
    }
    finally {
        Pop-Location
    }
}

function Ensure-FrontendAssets {
    param([string] $ProjectDir)

    if (-not $ProjectDir) {
        throw "ProjectDir obrigatorio para verificar assets do frontend."
    }

    $devServerItem = Get-Item Env:FRONTEND_DEV_SERVER_URL -ErrorAction SilentlyContinue
    $devServerUrl = if ($devServerItem) { ("{0}" -f $devServerItem.Value).Trim() } else { "" }
    if ($devServerUrl) {
        Write-ChatRuntimeStatus "FRONTEND_DEV_SERVER_URL configurado. Usando frontend servido externamente."
        return
    }

    $buildAvailable = Test-FrontendBuildAvailable -ProjectDir $ProjectDir
    $manifestPath = Get-FrontendManifestPath -ProjectDir $ProjectDir
    $npmCommand = Get-NpmCommand
    $sourceLatest = Get-FrontendSourceNewestTimestamp -ProjectDir $ProjectDir
    $manifestTimestamp = if (Test-Path -LiteralPath $manifestPath) { (Get-Item -LiteralPath $manifestPath).LastWriteTimeUtc } else { [datetime]::MinValue }
    $needsBuild = (-not $buildAvailable) -or ($sourceLatest -gt $manifestTimestamp)

    if ($needsBuild -and $npmCommand) {
        Invoke-FrontendBuild -ProjectDir $ProjectDir
        $buildAvailable = Test-FrontendBuildAvailable -ProjectDir $ProjectDir
    }

    if (-not $buildAvailable) {
        if ($npmCommand) {
            throw "Os assets do frontend nao puderam ser gerados."
        }

        throw "Os assets do frontend nao estao disponiveis e o Node/npm nao foi encontrado. Gere o build uma vez e distribua a pasta static\\frontend."
    }

    if ($needsBuild -and -not $npmCommand) {
        Write-ChatRuntimeStatus "Usando assets frontend ja empacotados porque nao ha Node/npm nesta maquina."
        Write-ChatRuntimeStatus "AVISO: o source do frontend esta mais novo que o build empacotado; a interface rodara em modo de compatibilidade legada e as ilhas React novas nao estarao ativas."
        return
    }

    if ($npmCommand -and $sourceLatest -le $manifestTimestamp) {
        Write-ChatRuntimeStatus "Assets do frontend ja estao atualizados."
        return
    }

    Write-ChatRuntimeStatus "Assets do frontend prontos para uso."
}

if ($OpenBrowserUrl) {
    if ($DelaySeconds -gt 0) {
        Start-Sleep -Seconds $DelaySeconds
    }

    Open-ChatBrowser -Url $OpenBrowserUrl
}
