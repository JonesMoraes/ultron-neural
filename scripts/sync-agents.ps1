<#
.SYNOPSIS
  Mantém sincronizado o que não pode divergir entre Claude Code e Codex.
.DESCRIPTION
  - Skills: .claude/skills/<nome> é a origem; copia para .agents/skills/<nome>.
  - CLAUDE.md: confere que começa com @AGENTS.md.
  Use -Check para só verificar (sai com 1 se houver divergência).
#>
param([switch]$Check)

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$diverge = $false

foreach ($s in 'handoff','retomar') {
  $a = ".claude/skills/$s/SKILL.md"; $b = ".agents/skills/$s/SKILL.md"
  $igual = (Test-Path $a) -and (Test-Path $b) -and ((Get-FileHash $a).Hash -eq (Get-FileHash $b).Hash)
  if (-not $igual) {
    $diverge = $true
    if ($Check) { Write-Host "DIVERGE: skill $s" -ForegroundColor Yellow }
    else {
      New-Item -ItemType Directory -Force (Split-Path $b) | Out-Null
      Copy-Item $a $b -Force
      Write-Host "Sincronizado: $s (.claude -> .agents)" -ForegroundColor Green
    }
  }
}

$primeira = (Get-Content 'CLAUDE.md' -TotalCount 1 -Encoding UTF8).Trim()
if ($primeira -ne '@AGENTS.md') { $diverge = $true; Write-Host 'CLAUDE.md deve começar com @AGENTS.md (corrija manualmente).' -ForegroundColor Red }

if ($Check -and $diverge) { exit 1 }
if (-not $diverge) { Write-Host 'Tudo sincronizado.' -ForegroundColor Green }
exit 0
