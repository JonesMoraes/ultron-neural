# Elo Neural v2.8.1 (Elo & Maya) — Código-Fonte Oficial

Bem-vindo ao código-fonte oficial do **Elo Neural v2.8.1**, um ecossistema de inteligência artificial multimodal em tempo real com interface holográfica 3D em WebGL (Three.js), voz bidirecional de baixa latência (**Google Gemini 3.8 Live**), visão computacional (câmera e tela), memória contínua, dupla persona (**Elo** e **Maya**) e mais de **85 ferramentas integradas**.

Este repositório foi estruturado e documentado para que **você ou qualquer Inteligência Artificial de programação** (Cursor, Claude Code, Antigravity, Windsurf, GitHub Copilot, Codex) consiga instalar, executar, personalizar e criar novas habilidades para o Elo em poucos minutos.

> **Para Começar Rápido:** Consulte o guia passo a passo em [`COMO_USAR_CODIGO_FONTE.md`](./COMO_USAR_CODIGO_FONTE.md).  
> **Para IAs de Programação:** Leia também o arquivo [`AGENTS.md`](./AGENTS.md) (e [`CLAUDE.md`](./CLAUDE.md)) na raiz deste projeto. Ele contém o mapa técnico completo de arquitetura, portas, contratos WebSocket e receitas prontas de código para evoluir o Elo sem quebrar nada.

---

## 1. Tudo o que o Elo Já Faz (Funcionalidades Inclusas)

### Voz, Personalidade e Cérebro Multimodal
- **Conversa por Voz em Tempo Real (`gemini-3.8-live` via WebSocket `v1beta`):** Conversa fluida com interrupção natural (barge-in), entonação emocional e resposta imediata.
- **Dupla Persona Independente (`Elo` & `Maya`):**
  - **Elo:** Identidade solar dourada, voz padrão *Enceladus*, diretrizes em [`ELO_SOUL.md`](./ELO_SOUL.md).
  - **Maya:** Identidade ciano/magenta, voz padrão *Kore*, memória e diário próprios, diretrizes em [`MAYA_SOUL.md`](./MAYA_SOUL.md).
  - Alternância instantânea e calibrada por comando de voz (*"chamar a Maya"*, *"mudar para a Maya"*, *"voltar para o Elo"*, *"chamar o Elo"*) ou pelo botão dedicado no topo da interface.
- **30 Vozes Neurais Oficiais:** Catálogo completo em [`voices.json`](./voices.json) com busca e filtro por estilo no Painel de Controle.
- **Diagnóstico Inteligente de Chave API e Cota:** Validação real da chave Google Gemini no Painel (`test_api_key`), diferenciando chave inválida, falta de internet e limite de cota (*rate limit* `429` / `RESOURCE_EXHAUSTED`) com mensagens claras na tela.

### Motor Gráfico 3D Holográfico (Three.js / WebGL)
- **Orbe Neural Reativo à Voz ([`frontend/src/orb.ts`](./frontend/src/orb.ts)):** Milhares de partículas 3D que reagem em tempo real à frequência da voz do usuário e do agente, com pausa automática quando a janela está minimizada e liberação limpa de GPU/WebAudio ao fechar.
- **Morfagem Facial 3D (`toggle_face_morph` / `reset_orb_to_normal`):** O orbe se transforma na escultura holográfica 3D do rosto do Elo ou da Maya e retorna ao formato esférico sob comando.
- **Sistema Solar e Corpos Celestes 3D (`project_celestial_body`):** Projeção interativa do Sol, Terra, Lua, Marte, Júpiter, Saturno (com anéis) e outros astros em partículas 3D.
- **Catálogo de Projeções 3D (`project_visualization` / `get_projection_catalog`):** Formas tridimensionais e visualizações de dados definidas em [`projection_catalog.json`](./projection_catalog.json).

### Visão Multimodal (Câmera e Tela)
- **Visão pela Webcam (`toggle_camera_vision`):** O Elo enxerga o que você mostra na câmera em tempo real.
- **Visão da Tela (`toggle_screen_vision`):** O Elo acompanha a tela do seu computador para ajudar em estudos, programação, planilhas ou suporte técnico.

### HUDs Holográficos Interativos
1. **Lousa Didática Holográfica (`project_blackboard` / `close_blackboard`):** Quadro negro com escrita manuscrita animada para explicar matérias, matemática, código, resumos e fluxogramas passo a passo.
2. **Player Musical Holográfico & Buscador de Pastas (`play_music`, `load_music_folder`, `control_music`):**
   - Já inclui a música favorita do Elo (clássico tema do Homem de Ferro: `AC DC - Highway to Hell.mp3` na pasta [`musicas/`](./musicas)).
   - Quando você pede uma música que não está na pasta padrão, o Elo abre o **Buscador Holográfico de Pastas de Música** (com botão para abrir o seletor nativo de pastas do Windows/Linux ou digitar o caminho) e indexa seus arquivos `.mp3`, `.wav`, `.flac`, `.ogg` e `.m4a`.
   - Controles completos de play, pausa, próxima faixa, faixa anterior, repetir, volume e atalho/controle direto para Spotify (`play_spotify`, com controle universal de mídia do sistema sem exigir conta Premium).
3. **Diário Pessoal em Markdown (`record_diary_entry`, `search_diary_notes`, `toggle_diary_drawer`):** Gaveta lateral e leitor holográfico onde o Elo e a Maya registram anotações, ideias, atas de reunião e lembretes, com busca instantânea.
4. **Memória Contínua com Auto-Compactação (`recall_memory`, `get_memory_status`, `compact_memory_now`):** O Elo lembra de conversas anteriores, preferências e projetos, resumindo automaticamente turnos antigos em [`elo_memory.py`](./elo_memory.py).
5. **Clima & Meteorologia (`get_weather_and_project`):** Previsão meteorológica real via MET Norway ([`met_weather.py`](./met_weather.py)) com coordenadas configuráveis por cidade no Painel e cartão holográfico animado.
6. **Placar Esportivo Ao Vivo (`get_sports_scoreboard`):** Resultados, jogos ao vivo, escudos de clubes e calendário esportivo via ESPN ([`espn_scores.py`](./espn_scores.py)).
7. **Pesquisa Web, Notícias e Imagens (`search_web`, `read_and_project_news`, `search_and_project_image`, `generate_image`):** Cartões holográficos flutuantes de pesquisa na web, manchetes do dia com imagem de capa e projeção/geração de imagens.
8. **Gestão de Documentos e Pré-visualização Local (`preview_and_open_local_file`, `create_document`, `create_file`, `read_file`, `write_file`, `replace_in_file`, `list_directory`):** Leitura e criação de arquivos e visualização de PDFs (com miniatura renderizada via PyMuPDF) e imagens locais dentro das pastas autorizadas pelo usuário.
9. **Conatus & Telemetria de Hardware HUD (`get_conatus_status`, `get_pc_hardware_telemetry`, `get_system_info`, `express_feeling`):** Painel de estado vital do agente e telemetria em tempo real de CPU, memória RAM, disco e processos da máquina, com desambiguação inteligente entre status de hardware e diagnóstico de integridade do assistente (Elo Doctor).
10. **Automação de Computador (`computer_*`) e Navegador (`browser_*`):** Controle opcional de janelas, cliques, teclado, rolagem, recorte visual de tela e automação de abas do navegador (controlados por chaves de permissão no Painel).
11. **Ecossistema MCP — Model Context Protocol (`mcp_list_tools`, `mcp_call_tool`):** Conecte qualquer servidor MCP externo (bancos de dados, GitHub, automação residencial, Notion, Slack, etc.) diretamente pela aba **Conexões MCP** do Painel de Controle.

---

## 2. Pré-Requisitos e Dependências

Para trabalhar no código-fonte e rodar o Elo em modo de desenvolvimento, instale:

1. **Python 3.11, 3.12 ou 3.13 (64-bit)**
   - Windows: [python.org/downloads](https://www.python.org/downloads/) (marque a opção *"Add Python to PATH"*).
   - Ubuntu / Debian: `sudo apt update && sudo apt install -y python3 python3-venv python3-pip python3-tk`
2. **Node.js 20+ (LTS) e npm** (necessário apenas se você for editar o código TypeScript/CSS da pasta `frontend/`)
   - Download: [nodejs.org](https://nodejs.org/)
3. **Google Chrome, Microsoft Edge ou Chromium** (usado para renderizar a janela nativa em modo `--app` com aceleração WebGL).
4. **Chave de API do Google Gemini**
   - Crie gratuitamente ou gerencie em [aistudio.google.com/apikey](https://aistudio.google.com/apikey).

### Bibliotecas Python Utilizadas (instaladas automaticamente via `requirements.txt`)
| Pacote | Função no Elo |
|---|---|
| `google-genai` | Conexão oficial com o Google Gemini (`v1beta` Live WebSocket `gemini-3.8-live` e texto `gemini-3.7-flash` / `gemini-3.8-flash` / `gemini-3.6-flash`) |
| `websockets` | Servidores WebSocket locais de baixa latência (Voz Live na porta `8766` e Eventos Holográficos na porta `8767`) |
| `starlette` & `uvicorn` | Servidor HTTP/API local da interface e rotas REST (porta `8765`) |
| `psutil` | Telemetria de hardware (CPU, RAM, disco) e encerramento limpo de processos ao fechar a janela |
| `pillow` (`PIL`) | Processamento de imagens, capturas de tela e ícones |
| `pymupdf` (`fitz`) | Leitura de PDFs e renderização de páginas em miniatura no HUD |
| `duckduckgo-search` | Pesquisa web em tempo real e busca de imagens |
| `requests` | Integrações HTTP (Clima MET Norway, Placar ESPN, RSS de Notícias) |
| `mcp` | Cliente e runtime do protocolo Model Context Protocol (Servidores MCP) |
| `pywin32` (Windows) / `keyring` (Linux/macOS) | Cofre criptografado do sistema operacional (DPAPI no Windows) para guardar sua chave API com segurança |

### Bibliotecas Frontend (`frontend/package.json`)
- **`three` (`^0.183.2`):** Motor 3D WebGL do Orbe, busto holográfico e sistema solar.
- **`typescript` (`^5.9.3`) & `vite` (`^6.4.1`):** Compilador e empacotador ultrarrápido da interface.

---

## 3. Como Instalar e Executar o Projeto

### Opção A — Inicialização Rápida (1 Clique)
- **No Windows:**
  - Para iniciar: Dê dois cliques em **`INICIAR-ELO.cmd`**. O script verifica o Python, cria o ambiente `.venv`, instala o `requirements.txt` e abre a interface no navegador (`http://localhost:13000`). Se o Elo já estiver aberto, ele avisa e abre a aba sem erros de porta.
  - Para encerrar: Dê dois cliques em **`PARAR-ELO.cmd`** para liberar as portas e finalizar todos os processos com 1 clique.
- **No Linux / macOS:** No terminal, execute:
  ```bash
  chmod +x INICIAR-ELO-LINUX.sh
  ./INICIAR-ELO-LINUX.sh
  ```

### Opção B — Instalação Manual Passo a Passo (Recomendada para Desenvolvedores e IAs)

#### 1. No Windows (PowerShell)
```powershell
# 1. Crie o ambiente virtual Python (caso ainda não exista)
python -m venv .venv

# 2. Instale todas as dependências Python
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 3. (Opcional) Se quiser recompilar o frontend TypeScript/CSS:
cd frontend
npm install
npm run build
cd ..

# 4. Inicie o aplicativo completo do Elo (abre servidor + janela dedicada):
.\.venv\Scripts\python.exe elo_desktop_app.py
```

#### 2. No Linux ou macOS (Bash / Zsh)
```bash
# 1. Crie o ambiente virtual Python
python3 -m venv .venv

# 2. Instale as dependências Python
./.venv/bin/pip install --upgrade pip
./.venv/bin/pip install -r requirements.txt

# 3. (Opcional) Recompile o frontend:
cd frontend && npm install && npm run build && cd ..

# 4. Inicie o Elo:
./.venv/bin/python elo_desktop_app.py
```

> **Dica:** Na primeira vez que a janela abrir, clique no botão **Painel (engrenagem no canto superior esquerdo)**, cole sua **Chave API do Google Gemini**, clique em **Testar Chave** e depois em **Salvar Alterações**.

---

## 4. Como Gerar o Executável Independente (Sem Depender de Python/Node na Máquina do Usuário)

Sempre que você fizer alterações no código-fonte e quiser gerar um novo executável pronto para distribuir ou usar em outra máquina:

### No Windows (`dist\Elo\Elo.exe`)
```powershell
# 1. Compile o frontend primeiro para atualizar frontend/dist
cd frontend
npm run build
cd ..

# 2. Instale o PyInstaller no ambiente virtual (se ainda não estiver instalado)
.\.venv\Scripts\python.exe -m pip install pyinstaller

# 3. Gere o executável usando o arquivo elo.spec (já inclui o ícone elo.ico, músicas e assets)
.\.venv\Scripts\pyinstaller.exe --noconfirm --clean elo.spec
```
O pacote completo será gerado em **`dist\Elo\`** (contendo o `Elo.exe` e a pasta `_internal`).

### No Linux (`dist/Elo/Elo`)
```bash
chmod +x GERAR-EXECUTAVEL-LINUX.sh
./GERAR-EXECUTAVEL-LINUX.sh
```

---

## 5. Como Evoluir e Aprimorar o Elo (Guia para Você ou sua IA)

Você pode abrir esta pasta no **Cursor**, **Antigravity**, **Claude Code**, **Windsurf** ou **VS Code** e pedir diretamente para a IA criar novas funções.

### Exemplos de Prompts Prontos para Enviar à sua IA
- *"Leia o arquivo `AGENTS.md` e crie uma nova ferramenta em `elo_tools.py` chamada `consultar_cotacao_moeda` que busca a cotação atual do Dólar, Euro e Bitcoin e exibe um cartão no chat e na lousa holográfica."*
- *"Leia o `AGENTS.md` e adicione no `ELO_SOUL.md` instruções para o Elo atuar também como meu mentor de inglês e programação."*
- *"Leia o `AGENTS.md` e crie uma integração com o Home Assistant / lâmpadas inteligentes para eu acender e apagar as luzes por comando de voz."*
- *"Leia o `AGENTS.md`, rode a suíte de testes para confirmar que tudo está passando e gere um novo `Elo.exe`."*

### Ideias do que Você Pode Criar para Evoluir Ainda Mais o Elo
1. **Casa Inteligente (IoT / Home Assistant / Tuya / Alexa):** Adicionar ferramentas em `elo_tools.py` ou um servidor MCP na aba **Conexões MCP** para controlar luzes, ar-condicionado, TV e fechaduras por voz.
2. **Integração com WhatsApp, Telegram ou E-mail (Gmail/Outlook):** Permitir que o Elo leia seus últimos e-mails/mensagens ou envie avisos sob confirmação.
3. **Banco de Conhecimento Local (RAG para PDFs, Contratos e Livros):** Expandir `elo_memory.py` e `preview_and_open_local_file` com indexação local (SQLite FTS5 ou ChromaDB) para consultar pastas inteiras de livros ou processos jurídicos instantaneamente.
4. **Agenda e Google Calendar / Notion:** Conectar um servidor MCP do Google Calendar ou Notion para o Elo consultar e agendar compromissos do seu dia.
5. **Novas Esculturas 3D de Partículas:** Adicionar novas formas matemáticas ou modelos 3D em [`projection_catalog.json`](./projection_catalog.json) e [`frontend/src/particle-projections.ts`](./frontend/src/particle-projections.ts).
6. **Novas Personas:** Além de Elo e Maya, expandir [`personas.py`](./personas.py) e [`frontend/src/persona-theme.css`](./frontend/src/persona-theme.css) com novas cores de partículas e vozes.

---

## 6. Como Rodar os Testes Automatizados

Antes de fechar qualquer modificação, valide o projeto com as duas suítes de testes inclusas:

```powershell
# Suíte Backend Python (133 testes cobrindo configuração, música, memória, segurança, clima, MCP e encerramento)
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"

# Suíte Frontend Node.js (94 testes cobrindo todos os HUDs holográficos, relógio, diário, personas e painel)
node --test tests/*.test.mjs
```

---

## 7. Guias Complementares na Pasta do Projeto
- [`COMO_USAR_CODIGO_FONTE.md`](./COMO_USAR_CODIGO_FONTE.md) — Guia do Desenvolvedor e inicialização rápida passo a passo.
- [`AGENTS.md`](./AGENTS.md) — **Manual técnico de arquitetura para Agentes de IA** evoluírem o código com segurança.
- [`CLAUDE.md`](./CLAUDE.md) — Comandos rápidos e invariantes para IAs de código.
- [`docs/COMO_CONECTAR_ELO_AO_CODEX.md`](./docs/COMO_CONECTAR_ELO_AO_CODEX.md) — Conexão com OpenAI Codex via protocolo MCP.
- [`docs/GUIA-MCP.md`](./docs/GUIA-MCP.md) — Como conectar e criar servidores MCP para o Elo.
- [`docs/GUIA-CLIMA.md`](./docs/GUIA-CLIMA.md) — Como configurar coordenadas e identificação do serviço meteorológico MET Norway.
- [`docs/GUIA-NAVEGADOR.md`](./docs/GUIA-NAVEGADOR.md) — Como funciona a automação de navegador e permissões.
- [`THIRD_PARTY_NOTICES.md`](./THIRD_PARTY_NOTICES.md) & [`LICENSE`](./LICENSE) — Avisos de licenças e componentes de terceiros.
