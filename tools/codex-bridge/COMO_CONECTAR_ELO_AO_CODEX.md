# 🚀 Como Conectar o ULTRON ao seu OpenAI Codex (Guia Oficial Jones Moraes)

O **ULTRON Neural** possui suporte nativo ao **Model Context Protocol (MCP)** oficial. Isso permite conectar o ULTRON diretamente ao **OpenAI Codex CLI** instalado no seu computador.

Com essa conexão, o **ULTRON atua como o seu Comandante / Orquestrador por voz e chat**, e utiliza o **Codex como seu agente de programação e engenharia de software**, enviando instruções de código, solicitando revisões e criando arquivos diretamente no seu ambiente.

---

## 🧠 Como Funciona a Conexão

```
   ┌─────────────────────────────────────────────────────────┐
   │             USUÁRIO (Voz, Chat, Avatar 3D)              │
   └──────────────────────────┬──────────────────────────────┘
                              │ "ULTRON, pede pro Codex criar uma função..."
                              ▼
   ┌─────────────────────────────────────────────────────────┐
   │                       ULTRON NEURAL                        │
   │           (Orquestrador Inteligente / Gemini)           │
   │  Detecta a intenção e chama a ferramenta codex_run_task │
   └──────────────────────────┬──────────────────────────────┘
                              │ Protocolo MCP (Stdio Local)
                              ▼
   ┌─────────────────────────────────────────────────────────┐
   │                 PONTE MCP (Codex Bridge)                │
   │                 (mcp_server.py / Jones Moraes)          │
   └──────────────────────────┬──────────────────────────────┘
                              │ codex exec --skip-git-repo-check
                              ▼
   ┌─────────────────────────────────────────────────────────┐
   │                    OPENAI CODEX CLI                     │
   │           (Agente Autônomo de Código / Terminal)        │
   │         Analisa o projeto, edita e gera o código        │
   └─────────────────────────────────────────────────────────┘
```

---

## 🛠️ Opção 1: Instalação Automática (Recomendada — 1 Clique)

Se você tem a pasta `tools/codex-bridge`, basta abrir o PowerShell ou Prompt de Comando e executar:

```powershell
python install_bridge.py
```

O script automaticamente:
1. Instala o pacote oficial `mcp` via pip (se ainda não estiver instalado).
2. Localiza o executável do seu `codex.exe`.
3. Registra o servidor MCP no arquivo de configurações do ULTRON (`%LOCALAPPDATA%\EloCommercial\config.json`).
4. Realiza o teste de comunicação.

---

## 🤖 Opção 2: Pedir para o seu próprio Codex Instalar

Você pode simplesmente abrir o seu Codex (no terminal ou no app do Codex) e colar a seguinte instrução:

```text
Codex, configure a integração MCP entre o meu ULTRON Neural e você:
1. Instale a biblioteca oficial do MCP executando: pip install mcp
2. No meu arquivo de configurações do ULTRON (%LOCALAPPDATA%\EloCommercial\config.json), adicione no array "mcp_servers" um novo servidor com id "codex", nome "OpenAI Codex CLI", comando "python" e o caminho para o script mcp_server.py da ponte.
3. Teste chamando o codex --version e confirme quando estiver ativo.
```

O Codex executará a configuração e deixará tudo pronto para o ULTRON.

---

## 🎛️ Opção 3: Configuração Manual pelo Painel de Controle do ULTRON

Se você preferir configurar pela interface gráfica:

1. Abra o **ULTRON**.
2. Clique no ícone de engrenagem no canto superior para abrir o **Painel de Controle**.
3. Vá até a aba **MCP**.
4. Clique em **Adicionar Novo MCP**:
   - **ID:** `codex`
   - **Nome:** `OpenAI Codex CLI`
   - **Comando:** `python` (ou o caminho completo do seu `python.exe`)
   - **Argumentos:** Caminho completo do script `mcp_server.py`
5. Marque a caixinha **Habilitado**.
6. Clique em **Salvar Configurações**.

---

## ⚡ Comandos e Ferramentas Disponíveis para o ULTRON

Uma vez conectado, o ULTRON ganha superpoderes de desenvolvedor e pode acionar as seguintes ferramentas:

| Ferramenta MCP | O que faz | Exemplo de comando que você pode falar pro ULTRON |
|---|---|---|
| `codex::codex_status` | Verifica se o Codex está instalado, versão e conexão ativa. | *"ULTRON, o meu Codex está funcionando?"* |
| `codex::codex_run_task` | Envia uma tarefa de programação para o Codex executar. | *"ULTRON, pede pro Codex criar uma API de login em Python"* |
| `codex::codex_review_code` | Pede pro Codex revisar as alterações não commitadas do projeto. | *"ULTRON, pede pro Codex fazer uma revisão de segurança no meu código"* |
| `codex::codex_doctor` | Executa o diagnóstico completo de saúde do Codex CLI. | *"ULTRON, roda um diagnóstico de saúde no meu Codex"* |

---

## 💬 Exemplos de Conversa Real com o ULTRON

- **Você:** *"ULTRON, meu parceiro, verifica se o meu Codex está online."*  
  **ULTRON:** *"Com certeza! Acabei de consultar o Codex CLI aqui na máquina: versão 0.166 ativa, autenticação ChatGPT confirmada e pronto para codar!"*

- **Você:** *"ULTRON, pede pro Codex revisar as últimas mudanças que fiz no repositório."*  
  **ULTRON:** *"Fechou! O Codex analisou o código e apontou duas melhorias de validação de dados. Quer que eu te leia o relatório ou projete na tela?"*

---

**Jones Moraes — Inovação, IA e Alta Performance** 💙
