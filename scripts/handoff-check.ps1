<#
.SYNOPSIS
  Valida o contexto compartilhado entre Claude Code e Codex.
.DESCRIPTION
  Checa: arquivos obrigatórios, campos do HANDOFF, HANDOFF atualizado após o último commit,
  ausência de segredos nos arquivos de contexto, CLAUDE.md começando com @AGENTS.md,
  e cópias das skills sincronizadas.
  Com -Lembrete: modo hook (sempre sai com 0 e emite um aviso JSON para o usuário se faltar registro).
#>
param([switch]$Lembrete)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$erros = New-Object System.Collections.Generic.List[string]
$avisos = New-Object System.Collections.Generic.List[string]

$arquivos = 'AGENTS.md','CLAUDE.md','HANDOFF.md','docs/HANDOFF.md','docs/CHANGELOG_AGENTES.md','docs/DECISOES.md','docs/CAPACIDADES.md'
foreach ($f in $arquivos) { if (-not (Test-Path $f)) { $erros.Add("Arquivo obrigatório ausente: $f") } }

if (Test-Path 'docs/HANDOFF.md') {
  $h = Get-Content 'docs/HANDOFF.md' -Raw -Encoding UTF8
  $valores = @{}
  foreach ($c in 'Data/hora','Agente','Dono da tarefa agora','Branch / commit') {
    $m = [regex]::Match($h, '(?m)^- \*\*' + [regex]::Escape($c) + ':\*\*[ \t]*([^\r\n]*)\r?$')
    $valores[$c] = $m.Groups[1].Value.Trim()
    if (-not $valores[$c]) { $erros.Add("HANDOFF sem valor no campo: $c") }
  }
  $campos = 'Objetivo da tarefa','Estado atual','Arquivos alterados','Comandos rodados','Decisões e hipóteses','NÃO funcionou','Riscos','PRÓXIMA AÇÃO','Perguntas em aberto'
  foreach ($c in $campos) {
    $m = [regex]::Match($h, '(?m)^## [^\r\n]*' + [regex]::Escape($c) + '[^\r\n]*\r?\n([\s\S]*?)(?=^## |\z)')
    if (-not $m.Success -or -not $m.Groups[1].Value.Trim([char[]]" `t`r`n-*_``")) { $erros.Add("HANDOFF sem conteúdo no campo: $c") }
  }
  $data = [datetime]::MinValue
  $dataValida = [datetime]::TryParseExact($valores['Data/hora'], 'yyyy-MM-dd HH:mm', [cultureinfo]::InvariantCulture, [Globalization.DateTimeStyles]::None, [ref]$data)
  if (-not $dataValida) { $erros.Add('HANDOFF Data/hora inválida; use AAAA-MM-DD HH:MM (hora local).') }
  if ($h -cmatch '__NOW__|__DATA__|\bTODO\b|PREENCHER') { $erros.Add('HANDOFF tem marcador não preenchido (__NOW__, TODO ou PREENCHER).') }

  $ultimoCommit = (git log -1 --format=%ct 2>$null)
  if ($ultimoCommit) {
    $tCommit = [DateTimeOffset]::FromUnixTimeSeconds([int64]$ultimoCommit).LocalDateTime
    $tCommit = $tCommit.AddSeconds(-$tCommit.Second).AddTicks(-($tCommit.Ticks % [TimeSpan]::TicksPerSecond))
    if ($dataValida -and $data -lt $tCommit) { $avisos.Add("HANDOFF ($data) é mais antigo que o último commit ($tCommit).") }
  }
}

# Segredos nos arquivos de contexto
$padroes = 'AIza[0-9A-Za-z_\-]{30,}','sk-[A-Za-z0-9_\-]{20,}','ghp_[A-Za-z0-9]{30,}','github_pat_[A-Za-z0-9_]{30,}','xox[baprs]-[A-Za-z0-9\-]{10,}','-----BEGIN [A-Z ]*PRIVATE KEY-----','(?i)(password|senha|secret|token|api[_-]?key)\s*[:=]\s*["'']?[A-Za-z0-9_\-/+]{16,}'
$contexto = @('AGENTS.md','CLAUDE.md','HANDOFF.md') + (Get-ChildItem docs -Filter 'HANDOFF*.md' -ErrorAction SilentlyContinue | ForEach-Object { "docs/$($_.Name)" }) + 'docs/CHANGELOG_AGENTES.md','docs/DECISOES.md','docs/CAPACIDADES.md' + (Get-ChildItem '.claude/skills','.agents/skills' -Recurse -Filter SKILL.md -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
foreach ($f in ($contexto | Select-Object -Unique)) {
  if (Test-Path $f) {
    $t = Get-Content $f -Raw -Encoding UTF8
    foreach ($p in $padroes) { if ($t -match $p) { $erros.Add("Possível segredo em $f (padrão $p)") } }
  }
}

# CLAUDE.md deve importar AGENTS.md
if (Test-Path 'CLAUDE.md') {
  $primeira = (Get-Content 'CLAUDE.md' -TotalCount 1 -Encoding UTF8).Trim()
  if ($primeira -ne '@AGENTS.md') { $erros.Add('CLAUDE.md deve ter @AGENTS.md na primeira linha.') }
}

# Skills sincronizadas
foreach ($s in 'handoff','retomar') {
  $a = ".claude/skills/$s/SKILL.md"; $b = ".agents/skills/$s/SKILL.md"
  if ((Test-Path $a) -and (Test-Path $b)) {
    if ((Get-FileHash $a).Hash -ne (Get-FileHash $b).Hash) { $erros.Add("Skill $s divergente entre .claude e .agents (rode scripts/sync-agents.ps1).") }
  } else { $erros.Add("Skill $s ausente em .claude ou .agents.") }
}

# Tamanho do AGENTS.md (Codex limita ~32 KiB)
if ((Test-Path 'AGENTS.md') -and ((Get-Item 'AGENTS.md').Length -gt 30000)) { $erros.Add('AGENTS.md próximo/acima de 32 KiB.') }

if ($Lembrete) {
  # JSON is consumed as UTF-8 even on systems using an OEM console code page.
  [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
  if ($erros.Count -gt 0 -or $avisos.Count -gt 0) {
    @{ systemMessage = (@($erros) + @($avisos) -join '; ') } | ConvertTo-Json -Compress
    exit 0
  }
  $mudancas = git status --porcelain 2>$null | Where-Object { $_ -notmatch 'docs/(HANDOFF|CHANGELOG_AGENTES|DECISOES)' -and $_ -notmatch '\.agent-backup' }
  if ($mudancas -and (Test-Path 'docs/HANDOFF.md')) {
    $recente = $mudancas | ForEach-Object { $p = ($_ -replace '^...','').Trim('"'); if (Test-Path $p -PathType Leaf) { (Get-Item $p).LastWriteTime } } | Sort-Object -Descending | Select-Object -First 1
    if ($recente -and $recente -gt (Get-Item 'docs/HANDOFF.md').LastWriteTime) {
      $msg = 'Há mudanças mais novas que docs/HANDOFF.md. Rode a skill handoff antes de encerrar.'
      @{ systemMessage = $msg } | ConvertTo-Json -Compress
    }
  }
  exit 0
}

$avisos | ForEach-Object { Write-Host "AVISO: $_" -ForegroundColor Yellow }
if ($erros.Count -gt 0) { $erros | ForEach-Object { Write-Host "ERRO: $_" -ForegroundColor Red }; exit 1 }
Write-Host 'OK: contexto de colaboração válido.' -ForegroundColor Green
exit 0
