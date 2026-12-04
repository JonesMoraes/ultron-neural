# ULTRON Android Independente — Roadmap de Implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:executing-plans` to implement these plans task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fazer o ULTRON Android funcionar sem o PC, depois habilitar sincronização opcional e encaminhamento limitado de ações ao Windows.

**Architecture:** O aplicativo Android empacota o frontend e usa gateways nativos para Gemini, armazenamento e capacidades do aparelho. Cloudflare é opcional para identidade/sincronização; o backend Python e as ferramentas Windows permanecem locais. Cada etapa entrega software utilizável e testável, com decisões de privacidade bloqueando a sincronização de conteúdo sensível até serem aprovadas.

**Tech Stack:** Kotlin, Android WebView/assets, TypeScript/Vite, Room/SQLite (mecanismo de criptografia a decidir), Android Keystore, Gemini API, Cloudflare Workers/D1; Durable Objects apenas se necessário.

**Spec:** `docs/superpowers/specs/2026-12-04-ultron-android-independent-design-v4.md` (anexo aprovado pelo usuário).

## Global Constraints

- O Android deve conversar com o PC desligado; não depender de `localhost`, portas do PC ou `ws_server.py` para o fluxo principal.
- A chave Gemini BYOK fica no Android Keystore, nunca no APK versionado, logs, JavaScript ou Cloudflare.
- Texto: `gemini-3.7-flash`, com fallback para `gemini-3.8-flash` e `gemini-3.6-flash`; Live: `gemini-3.8-live` via `v1beta`, conforme `gemini_models.py` e `AGENTS.md`.
- O armazenamento local continua funcional sem internet; sincronização é por categoria e opt-in.
- Não sincronizar chaves, tokens nem permissões locais; não habilitar diário/conversas na nuvem antes da decisão de E2EE.
- Workers/D1 ficam no plano Free, sem faturamento ou upgrade automático; exceder cotas mantém os dados no aparelho e informa o usuário.
- Ferramentas Windows remotas usam lista positiva, autorização no PC, expiração de 10 minutos, idempotência e auditoria; nunca expor shell ou comandos arbitrários.
- Manter `android:allowBackup="false"` (ou exclusões equivalentes) e solicitar permissões Android no momento de uso.
- Mudanças Android exigem `cd android && gradlew.bat assembleDebug` e atualização de `docs/ANDROID-APK.md`; mudanças frontend exigem `cd frontend && npm run build`.
- Preservar alterações locais preexistentes no Git; não incluir build artifacts, segredos, chaves de assinatura ou arquivos pessoais.

## Review Focus

- PC desligado durante inicialização, chat, voz e reabertura: o app deve continuar utilizável e preservar estado local. Cobrir nos planos Android.
- Chave ausente, inválida, revogada ou exposta por exceção/log: pedir configuração ou falhar com mensagem segura, sem registrar o valor. Cobrir no gateway nativo.
- Permissão negada/revogada e dispositivo sem microfone/câmera: a interface deve continuar funcional e explicar a limitação. Cobrir no plano Android.
- Conta, token, pareamento ou operação de outra pessoa: negar acesso sem confiar em `owner_id` fornecido pelo cliente. Cobrir no plano Cloud.
- Pedido remoto atrasado, repetido, revogado ou fora da lista: nunca executar, inclusive após reconexão do PC. Cobrir no plano Windows.

---

## Ordem de execução e gates

1. **Android independente (plano 1):** base compilável, frontend local, gateway Gemini, armazenamento local e capacidades Android. Pode avançar sem decisões de sincronização.
2. **Identidade e sincronização (plano 2):** só iniciar implementação de conteúdo compartilhado após decidir a criptografia em repouso e se diário/conversas sincronizam com E2EE ou ficam locais. Login Google, opt-in por categoria e limites free permanecem requisitos.
3. **Ponte com Windows (plano 3):** iniciar após identidade/token por aparelho e canal autenticado estarem implementados; manter lista positiva proposta no v4 até confirmação de mudanças.
4. **Paridade e distribuição:** produzir a matriz de ferramentas/telas no plano 1; declarar paridade somente quando cada linha estiver migrada, encaminhada ou explicitamente indisponível. APK debug primeiro. Loja e assinatura release são decisões separadas.

### Decisões ainda necessárias antes de sincronizar dados sensíveis

- Confirmar se diário e conversas exigem E2EE com frase de recuperação ou permanecem locais. Até a decisão, o plano 2 limita sincronização a categorias explicitamente aprovadas e não sensíveis.
- Confirmar fluxo Google/conta única, padrão de opt-ins, confirmação adicional de ações Android e lista positiva Windows. O v4 é base aprovada, mas não responde essas escolhas com certeza.
- Validar cotas e termos atuais do Gemini/Cloudflare antes de release; este plano não declara custo zero nem conformidade legal.

### Planos por subsistema

- [Android independente e experiência offline](2026-12-04-ultron-android-offline.md)
- [Identidade, dispositivos e sincronização opt-in](2026-12-04-ultron-cloud-sync.md)
- [Ponte autenticada Android–Windows](2026-12-04-ultron-windows-bridge.md)

---

## Revisão de cobertura

- Objetivo “PC desligado”: plano Android, tarefas de empacotamento, gateway, persistência e teste de ponta a ponta.
- BYOK, transporte Live e teto local: plano Android, gateway/limites e verificação de logs/package.
- Permissões e confirmação: plano Android e contratos de capacidades.
- Identidade, pareamento, quotas, filas, conflitos, exportação, exclusão e segredos: plano Cloud.
- Ciclo de vida do `ws_server.py`, lista permitida, expiração e auditoria: plano Windows.
- Todas as ferramentas/telas e diferenças Android/Windows: inventário de paridade no plano Android; gate de conclusão do roadmap.
- Wrapper, ícones, manifesto, APK debug e atualização documental: plano Android.

## Proporção e escopo

Os planos mantêm separados três sistemas com ciclos de teste próprios. Cloud e Windows dependem de contratos definidos pelo Android, mas não são pré-requisitos para o primeiro marco offline. Não há implantação, publicação, cobrança ou geração de keystore neste roadmap.
