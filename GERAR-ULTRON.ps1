param([switch]$Instalador)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$python = Join-Path $root '.venv/Scripts/python.exe'
$buildDir = Join-Path $root 'build'
$distDir = Join-Path $root 'dist'
$release = Join-Path $distDir 'ULTRON'
if (!(Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Crie o ambiente .venv e instale as dependências de build descritas em docs/RECUPERACAO.md.'
}
Push-Location -LiteralPath $root
try {
    & npm.cmd --prefix frontend run build
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao preparar a interface recuperada.' }

    & $python -m PyInstaller --noconfirm --workpath $buildDir --distpath $distDir ultron.spec
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao empacotar ULTRON.exe.' }

    foreach ($folder in @('mcp-bundle', 'skills', 'packaging')) {
        Copy-Item -LiteralPath (Join-Path $root $folder) -Destination $release -Recurse -Force
    }
    foreach ($file in @('ultron.ico', 'LEIA-ME_PRIMEIROS_PASSOS.txt', 'MANUAL_DO_USUARIO_ULTRON.pdf', 'voz_teste.mp3', 'welcome.mp3')) {
        Copy-Item -LiteralPath (Join-Path $root $file) -Destination $release -Force
    }

    if ($Instalador) {
        $compiler = & $python -c 'from installer_packaging import locate_compiler; print(locate_compiler() or "")'
        if ($LASTEXITCODE -ne 0 -or !$compiler) { throw 'Inno Setup (ISCC.exe) não encontrado.' }
        & $compiler (Join-Path $release 'packaging/ultron.iss')
        if ($LASTEXITCODE -ne 0) { throw 'Falha ao gerar o instalador.' }
    }
} finally {
    Pop-Location
}
