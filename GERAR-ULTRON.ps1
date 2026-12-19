param([switch]$Instalador, [switch]$ExigirMcpBundle)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$python = Join-Path $root '.venv/Scripts/python.exe'
$buildDir = Join-Path $root 'build'
$distDir = Join-Path $root 'dist'
$release = Join-Path $distDir 'ULTRON'
if (!(Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Crie o ambiente .venv e instale as dependências de build descritas em docs/operacao/RECUPERACAO.md.'
}
Push-Location -LiteralPath $root
try {
    & npm.cmd --prefix frontend run build
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao preparar a interface recuperada.' }

    & $python -m PyInstaller --noconfirm --workpath $buildDir --distpath $distDir ultron.spec
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao empacotar ULTRON.exe.' }

    foreach ($folder in @('mcp-bundle', 'skills', 'packaging')) {
        $source = Join-Path $root $folder
        if (Test-Path -LiteralPath $source -PathType Container) {
            Copy-Item -LiteralPath $source -Destination $release -Recurse -Force
        } elseif ($folder -eq 'mcp-bundle') {
            $aviso = 'mcp-bundle/ não encontrado: o pacote sairá SEM os conectores MCP embutidos (Node, cloudflared, register_mcps.py). A pasta é ignorada pelo Git; rode scripts/montar_mcp_bundle.ps1 e veja docs/operacao/MCP-BUNDLE.md.'
            if ($ExigirMcpBundle) { throw $aviso }
            Write-Warning $aviso
        }
    }
    foreach ($file in @('ultron.ico', 'LEIA-ME_PRIMEIROS_PASSOS.txt', 'MANUAL_DO_USUARIO_ULTRON.pdf', 'voz_teste.mp3', 'welcome.mp3')) {
        $sourceFile = Join-Path $root $file
        if (Test-Path -LiteralPath $sourceFile -PathType Leaf) {
            Copy-Item -LiteralPath $sourceFile -Destination $release -Force
        } elseif ($file -notin @('voz_teste.mp3', 'welcome.mp3')) {
            throw "Arquivo obrigatório para o pacote não encontrado: $file"
        }
    }

    if ($Instalador) {
        $compiler = & $python -c 'from installer_packaging import locate_compiler as c; p = c(); p and print(p)'
        if ($LASTEXITCODE -ne 0 -or !$compiler) { throw 'Inno Setup (ISCC.exe) não encontrado.' }
        $compilerArgs = @()
        if ($env:ULTRON_APP_VERSION) {
            $compilerArgs += "/DAppVersion=$env:ULTRON_APP_VERSION"
        }
        $installerOutput = Join-Path $release 'instaladores'
        New-Item -ItemType Directory -Path $installerOutput -Force | Out-Null
        $compilerArgs += "/O$installerOutput"
        $compilerArgs += (Join-Path $release 'packaging/ultron.iss')
        & $compiler @compilerArgs
        if ($LASTEXITCODE -ne 0) { throw 'Falha ao gerar o instalador.' }
    }
} finally {
    Pop-Location
}
