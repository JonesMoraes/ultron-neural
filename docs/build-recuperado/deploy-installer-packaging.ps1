$ErrorActionPreference = 'Stop'
$stage = $PSScriptRoot
$dist = Join-Path $stage 'release/ULTRON/_internal/frontend/dist'
$bundle = 'index-HTZ7x6qY-compact-controls-vault-mcp-startup-installer.js'
$index = Join-Path $stage 'index.packaging.html'
if (!(Select-String -LiteralPath $index -Pattern $bundle -SimpleMatch -Quiet)) { throw 'Bundle não vinculado no HTML.' }
Copy-Item -LiteralPath (Join-Path $stage $bundle) -Destination "$dist/assets"
Copy-Item -LiteralPath $index -Destination "$dist/index.html"
& "$stage/deploy-office.ps1" -ExpectedIndex $index
