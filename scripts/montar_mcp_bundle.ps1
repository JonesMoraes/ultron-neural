# Monta mcp-bundle/ (runtimes que o instalador embute): node.exe e cloudflared.exe.
# Uso: .\scripts\montar_mcp_bundle.ps1 [-NodeVersion 22.0.0] [-CloudflaredVersion 2026.1.0] [-Forcar]
# Sem parametros, usa as versoes instaladas nesta maquina. Os conectores npm NAO entram
# aqui: o proprio app os instala sob demanda (mcp_presets.py). Veja docs/operacao/MCP-BUNDLE.md.
param([string]$NodeVersion, [string]$CloudflaredVersion, [switch]$Forcar)

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$root = Split-Path -Parent $PSScriptRoot
$bundle = Join-Path $root 'mcp-bundle'
$work = Join-Path ([IO.Path]::GetTempPath()) ('ultron-bundle-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $work | Out-Null

if (-not $NodeVersion) {
    $NodeVersion = ((& node -v) -replace '^v', '').Trim()
    if (-not $NodeVersion) { throw 'Node nao encontrado no PATH. Informe -NodeVersion.' }
}
if (-not $CloudflaredVersion) {
    $saida = (& cloudflared --version) -join ' '
    if ($saida -match 'version\s+(\d+\.\d+\.\d+)') { $CloudflaredVersion = $Matches[1] }
    else { throw 'cloudflared nao encontrado no PATH. Informe -CloudflaredVersion.' }
}

function Confirmar-Assinatura([string]$arquivo, [string]$esperado) {
    $assinatura = Get-AuthenticodeSignature -LiteralPath $arquivo
    if ($assinatura.Status -ne 'Valid' -or $assinatura.SignerCertificate.Subject -notmatch $esperado) {
        throw "Assinatura invalida em $arquivo (status: $($assinatura.Status))."
    }
}

try {
    # --- Node: baixa o zip oficial, confere o SHA-256 publicado e extrai so o node.exe
    $nodeDestino = Join-Path $bundle 'node\node.exe'
    if ($Forcar -or -not (Test-Path -LiteralPath $nodeDestino)) {
        $base = "https://nodejs.org/dist/v$NodeVersion"
        $zip = Join-Path $work "node-v$NodeVersion-win-x64.zip"
        Invoke-WebRequest -UseBasicParsing -Uri "$base/node-v$NodeVersion-win-x64.zip" -OutFile $zip
        $sums = (Invoke-WebRequest -UseBasicParsing -Uri "$base/SHASUMS256.txt").Content
        $linha = ($sums -split "`n" | Where-Object { $_ -match "node-v$([regex]::Escape($NodeVersion))-win-x64\.zip\s*$" } | Select-Object -First 1)
        if (-not $linha) { throw "SHA-256 do Node $NodeVersion nao encontrado em SHASUMS256.txt." }
        $esperado = ($linha -split '\s+')[0].ToLower()
        if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLower() -ne $esperado) { throw 'SHA-256 do Node nao confere.' }
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $arquivoZip = [IO.Compression.ZipFile]::OpenRead($zip)
        try {
            New-Item -ItemType Directory -Force -Path (Split-Path $nodeDestino) | Out-Null
            foreach ($nome in @('node.exe', 'LICENSE')) {
                $entrada = $arquivoZip.Entries | Where-Object { $_.FullName -eq "node-v$NodeVersion-win-x64/$nome" }
                if ($entrada) {
                    $saida = Join-Path (Split-Path $nodeDestino) $(if ($nome -eq 'LICENSE') { 'LICENSE-node.txt' } else { $nome })
                    [IO.Compression.ZipFileExtensions]::ExtractToFile($entrada, $saida, $true)
                }
            }
        } finally { $arquivoZip.Dispose() }
        Confirmar-Assinatura $nodeDestino 'OpenJS'
    }

    # --- cloudflared: binario oficial da release, conferido pela assinatura Authenticode
    $cfDestino = Join-Path $bundle 'cloudflared\cloudflared.exe'
    if ($Forcar -or -not (Test-Path -LiteralPath $cfDestino)) {
        $url = "https://github.com/cloudflare/cloudflared/releases/download/$CloudflaredVersion/cloudflared-windows-amd64.exe"
        $baixado = Join-Path $work 'cloudflared.exe'
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $baixado
        Confirmar-Assinatura $baixado 'Cloudflare'
        New-Item -ItemType Directory -Force -Path (Split-Path $cfDestino) | Out-Null
        Copy-Item -LiteralPath $baixado -Destination $cfDestino -Force
    }

    # --- registro do que foi montado
    $versoes = @(
        "node $NodeVersion  sha256 $((Get-FileHash -LiteralPath $nodeDestino -Algorithm SHA256).Hash)",
        "cloudflared $CloudflaredVersion  sha256 $((Get-FileHash -LiteralPath $cfDestino -Algorithm SHA256).Hash)"
    )
    Set-Content -LiteralPath (Join-Path $bundle 'VERSOES.txt') -Value $versoes -Encoding UTF8
    Write-Host "mcp-bundle pronto em $bundle"
    $versoes | ForEach-Object { Write-Host "  $_" }
} finally {
    Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue
}
