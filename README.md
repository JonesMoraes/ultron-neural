<p align="center">
  <img src="https://raw.githubusercontent.com/JonesMoraes/ultron-neural/368208d095b081686e3a4fadb6bce1dcb6082c4f/android/app/src/main/res/drawable-nodpi/ultron_desktop_icon.png" width="96" alt="Ícone do ULTRON Neural">
</p>

<h1 align="center">ULTRON Neural</h1>

<p align="center">Assistente de IA para Windows com voz, chat e as personas ULTRON e JINX.</p>

<p align="center">
  <a href="https://github.com/JonesMoraes/ultron-neural/releases">Releases</a>
  · <a href="#instalar-no-windows">Instalação no Windows</a>
  · <a href="#documentação">Documentação</a>
</p>

## O que você pode fazer

- **Conversar por voz ou texto.** Escolha ULTRON ou JINX. Na Sala de conversa, direcione a mensagem para um deles ou para ambos.
- **Usar a agenda, o diário e as rotinas.** O aplicativo guarda o histórico e as preferências no perfil local.
- **Gerenciar integrações.** No Painel de Controle, configure provedores de IA, teste chaves e verifique conexões MCP (Model Context Protocol).
- **Conectar pelo Android.** O guia do APK explica os modos disponíveis e o fluxo de conexão com o computador.

## Instalar no Windows

| Você quer | Onde começar |
| --- | --- |
| Instalar pelo executável | Abra [Releases](https://github.com/JonesMoraes/ultron-neural/releases). Quando houver um instalador publicado, baixe o arquivo `Instalar_ULTRON_Neural-*.exe` em **Assets**. |
| Testar o HUD e o inicializador mais recentes | Clone a branch [`codex/android-independent`](https://github.com/JonesMoraes/ultron-neural/tree/codex/android-independent) com os comandos abaixo. O código dessa versão está em revisão no [PR #1](https://github.com/JonesMoraes/ultron-neural/pull/1). |

Com o Git instalado, abra o PowerShell em uma pasta onde possa gravar os arquivos:

```powershell
git clone --branch codex/android-independent https://github.com/JonesMoraes/ultron-neural.git
cd ultron-neural
.\INICIAR-ULTRON.cmd
```

Na primeira preparação do clone, o inicializador remove a edição anterior do ULTRON, recria os ambientes gerados do projeto e instala as dependências do desktop. Ele usa o WinGet quando precisa instalar Python, Node.js ou um navegador compatível, e compila o HUD antes de abrir o app. Para esse primeiro passo, use um Windows com acesso à internet.

Com o aplicativo aberto, vá a **Painel de Controle → IA & Provedores** e configure a chave do provedor que você vai usar. Para voz ao vivo, configure o Google Gemini. O clone já traz o visual padrão do HUD. Chaves, sessões, histórico e preferências da sua outra máquina são locais e exigem configuração ou migração separada.

Para repetir a instalação limpa e acompanhar o progresso no PowerShell:

```powershell
.\INICIAR-ULTRON.cmd --reinstalar
```

O inicializador preserva os dados do perfil. Sobras do pacote anterior que podem conter sessões de MCP ficam em `%LOCALAPPDATA%\ULTRON-install-backup-*`.

## Atualizar e restaurar integrações

- **Instalação por executável.** Consulte as [instruções de atualização](https://github.com/JonesMoraes/ultron-neural/blob/codex/android-independent/docs/ATUALIZACOES.md) para localizar a opção disponível no seu app.
- **Clone do Git.** Atualize a branch ativa com `git pull --ff-only` e abra novamente o inicializador.
- **MCPs da instalação anterior.** Com o app fechado e o ambiente Python já preparado, execute `.\.venv\Scripts\python.exe scripts\restaurar_mcps.py`. O script importa conectores ausentes e preserva os já cadastrados.

## Documentação

| Assunto | Guia |
| --- | --- |
| Conectores e integrações | [MCPs](https://github.com/JonesMoraes/ultron-neural/blob/codex/android-independent/docs/GUIA-MCP.md) |
| Android e conexão com o Windows | [APK Android](https://github.com/JonesMoraes/ultron-neural/blob/codex/android-independent/docs/ANDROID-APK.md) · [Acesso remoto](https://github.com/JonesMoraes/ultron-neural/blob/codex/android-independent/docs/ACESSO-REMOTO.md) |
| Código, build e testes | [Arquitetura](https://github.com/JonesMoraes/ultron-neural/blob/codex/android-independent/docs/ARCHITECTURE.md) · [Desenvolvimento](https://github.com/JonesMoraes/ultron-neural/blob/codex/android-independent/docs/DEVELOPMENT.md) |
| Empacotamento e distribuição | [Gerar e verificar a distribuição](https://github.com/JonesMoraes/ultron-neural/blob/codex/android-independent/docs/RECUPERACAO.md) |

O desktop usa `elo_desktop_app.py` e `ws_server.py`. O HUD fica em `frontend/src/`, o aplicativo Android em `android/` e os testes em `tests/`. Os identificadores `elo_*` e `ELO_*` preservam a compatibilidade com instalações anteriores.
