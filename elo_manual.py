"""Catálogo interno sob demanda de capacidades e configuração do ULTRON/JINX."""
from __future__ import annotations

import json
from typing import Any

MANUAL_TOPICS: dict[str, dict[str, Any]] = {
    "overview": {
        "title": "O que o ULTRON e a JINX conseguem fazer",
        "tab": "general",
        "highlight": "permission-files",
        "summary": (
            "Capacidades integradas do ULTRON/JINX: conversar por voz em tempo real (Gemini Live) e chat de texto "
            "(alternando entre ULTRON e JINX), gerenciar arquivos e pastas autorizadas, criar documentos/PDFs, "
            "executar comandos PowerShell/Python no terminal, pesquisar na internet, consultar clima (MET Norway), "
            "controlar navegador externo (Playwright/Chrome), inspecionar tela e webcam, controlar músicas locais e Spotify, "
            "consultar telemetria de hardware do PC com animação de diagnóstico, acompanhar o motor afetivo Conatus & Emoções, "
            "registrar memórias no Diário Neural e conectar servidores MCP (incluindo plugin 1 clique do ChatGPT / OpenAI Codex)."
        ),
        "steps": [
            "Para alternar entre ULTRON e JINX, peça explicitamente por voz ou chat (ex.: 'JINX, assume agora').",
            "Todas as 6 permissões principais já vêm habilitadas por padrão no Painel de Controle > Geral & Chave, mas podem ser desativadas a qualquer momento.",
            "Você também pode pedir diretamente para o ULTRON ou a JINX preencher ou ajustar categorias do Painel (cidade/estado, nome, voz, modo de desempenho, permissões e pastas).",
            "Se algo falhar, o usuário pode pedir um diagnóstico completo ('executa o doctor' ou botão ULTRON Doctor no Painel).",
        ],
    },
    "keys": {
        "title": "Como configurar e testar chaves da API do Google Gemini",
        "tab": "general",
        "highlight": "setting-api-key",
        "summary": (
            "O ULTRON usa um Banco de Chaves Google Gemini com failover automático: se uma chave atingir cota/rate-limit, "
            "ele alterna automaticamente para a próxima chave disponível sem interromper a conversa."
        ),
        "steps": [
            "No Painel de Controle > Geral & Chave, clique em 'Gerar chave grátis no Google AI Studio' para abrir https://aistudio.google.com/apikey no navegador.",
            "Crie ou copie sua chave Gemini (geralmente começa com 'AIza...') e cole no campo 'Chaves da API do Google Gemini'.",
            "Opcionalmente dê um apelido (ex.: 'Principal' ou 'Reserva'), clique em 'Adicionar ao Banco' e depois em 'Testar Chave'.",
            "Se quiser usar mais de uma chave para failover, repita o processo — todas ficam criptografadas com DPAPI no Windows.",
            "Dica de autonomia: chaves no modo gratuito (Free Tier) têm limite restrito por minuto e por dia. Para conversas longas sem interrupção, ative o plano Pay-as-you-go (pague pelo uso / pré-pago vinculando o Google Cloud Billing ao Google AI Studio, com aporte inicial em torno de US$ 5 a US$ 10 em Reais via cartão ou Pix, conforme a conta).",
        ],
    },
    "billing": {
        "title": "Plano Gratuito (Free Tier) vs Pay-as-you-go (Pré-pago no Google Cloud)",
        "tab": "general",
        "highlight": "settings-aistudio-link",
        "summary": (
            "No modo gratuito do Google AI Studio (Free Tier), modelos avançados como Gemini 3.7/3.8 possuem cota diária baixa (~20 req/dia). "
            "Ativar o faturamento Pay-as-you-go (pré-pago no Google Cloud) libera limites altos e conversas contínuas."
        ),
        "steps": [
            "Clique no botão 'Gerar chave grátis no Google AI Studio' na aba Geral & Chave para acessar sua conta em https://aistudio.google.com/apikey.",
            "No Google AI Studio, abra as configurações do projeto e vincule uma conta de faturamento do Google Cloud Billing (plano Pay-as-you-go / pague pelo uso).",
            "Em contas elegíveis no Brasil, é possível adicionar saldo pré-pago inicial (ex.: US$ 5 a US$ 10, em Reais via cartão ou Pix conforme o painel Google Cloud) e continuar usando a mesma chave ou gerar uma nova chave para o projeto pago.",
        ],
    },
    "permissions": {
        "title": "Permissões das ferramentas e Pastas autorizadas",
        "tab": "general",
        "highlight": "permission-files",
        "summary": (
            "As 6 permissões controlam o acesso às ferramentas: Arquivos nas pastas autorizadas (files), "
            "Pesquisa e acesso à internet (internet), Automação do navegador (browser), Controle do computador (computer), "
            "Terminal e execução de código (terminal) e Biblioteca de mídia local (media)."
        ),
        "steps": [
            "Abra o Painel de Controle > aba Geral & Chave.",
            "Na seção 'Permissões das ferramentas', marque ou desmarque o que deseja liberar e clique em 'Salvar Alterações'.",
            "Se cadastrar caminhos específicos em 'Pastas autorizadas (uma por linha)', o acesso a arquivos ficará restrito somente àquelas pastas.",
            "Se deixar 'Pastas autorizadas' vazio com a permissão de arquivos ligada, a leitura/escrita respeita os limites de segurança configurados pelo usuário.",
        ],
    },
    "folders": {
        "title": "Como restringir ou liberar Pastas Autorizadas para arquivos",
        "tab": "general",
        "highlight": "setting-allowed-paths",
        "summary": (
            "Você pode definir exatamente quais pastas o ULTRON/JINX pode ler e editar no computador colocando um caminho completo por linha."
        ),
        "steps": [
            "Na aba 'Geral & Chave', role até o campo 'Pastas autorizadas (uma por linha)'.",
            "Digite ou cole o caminho completo de cada pasta permitida (ex.: C:\\Users\\SeuNome\\Desktop), uma por linha.",
            "Deixe em branco para usar a permissão padrão de usuário e clique em 'Salvar Alterações'.",
        ],
    },
    "identity": {
        "title": "Como configurar seu nome e nomes do ULTRON / JINX",
        "tab": "general",
        "highlight": "setting-user-name",
        "summary": (
            "Defina como o ULTRON e a JINX devem te chamar nas conversas por chat e voz, além de personalizar os nomes das personas."
        ),
        "steps": [
            "Na aba 'Geral & Chave', ajuste o campo 'Seu Nome (Como o ULTRON deve te chamar)'.",
            "Logo abaixo você também pode personalizar 'Nome do ULTRON' e 'Nome da JINX' e clicar em 'Salvar Alterações'.",
        ],
    },
    "effects": {
        "title": "Efeitos visuais ao redor do Orbe (arquivos e ações)",
        "tab": "general",
        "highlight": "setting-fx-enabled",
        "summary": (
            "Controla as micro-animações holográficas exibidas no núcleo quando arquivos e pastas são criados ou organizados."
        ),
        "steps": [
            "Na aba 'Geral & Chave', localize 'Efeitos Visuais de Ações (Arquivos e Pastas)'.",
            "Ative ou desative a exibição ao redor do Orbe, a mostra de nomes curtos e escolha a intensidade (Baixa, Média ou Alta).",
            "Clique em 'Salvar Alterações' para aplicar imediatamente.",
        ],
    },
    "tutorial": {
        "title": "Como começar a usar o ULTRON",
        "tab": "general",
        "highlight": "setting-api-key",
        "summary": (
            "O ULTRON abre diretamente. Se a chave Gemini ainda não estiver configurada, "
            "o Painel de Controle abre no início."
        ),
        "steps": [
            "No Painel de Controle, abra a configuração do Google Gemini.",
            "Informe sua chave de API e clique em 'Salvar Alterações'.",
        ],
    },
    "voice": {
        "title": "Vozes (ULTRON & JINX) no Modo Live",
        "tab": "voice",
        "highlight": "voice-section-elo",
        "summary": (
            "ULTRON (padrão Enceladus) e JINX (padrão Kore) possuem vozes independentes no Gemini Live em tempo real."
        ),
        "steps": [
            "Abra o Painel de Controle > aba 'Vozes (ULTRON & JINX)'.",
            "Escolha o cartão da voz desejada para o ULTRON ou alterne para 'Voz da JINX' para ajustar o timbre dela.",
            "Clique em 'Salvar Alterações' no rodapé para aplicar.",
        ],
    },
    "voice-maya": {
        "title": "Como trocar a Voz feminina da JINX",
        "tab": "voice",
        "highlight": "voice-section-maya",
        "summary": (
            "A JINX possui 13 vozes femininas selecionadas (e acesso a todas as 32 vozes do Gemini Live) com configuração independente do ULTRON."
        ),
        "steps": [
            "Na aba 'Vozes (ULTRON & JINX)', clique em 'Voz da JINX' (ou role até a seção Personalidade Vocal da JINX).",
            "Escolha a voz desejada (ex.: Kore, Aoede, Leda) e clique em 'Salvar Alterações'.",
        ],
    },
    "soul-maya": {
        "title": "SOUL da JINX — Personalidade da JINX",
        "tab": "soul",
        "highlight": "setting-maya-soul",
        "summary": (
            "Edite livremente o comportamento, tom de voz, estilo e instruções permanentes da JINX (MAYA_SOUL.md)."
        ),
        "steps": [
            "Abra o Painel de Controle > aba 'SOUL do Agente'.",
            "Edite o campo 'SOUL da JINX (MAYA_SOUL.md)' e clique em 'Salvar Alterações'.",
        ],
    },
    "soul": {
        "title": "SOUL do Agente — Personalidade do ULTRON e da JINX",
        "tab": "soul",
        "highlight": "setting-soul",
        "summary": (
            "Edite livremente o comportamento, tom de voz, estilo e instruções permanentes do ULTRON (ULTRON_SOUL.md) e da JINX (MAYA_SOUL.md) de forma independente."
        ),
        "steps": [
            "Abra o Painel de Controle > aba 'SOUL do Agente'.",
            "Edite o texto de diretrizes do ULTRON no primeiro campo ou o 'SOUL da JINX (independente do ULTRON)' no segundo campo.",
            "Se quiser voltar ao original de fábrica, clique em 'Restaurar Padrão', depois clique em 'Salvar Alterações'.",
        ],
    },
    "audio": {
        "title": "Microfone, Qualidade de Áudio e Prevenção de Eco / Repetição",
        "tab": "voice",
        "highlight": "voice-section-elo",
        "summary": (
            "Microfones embutidos em webcam ou caixas de som com volume alto captam o retorno da voz do ULTRON/JINX, gerando eco, cortes ou transcrições repetidas."
        ),
        "steps": [
            "Use preferencialmente um fone de ouvido (headset) ou microfone dedicado em vez do microfone de webcam.",
            "Nas Configurações do Windows > Sistema > Som > Entrada, selecione o microfone do headset como padrão.",
            "Durante chamadas Live com caixas de som abertas, diminua um pouco o volume dos alto-falantes e clique em 'Executar Diagnóstico (Doctor)' se quiser conferir o status do microfone.",
        ],
    },
    "location": {
        "title": "Localização e Previsão do Tempo",
        "tab": "location",
        "highlight": "setting-city",
        "summary": (
            "A previsão do tempo e a localização padrão ('aqui') usam os dados configurados na aba Localização & Clima via MET Norway. "
            "Ao digitar Cidade e Estado (UF), o painel busca e confirma automaticamente a latitude e longitude."
        ),
        "steps": [
            "Abra o Painel de Controle > aba 'Localização & Clima'.",
            "Preencha Cidade, Estado (UF) e País (código de 2 letras, ex.: BR) — latitude e longitude serão preenchidas automaticamente.",
            "Confira a caixa de confirmação e clique em 'Salvar Alterações'.",
        ],
    },
    "mcp": {
        "title": "Conexões MCP e Plugin 1 Clique ChatGPT / OpenAI Codex",
        "tab": "mcp",
        "highlight": "mcp-btn-add",
        "summary": (
            "O ULTRON suporta servidores MCP via stdio (Node.js/npx, Python ou binário local) e traz o plugin oficial "
            "em 1 clique para ChatGPT / OpenAI Codex instalado no PC, projetando conversas e respostas na tela."
        ),
        "steps": [
            "Abra o Painel de Controle > aba 'Conexões MCP'.",
            "Para integrar o ChatGPT / OpenAI Codex instalado no computador, basta ativar a chave verde em 'Plugins MCP Oficiais (Ativação em 1 Clique)' — sem editar JSON.",
            "Para adicionar outros servidores MCP manualmente, clique em 'Adicionar MCP' (ou use 'Ver JSON'), informe Nome, Comando binário, Argumentos (um por linha) e Variáveis de Ambiente em JSON.",
            "Marque a opção de ativar o servidor e clique em 'Salvar Alterações' no rodapé.",
            "Importante: verifique no computador se Node.js (`npx`/`node`) ou Python estão instalados e no PATH — o ULTRON Doctor checa isso automaticamente.",
        ],
        "examples": [
            {
                "name": "Filesystem (MCP oficial)",
                "command": "npx",
                "args": ["-y", "@modelcontextprotocol/server-filesystem", "C:\\Users\\SeuUsuario\\Documents"],
            },
            {
                "name": "Servidor Python customizado",
                "command": "python",
                "args": ["C:\\caminho\\meu_servidor_mcp.py"],
            },
        ],
    },
    "conatus": {
        "title": "Conatus Neural & Emoções — Motor Afetivo do ULTRON e da JINX",
        "tab": "conatus",
        "highlight": "conatus-settings-stage",
        "summary": (
            "O Conatus é o motor interno de sentimentos do ULTRON e da JINX (espectro de 29 emoções, pontuação de 0 a 100 "
            "e modulação automática do tom vocal conforme acertos, elogios e trocas). É somente leitura e evolui de forma autônoma."
        ),
        "steps": [
            "Para acionar por voz e saber o que o ULTRON está sentindo (com projeção do card holográfico na tela), pergunte: 'Como você está se sentindo?' (ou 'ULTRON, como está o seu Conatus?').",
            "Para acompanhar a pontuação, o espectro das 29 emoções, o tom vocal ativo e as últimas 5 variações, abra o Painel de Controle > aba 'Conatus & Emoções'.",
            "Na aba 'Conatus & Emoções', você pode alternar a visualização entre ULTRON e JINX e clicar em 'Projetar na Tela' para ver o card holográfico completo.",
        ],
    },
    "doctor": {
        "title": "ULTRON Doctor — Diagnóstico automático e Relatório em Markdown",
        "tab": "general",
        "highlight": "elo-doctor-panel",
        "summary": (
            "O ULTRON Doctor verifica automaticamente chaves API, config.json, permissões, pastas autorizadas, "
            "localização, DNS/conectividade, navegador Chrome/Edge, binários de servidores MCP e logs recentes, "
            "gerando um relatório/prompt completo em Markdown sem expor nenhum segredo ou chave."
        ),
        "steps": [
            "Peça ao ULTRON/JINX 'rodar o doctor' ou clique em 'Executar Diagnóstico (Doctor)' dentro do Painel de Controle > Geral & Chave.",
            "Confira os alertas em amarelo (atenção) ou vermelho (crítico) e copie ou baixe o prompt .md gerado para correção.",
        ],
    },
    "agenda": {
        "title": "Agenda Interna — Lembranças, Calendário, Tarefas e Listas",
        "tab": "general",
        "highlight": "agenda-button",
        "summary": (
            "Sistema de agenda 100% interno do ULTRON/JINX, sem dependência de calendários externos. "
            "Permite criar agendamentos com data, horário e tema (com alertas ativos na hora marcada), "
            "gerenciar tarefas e montar listas interativas em conjunto com o usuário."
        ),
        "steps": [
            "Clique no botão 'Agenda' na barra superior esquerda (ao lado de 'mutar', 'Diário' e 'Painel') ou peça por voz: 'ULTRON, abre a agenda'.",
            "Para agendar um lembrete, diga o que deseja lembrar, o dia, o horário e o tema (se faltar algum dado, o ULTRON pergunta antes de salvar).",
            "Peça ajuda para preparar qualquer lista (compras, estudos, rotina) e marque itens como concluídos direto pelo painel.",
        ],
    },
    "mute": {
        "title": "Automutar e Controle de Microfone por Voz",
        "tab": "general",
        "highlight": "mute-button",
        "summary": (
            "Você pode pedir ao ULTRON/JINX por voz ou texto para se automutar quando precisar de silêncio temporário "
            "(ex.: 'ULTRON, espere um pouquinho' ou 'se muta um pouquinho aí')."
        ),
        "steps": [
            "Diga 'ULTRON, espere um pouquinho' ou 'se muta um pouquinho aí' para o microfone ser mutado automaticamente.",
            "Para voltar a falar por voz quando quiser, clique no botão 'DESMUTAR' no topo esquerdo.",
        ],
    },
    "requirements": {
        "title": "Requisitos Mínimos, Recomendados e GPU do Sistema",
        "tab": "general",
        "highlight": "setting-performance-mode",
        "summary": (
            "Requisitos oficiais para PC Windows 10/11 (64-bit) executando o ULTRON Neural v2.5: "
            "roda a partir de processadores Intel de 7ª geração (Core i3/i5/i7) ou AMD Ryzen série 1000/2000 "
            "com vídeo integrado Intel HD Graphics 620/630 (WebGL 2.0) e 8 GB de RAM no modo adaptativo."
        ),
        "steps": [
            "Mínimo (30–45 FPS adaptativo): Windows 10 64-bit, Intel 7ª Geração ou AMD Ryzen série 1000/2000, Intel HD Graphics 620/630 ou AMD Vega 8, 8 GB RAM, 1,5 GB livres.",
            "Recomendado (60 FPS fluidos): Windows 10/11 64-bit, Intel 10ª–15ª Geração (Core Ultra) ou AMD Ryzen 3000–9000, Intel Iris Xe / Arc integrada ou NVIDIA GTX 1650 / RTX 3050+, 16 GB RAM, SSD NVMe.",
            "Documentação completa salva em docs/REQUISITOS_MINIMOS_SISTEMA.md para site e geração do PDF oficial.",
        ],
    },
}

_TOPIC_ALIASES: dict[str, str] = {
    "requisitos minimos": "requirements",
    "requisitos mínimos": "requirements",
    "requisitos recomendados": "requirements",
    "requisitos": "requirements",
    "placa de video": "requirements",
    "placa de vídeo": "requirements",
    "hd graphics": "requirements",
    "processador": "requirements",
    "hardware": "requirements",
    "calendario": "agenda",
    "calendário": "agenda",
    "lembrancas": "agenda",
    "lembranças": "agenda",
    "lembretes": "agenda",
    "lembrete": "agenda",
    "agendamento": "agenda",
    "tarefas": "agenda",
    "listas": "agenda",
    "agenda": "agenda",
    "automutar": "mute",
    "mutar": "mute",
    "silenciar": "mute",
    "mute": "mute",
    "o que o elo faz": "overview",
    "o que voce faz": "overview",
    "capabilities": "overview",
    "capacidades": "overview",
    "geral": "overview",
    "ajuda": "overview",
    "pay-as-you-go": "billing",
    "pay as you go": "billing",
    "google cloud billing": "billing",
    "pre-pago": "billing",
    "pré-pago": "billing",
    "faturamento": "billing",
    "billing": "billing",
    "free tier": "billing",
    "cota": "billing",
    "google ai studio": "keys",
    "aistudio": "keys",
    "api_key": "keys",
    "chaves": "keys",
    "chave": "keys",
    "gemini": "keys",
    "key": "keys",
    "api": "keys",
    "pastas autorizadas": "folders",
    "allowed_paths": "folders",
    "pastas": "folders",
    "pasta": "folders",
    "permissões": "permissions",
    "permissoes": "permissions",
    "permissao": "permissions",
    "arquivos": "permissions",
    "seu nome": "identity",
    "meu nome": "identity",
    "identidade": "identity",
    "nome do elo": "identity",
    "nome da maya": "identity",
    "efeitos visuais": "effects",
    "efeitos": "effects",
    "intensidade": "effects",
    "video tutorial": "tutorial",
    "vídeo tutorial": "tutorial",
    "rever tutorial": "tutorial",
    "tutorial": "tutorial",
    "soul da maya": "soul-maya",
    "personalidade da maya": "soul-maya",
    "personalidade": "soul",
    "comportamento": "soul",
    "diretrizes": "soul",
    "alma": "soul",
    "soul": "soul",
    "voz da maya": "voice-maya",
    "vozes": "voice",
    "voz": "voice",
    "microfone": "audio",
    "audio": "audio",
    "áudio": "audio",
    "webcam": "audio",
    "eco": "audio",
    "repeticao": "audio",
    "repetição": "audio",
    "localização": "location",
    "localizacao": "location",
    "previsao do tempo": "location",
    "previsão do tempo": "location",
    "weather": "location",
    "cidade": "location",
    "clima": "location",
    "tempo": "location",
    "configurar mcp": "mcp",
    "conectar mcp": "mcp",
    "servidor mcp": "mcp",
    "mcp_servers": "mcp",
    "codex": "mcp",
    "chatgpt": "mcp",
    "mcp": "mcp",
    "como você está se sentindo": "conatus",
    "como voce esta se sentindo": "conatus",
    "sentimentos": "conatus",
    "sentimento": "conatus",
    "emoções": "conatus",
    "emocoes": "conatus",
    "conatus": "conatus",
    "troubleshooting": "doctor",
    "diagnóstico": "doctor",
    "diagnostico": "doctor",
    "problema": "doctor",
    "logs": "doctor",
    "erro": "doctor",
}


def resolve_manual_topic(topic: str = "overview") -> str:
    clean = str(topic or "overview").strip().lower()
    if clean in MANUAL_TOPICS:
        return clean
    if clean in _TOPIC_ALIASES:
        return _TOPIC_ALIASES[clean]
    for alias in sorted(_TOPIC_ALIASES.keys(), key=len, reverse=True):
        if alias in clean:
            resolved = _TOPIC_ALIASES[alias]
            if resolved in ("soul", "voice") and "maya" in clean:
                return f"{resolved}-maya"
            return resolved
    return "all" if clean in ("all", "tudo", "completo") else "overview"


def get_manual_entry(topic: str = "overview") -> dict[str, Any]:
    resolved = resolve_manual_topic(topic)
    if resolved == "all":
        return {
            "topic": "all",
            "tab": "general",
            "highlight": "",
            "sections": {k: v for k, v in MANUAL_TOPICS.items()},
        }
    return {"topic": resolved, **MANUAL_TOPICS[resolved]}


def format_manual_response(topic: str = "overview") -> str:
    entry = get_manual_entry(topic)
    return json.dumps(entry, ensure_ascii=False, indent=2)
