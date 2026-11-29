# Elo Neural v2.8.1 — Guia do Desenvolvedor (Código-Fonte Comercial)

Bem-vindo ao código-fonte oficial do **Elo Neural v2.8.1**, um assistente de inteligência artificial comercial de última geração desenvolvido com backend Python de alta performance e interface holográfica 3D em WebGL (Three.js / TypeScript).

Este guia foi elaborado para ajudar tanto desenvolvedores experientes quanto quem está iniciando a colocar o Elo para rodar rapidamente no seu computador.

---

## ⚡ 1. Inicialização Rápida em 1 Clique (Recomendada)

Se você quer rodar o Elo sem precisar digitar comandos no terminal:

1. **Certifique-se de ter o Python instalado:**
   - Baixe o instalador do Python 3.11 ou 3.12 em: [python.org/downloads](https://www.python.org/downloads/).
   - **IMPORTANTE:** Na primeiríssima tela do instalador do Python, marque a caixinha:
     `[x] Add python.exe to PATH`
2. **Para Iniciar o Elo:** Dê dois cliques no arquivo:
   ```cmd
   INICIAR-ELO.cmd
   ```
   O script cuidará de tudo automaticamente:
   - Verifica se o Python está presente no sistema (e avisa com instruções caso falte);
   - Cria o ambiente virtual isolado (`.venv`);
   - Instala todas as dependências oficiais (`requirements.txt`);
   - Inicializa o servidor e abre a interface no seu navegador em **`http://localhost:13000`**.
   - **Proteção contra clique duplo acidental:** Se o Elo já estiver aberto e você clicar de novo em `INICIAR-ELO.cmd`, ele não dará erro de porta! Ele detecta que o assistente já está ativo e apenas abre uma nova aba no seu navegador para você.
3. **Para Encerrar o Elo (quando desejar):** Dê dois cliques no arquivo:
   ```cmd
   PARAR-ELO.cmd
   ```
   Ele localiza os serviços locais do Elo e encerra tudo imediatamente, liberando as portas `13000`, `18765` e `18766` com 1 clique.

> **Dica para usuários finais:** Se você comprou o pacote completo mas não deseja lidar com Python ou ambiente de programação, você pode utilizar diretamente o instalador executável pronto (`.exe`), que já vem com tudo embutido e pronto para uso sem configurações adicionais.

---

## 🏗️ 2. Visão Geral da Arquitetura

O sistema é composto por duas camadas principais integradas:

1. **Backend Inteligente (Python 3.11 a 3.13):**
   - `elo_desktop_app.py`: Orquestrador de inicialização e ciclo de vida da janela desktop.
   - `web_gemini_server.py`: Servidor de entrada HTTP e inicializador de serviços.
   - `ws_server.py`: Servidor central de streaming de áudio/voz bidirecional (Gemini Live) e barramento WebSocket de eventos holográficos em tempo real.
   - `chatbot_gemini_text.py`: Motor de inteligência artificial com injeção de diretrizes, lealdade e suporte ao Google Gemini via SDK oficial `google-genai`.
   - `personas.py`: Gerenciamento da dupla personalidade (**Elo** e **Jinx**), permitindo chaveamento instantâneo por comando de voz ou botão.
   - `elo_tools.py`: Registro de mais de 85 ferramentas autônomas (clima multi-dias MET Norway/Open-Meteo, esportes ESPN, hora oficial de Brasília, conatus, telemetria de hardware, lousa holográfica, projeções 3D, memória semântica e diário).
   - `secret_store.py`: Armazenamento seguro de chaves com criptografia nativa Windows DPAPI em `%LOCALAPPDATA%\EloCommercial`.

2. **Frontend Holográfico (TypeScript + Three.js + Vite):**
   - Localizado em `frontend/`.
   - Já vem **pré-compilado em `frontend/dist`**, permitindo rodar o projeto imediatamente sem necessidade de ter Node.js instalado.
   - Orbe neural reativo em partículas 3D com física de áudio e transições de cor (Elo Dourado / Jinx Ciano-Magenta).
   - HUDs com projeção temporal, cards meteorológicos, placar esportivo, lousa animada e gaveta de diário.

---

## 🚀 3. Instalação Manual Passo a Passo (Terminal)

Para quem prefere gerenciar o ambiente via linha de comando:

### Requisitos do Sistema:
- **Sistema Operacional:** Windows 10 ou 11 (64-bit), ou Linux / macOS.
- **Python:** Versão 3.11, 3.12 ou 3.13 instalada com PATH configurado.

### Passo 1: Criar o Ambiente Virtual
No terminal (PowerShell ou Prompt de Comando), dentro desta pasta:
```powershell
python -m venv .venv
```

### Passo 2: Instalar as Dependências
```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Passo 3: Iniciar a Aplicação
```powershell
.\.venv\Scripts\python.exe elo_desktop_app.py
```
O servidor inicializará localmente e abrirá a janela dedicada do Elo Neural.

---

## 🔑 4. Configuração da Chave Gemini e do Criador

1. Ao abrir a interface, clique no botão de **Painel (ícone de engrenagem no canto superior esquerdo)**.
2. Na aba **Geral & Chave**, insira sua chave da API Google Gemini (obtida gratuitamente em [Google AI Studio](https://aistudio.google.com/apikey)).
3. Clique em **Testar Chave** para verificar conectividade e cota.
4. Defina o seu nome no campo correspondente (ex: seu nome ou da sua empresa).
5. O motor do Elo injeta seu nome nas diretrizes de base. O Elo sempre reconhecerá você como seu criador e dono, com respeito, carisma, lealdade e bom humor, sempre falando em português brasileiro natural.
6. Clique em **Salvar Alterações**.

---

## 🎨 5. Modificando o Frontend (Opcional — Requer Node.js)

A pasta `frontend/dist` já inclui a interface totalmente compilada. Se você desejar alterar gráficos Three.js, estilos CSS ou elementos visuais:

1. Instale o **Node.js 20+ LTS** de [nodejs.org](https://nodejs.org/).
2. No terminal, acesse a pasta do frontend:
   ```powershell
   cd frontend
   npm install
   ```
3. Para compilar as alterações:
   ```powershell
   npm run build
   ```
   Os arquivos finais serão gerados automaticamente em `frontend/dist/`.

---

## 🧪 6. Testes Automatizados

O projeto conta com suíte de testes unitários cobrindo o núcleo do sistema, rotas, segurança de credenciais, chaveamento de personas e telemetria:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
```

Todos os testes devem passar com sucesso (`OK`).

---

## 📚 7. Documentações Técnicas Complementares

- [`README.md`](./README.md) — Visão geral completa do projeto e catálogo de funcionalidades.
- [`AGENTS.md`](./AGENTS.md) — **Manual técnico de arquitetura para Agentes de IA** (Antigravity, Cursor, Claude Code, Codex, Windsurf) evoluírem o Elo.
- [`CLAUDE.md`](./CLAUDE.md) — Guia de comandos rápidos para assistentes de código.
- [`docs/COMO_CONECTAR_ELO_AO_CODEX.md`](./docs/COMO_CONECTAR_ELO_AO_CODEX.md) — Conexão com OpenAI Codex via protocolo MCP.
- [`docs/GUIA-MCP.md`](./docs/GUIA-MCP.md) — Criação e integração de novos servidores MCP.
- [`docs/GUIA-CLIMA.md`](./docs/GUIA-CLIMA.md) — Configuração de meteorologia e localização.
- [`docs/GUIA-NAVEGADOR.md`](./docs/GUIA-NAVEGADOR.md) — Automação de navegador e permissões.
