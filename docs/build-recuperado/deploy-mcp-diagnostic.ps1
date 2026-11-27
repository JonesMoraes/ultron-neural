$ErrorActionPreference = 'Stop'
$stage = $PSScriptRoot
$dist = Join-Path $stage 'release/ULTRON/_internal/frontend/dist'
$bundle = 'index-HTZ7x6qY-compact-controls-vault-mcp.js'
$index = Join-Path $stage 'index.mcp-diagnostic.html'
if (!(Select-String -LiteralPath $index -Pattern $bundle -SimpleMatch -Quiet)) { throw 'Bundle não vinculado no HTML.' }
Copy-Item -LiteralPath (Join-Path $stage $bundle),(Join-Path $stage 'mcp-diagnostic.css') -Destination "$dist/assets"
Copy-Item -LiteralPath $index -Destination "$dist/index.html"
& "$stage/deploy-office.ps1" -ExpectedIndex $index
