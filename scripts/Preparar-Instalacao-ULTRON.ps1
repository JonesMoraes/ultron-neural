param([switch] $Preview)

$ErrorActionPreference = 'Stop'
$project = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$localData = (Resolve-Path -LiteralPath $env:LOCALAPPDATA).Path
$programs = Join-Path $localData 'Programs'
$appDirectories = @('UltronNeural', 'EloNeural') | ForEach-Object { Join-Path $programs $_ }
$profile = Join-Path $localData 'EloCommercial\app_profile'
$uninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{D8E5F921-9988-4F8A-A4E2-8BCDE1234567}_is1'

function Assert-DirectPath([string] $Path) {
    for ($current = $Path; $current; $current = Split-Path -Parent $current) {
        $item = Get-Item -LiteralPath $current -Force -ErrorAction SilentlyContinue
        if ($item -and ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Caminho redirecionado: $current"
        }
    }
}

$dirs = @{}
foreach ($path in $appDirectories) {
    if ($project -eq $path -or $project.StartsWith("$path\", [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Extraia ou clone o projeto fora da pasta da versao instalada antes de continuar.'
    }
    Assert-DirectPath $path
    if (Test-Path -LiteralPath $path -PathType Container) { $dirs[$path] = $true }
}

$uninstallers = @{}
foreach ($root in @('HKCU:', 'HKLM:')) {
    foreach ($key in @($uninstallKey, ($uninstallKey -replace '^Software\\', 'Software\WOW6432Node\'))) {
        $entry = Get-ItemProperty -LiteralPath "$root\$key" -ErrorAction SilentlyContinue
        if (!$entry) { continue }
        if ($entry.UninstallString -notmatch '^\s*(?:"([^"]+)"|([^"]+?\.exe))(?:\s|$)') {
            throw 'Registro de desinstalacao do ULTRON invalido.'
        }
        $exe = [IO.Path]::GetFullPath([Environment]::ExpandEnvironmentVariables(($Matches[1] + $Matches[2]).Trim()))
        $directory = Split-Path -Parent $exe
        if ((Split-Path -Leaf $exe) -notmatch '^unins\d+\.exe$' -or
            $project -eq $directory -or $project.StartsWith("$directory\", [StringComparison]::OrdinalIgnoreCase)) {
            throw "Desinstalador do ULTRON em local inesperado: $exe"
        }
        Assert-DirectPath $exe
        if (Test-Path -LiteralPath $exe -PathType Leaf) {
            $uninstallers[$exe] = $true
        } elseif ($directory -notin $appDirectories) {
            throw "Desinstalador ausente: $exe"
        }
    }
}

foreach ($path in $dirs.Keys) {
    if (!(Test-Path -LiteralPath (Join-Path $path 'ULTRON.exe') -PathType Leaf) -and
        !(Test-Path -LiteralPath (Join-Path $path 'Elo.exe') -PathType Leaf)) { continue }
    $uninstaller = Get-ChildItem -LiteralPath $path -File -Filter 'unins*.exe' |
        Where-Object Name -Match '^unins\d+\.exe$' | Sort-Object Name -Descending | Select-Object -First 1
    if ($uninstaller -and !@($uninstallers.Keys | Where-Object { (Split-Path -Parent $_) -eq $path }).Count) {
        Assert-DirectPath $uninstaller.FullName
        $uninstallers[$uninstaller.FullName] = $true
    }
}

$generated = @(
    '.venv', '__pycache__', '.pytest_cache', 'frontend\node_modules',
    'frontend\dist', 'tools\browser-agent\node_modules'
)
foreach ($relative in $generated) {
    $path = Join-Path $project $relative
    Assert-DirectPath $path
    if (Test-Path -LiteralPath $path) { Write-Output "Limpeza do projeto: $path" }
}
foreach ($path in $uninstallers.Keys) { Write-Output "Desinstalador: $path" }
foreach ($path in $dirs.Keys) { Write-Output "Pasta da versao anterior: $path" }
if ($Preview) { return }

$registeredRoots = @($uninstallers.Keys | ForEach-Object { Split-Path -Parent $_ })
$projectPython = '^"?' + [regex]::Escape("$project\.venv\Scripts\") + 'pythonw?\.exe(?:"|\s)'
foreach ($process in Get-CimInstance -ClassName Win32_Process) {
    $installed = $process.ExecutablePath -and (
        @($appDirectories | Where-Object {
            $process.ExecutablePath.StartsWith("$_\", [StringComparison]::OrdinalIgnoreCase)
        }).Count -or (
            $process.Name -in @('ULTRON.exe', 'Elo.exe') -and
            (Split-Path -Parent $process.ExecutablePath) -in $registeredRoots
        )
    )
    $source = $process.CommandLine -match $projectPython -and
        $process.CommandLine -match '(?i)(?:elo_desktop_app|web_gemini_server|ws_server)\.py(?:"|\s|$)'
    $browser = $process.Name -in @('msedge.exe', 'chrome.exe', 'brave.exe') -and
        $process.CommandLine -match ('--user-data-dir="?'+ [regex]::Escape($profile) + '(?:"|\s|$)')
    if ($installed -or $source -or $browser) {
        $running = Get-Process -Id $process.ProcessId -ErrorAction SilentlyContinue
        if ($running) {
            Stop-Process -InputObject $running -Force
            if (!$running.WaitForExit(5000)) { throw "Processo ainda em execucao: $($process.Name)" }
        }
    }
}

foreach ($exe in $uninstallers.Keys) {
    if (!(Test-Path -LiteralPath $exe -PathType Leaf)) { continue }
    $result = Start-Process -FilePath $exe -ArgumentList '/SILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -WindowStyle Hidden -Wait -PassThru
    if ($result.ExitCode -ne 0) { throw "Falha na desinstalacao ($($result.ExitCode)): $exe" }
}

# Residues can include MCP pairing data. Move the old package out of Programs.
$backup = Join-Path $localData ('ULTRON-install-backup-' + [guid]::NewGuid().ToString('N'))
foreach ($path in $dirs.Keys) {
    if (!(Test-Path -LiteralPath $path -PathType Container)) { continue }
    Assert-DirectPath $path
    if (!(Test-Path -LiteralPath $backup)) { New-Item -ItemType Directory -Path $backup | Out-Null }
    Move-Item -LiteralPath $path -Destination $backup
    Write-Output "Sobras da versao anterior movidas para: $backup"
}

foreach ($relative in $generated) {
    $path = Join-Path $project $relative
    if (!(Test-Path -LiteralPath $path)) { continue }
    Assert-DirectPath $path
    # Rename in the same parent before removing so a failed deletion cannot leave a half-usable dependency directory.
    $retired = "$path.ultron-retired-$([guid]::NewGuid().ToString('N'))"
    Move-Item -LiteralPath $path -Destination $retired
    # Directory.Delete removes nested reparse points without traversing their targets.
    [IO.Directory]::Delete($retired, $true)
}
