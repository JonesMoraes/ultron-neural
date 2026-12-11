#!/usr/bin/env python3
"""Valida o contexto compartilhado Claude Code <-> Codex (equivalente multiplataforma do handoff-check.ps1)."""
import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OBRIGATORIOS = ["AGENTS.md", "CLAUDE.md", "HANDOFF.md", "docs/HANDOFF.md",
                "docs/CHANGELOG_AGENTES.md", "docs/DECISOES.md", "docs/CAPACIDADES.md"]
CAMPOS = ["Data/hora", "Agente", "Branch", "Objetivo da tarefa", "Estado atual", "Arquivos alterados",
          "Comandos rodados", "Decisões e hipóteses", "NÃO funcionou", "Riscos", "PRÓXIMA AÇÃO", "Perguntas em aberto"]
SEGREDOS = [r"AIza[0-9A-Za-z_\-]{30,}", r"sk-[A-Za-z0-9_\-]{20,}", r"ghp_[A-Za-z0-9]{30,}",
            r"github_pat_[A-Za-z0-9_]{30,}", r"xox[baprs]-[A-Za-z0-9\-]{10,}",
            r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
            r"(?i)(password|senha|secret|token|api[_-]?key)\s*[:=]\s*[\"']?[A-Za-z0-9_\-/+]{16,}"]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    erros, avisos = [], []
    for f in OBRIGATORIOS:
        if not (ROOT / f).exists():
            erros.append(f"Arquivo obrigatório ausente: {f}")
    h = ROOT / "docs/HANDOFF.md"
    if h.exists():
        txt = h.read_text(encoding="utf-8")
        erros += [f"HANDOFF sem o campo: {c}" for c in CAMPOS if c not in txt]
        if re.search(r"__NOW__|__DATA__|\bTODO\b|PREENCHER", txt):
            erros.append("HANDOFF tem marcador não preenchido.")
        try:
            t = int(subprocess.check_output(["git", "log", "-1", "--format=%ct"], cwd=ROOT, text=True).strip())
            if h.stat().st_mtime < t:
                avisos.append("HANDOFF é mais antigo que o último commit.")
        except Exception:
            pass
    ctx = [ROOT / f for f in OBRIGATORIOS] + list(ROOT.glob("docs/HANDOFF*.md")) + \
        list(ROOT.glob(".claude/skills/*/SKILL.md")) + list(ROOT.glob(".agents/skills/*/SKILL.md"))
    for p in {c for c in ctx if c.exists()}:
        t = p.read_text(encoding="utf-8", errors="ignore")
        for pat in SEGREDOS:
            if re.search(pat, t):
                erros.append(f"Possível segredo em {p.relative_to(ROOT)}")
                break
    c = ROOT / "CLAUDE.md"
    if c.exists() and c.read_text(encoding="utf-8").splitlines()[:1] != ["@AGENTS.md"]:
        erros.append("CLAUDE.md deve ter @AGENTS.md na primeira linha.")
    for s in ("handoff", "retomar"):
        a, b = ROOT / f".claude/skills/{s}/SKILL.md", ROOT / f".agents/skills/{s}/SKILL.md"
        if a.exists() and b.exists():
            if sha(a) != sha(b):
                erros.append(f"Skill {s} divergente entre .claude e .agents.")
        else:
            erros.append(f"Skill {s} ausente.")
    for a in avisos:
        print("AVISO:", a)
    for e in erros:
        print("ERRO:", e)
    if not erros:
        print("OK: contexto de colaboração válido.")
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
