param([string] $ExpectedIndex)
$ErrorActionPreference = 'Stop'
$stage = (Resolve-Path -LiteralPath $PSScriptRoot).Path
$app = (Resolve-Path -LiteralPath (Split-Path $stage -Parent)).Path
$expected = [IO.Path]::GetFullPath("$env:LOCALAPPDATA/Programs/EloNeural")
if ($app -ne $expected) { throw 'Pasta de destino inesperada.' }
$release = (Resolve-Path -LiteralPath "$stage/release/ULTRON").Path
if (!$release.StartsWith("$stage\", [StringComparison]::OrdinalIgnoreCase)) { throw 'Build fora da pasta esperada.' }
if (Get-Process ULTRON -ErrorAction SilentlyContinue) { throw 'Feche a instância ativa para atualizar o executável.' }
foreach ($name in '_internal','ULTRON.exe') {
    foreach ($root in $app,$release) {
        $target = (Resolve-Path -LiteralPath "$root/$name").Path
        if (!$target.StartsWith("$root\", [StringComparison]::OrdinalIgnoreCase)) { throw 'Caminho de instalação inesperado.' }
    }
}
$assetChecks = @('frontend/dist/index.html','frontend/dist/assets/compact-controls.css','frontend/dist/assets/index-HTZ7x6qY-compact-controls.js')
foreach ($asset in $assetChecks) {
    $expectedAsset = "$app/_internal/$asset"
    if ($ExpectedIndex -and $asset -eq 'frontend/dist/index.html') { $expectedAsset = $ExpectedIndex }
    if ((Get-FileHash -LiteralPath $expectedAsset).Hash -ne (Get-FileHash -LiteralPath "$release/_internal/$asset").Hash) {
        throw "O pacote alterou um recurso de interface: $asset"
    }
}
$newHash = (Get-FileHash -LiteralPath "$release/ULTRON.exe").Hash
$backup = Join-Path $stage ('previous-'+(Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $backup | Out-Null
try {
    foreach ($name in '_internal','ULTRON.exe') {
        Move-Item -LiteralPath "$app/$name" -Destination $backup
        Move-Item -LiteralPath "$release/$name" -Destination $app
    }
    if ((Get-FileHash -LiteralPath "$app/ULTRON.exe").Hash -ne $newHash) { throw 'Hash instalado divergente.' }
} catch {
    foreach ($name in 'ULTRON.exe','_internal') {
        if (Test-Path -LiteralPath "$backup/$name") {
            if (Test-Path -LiteralPath "$app/$name") { Move-Item -LiteralPath "$app/$name" -Destination $release }
            Move-Item -LiteralPath "$backup/$name" -Destination $app
        }
    }
    throw
}
"Executável atualizado. Backup em $backup"
