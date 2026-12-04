# ULTRON Android Independente e Offline — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Entregar um APK instalável que, com o PC desligado, abra o ULTRON, permita BYOK, chat de texto e voz, e preserve memória/diário localmente.

**Architecture:** O WebView carrega o frontend compilado incluído nos assets do APK. Um contrato de plataforma separa a UI dos endpoints desktop; adaptadores Kotlin fornecem conversa, persistência e capacidades Android. Recursos ainda não migrados aparecem como indisponíveis com motivo.

**Tech Stack:** Kotlin/Android, WebView, TypeScript/Vite, Android Keystore, Room/SQLite, Gemini REST e Live WebSocket v1beta.

**Spec:** `docs/superpowers/specs/2026-12-04-ultron-android-independent-design-v4.md`; roadmap em `docs/superpowers/plans/2026-12-04-ultron-android-independent-roadmap.md`.

## Global Constraints

- Sem depender do PC, `localhost`, `8765`–`8767` ou APIs do `ws_server.py` para conversa/estado local.
- Chave principal do Gemini nunca sai da camada nativa, nunca é enviada ao JavaScript/Cloudflare e nunca é escrita em logs.
- Modelos conforme `gemini_models.py`: texto `gemini-3.7-flash` → `gemini-3.8-flash` → `gemini-3.6-flash`; voz `gemini-3.8-live`, API `v1beta`.
- Dados locais privados; `allowBackup=false`; mecanismo de criptografia definido antes de chamar o banco de criptografado.
- Cotas são escolhidas pelo usuário; avisar em 80%, bloquear conforme opção em 100%, sem afirmar custo zero.
- Pedir microfone/câmera somente quando usados; arquivo via seletor do sistema.
- Atualizar `docs/ANDROID-APK.md` e compilar debug após alterações Android; executar build frontend após alterações em `frontend/`.

## Review Focus

- Sem PC e sem rede local: inicialização e conversa continuam sem tentativa bloqueante de reconexão desktop. Teste E2E de WebView empacotada.
- Android sem hardware opcional: ocultar/desabilitar função e manter o restante acessível. Teste de capacidades.
- Recusa/revogação de permissão: explicar como habilitar depois e não encerrar/crashar. Teste de permissões.
- Limite de uso zero, inválido ou já excedido: validar entrada e não iniciar chamada acima do teto. Teste de quota.
- Resposta Gemini/Live com erro ou desconexão: mostrar erro recuperável, não perder texto local nem expor chave. Testes de gateway.

---

### Task 1: Tornar o projeto Android compilável e reproduzível

**Files:**
- Create: `android/gradlew.bat`, `android/gradlew`, `android/gradle/wrapper/gradle-wrapper.jar` e propriedades do wrapper oficial, se ausentes
- Create: `android/app/src/main/res/mipmap-*` launcher icons
- Modify: `android/app/src/main/AndroidManifest.xml`, `android/app/build.gradle.kts`, `docs/ANDROID-APK.md`
- Verification: `cd android && gradlew.bat assembleDebug`; instalar e abrir o APK em dispositivo/emulador limpo

**Interfaces:** Wrapper Gradle reproduzível para Gradle 8.7, JDK 17 e Android SDK configurado no projeto; recursos `mipmap/ic_launcher` e `mipmap/ic_launcher_round` devem existir.

- [ ] Confirmar com `git status --short`, `Test-Path android\gradlew.bat`, `Test-Path android\gradle\wrapper\gradle-wrapper.jar` e inventário de recursos; não remover alterações preexistentes.
- [ ] Adicionar o wrapper oficial compatível com Gradle 8.7 e recursos de ícone vetoriais/bitmap; manter `allowBackup=false` e `usesCleartextTraffic=false`.
- [ ] Rodar `cd android && gradlew.bat assembleDebug`; corrigir erros de recursos/Kotlin/manifesto revelados pelo build.
- [ ] Instalar o APK em emulador/dispositivo limpo e confirmar que a Activity inicial abre.
- [ ] Atualizar `docs/ANDROID-APK.md` com JDK/SDK verificados, comando e localização do APK.

### Task 2: Empacotar o frontend e remover a dependência do host desktop

**Files:**
- Modify: `android/app/src/main/kotlin/br/com/jonesmoraes/ultron/MainActivity.kt`, `UltronWebViewClient.kt`, `WebAppBridge.kt`
- Create: `android/app/src/main/assets/web/` (artefato frontend empacotado) e script/tarefa Gradle de cópia
- Modify: `frontend/src/main.ts`, criar `frontend/src/platform/platform-client.ts`
- Test: `tests/android-asset-bundle.test.mjs`, `tests/android-platform-routing.test.mjs`

**Interfaces:** `PlatformClient` expõe `getCapabilities(): Promise<PlatformCapabilities>`, `request(action: PlatformAction, payload: unknown): Promise<PlatformResult>` e `getState(): Promise<PlatformState>`. Implementação web atual preserva rotas desktop; implementação Android comunica pelo bridge registrado por `WebViewCompat`.

- [ ] Inventariar fetches `/api/*` e WebSockets do frontend em `docs/PARITY-GAP.md`, marcando cada um como compartilhado, Android nativo, Windows encaminhado, indisponível ou não migrado.
- [ ] Escrever testes do adaptador: Android não acessa `/api/*` nem portas `18765/18766` para recursos locais; desktop mantém endpoints atuais.
- [ ] Implementar `PlatformClient` com seleção pelo contexto nativo, validação de origem/capacidade e erro explícito para função indisponível.
- [ ] Configurar cópia do `frontend/dist` para assets em tarefa Gradle determinística; `MainActivity` abre `file:///android_asset/web/index.html` (ou origem segura `WebViewAssetLoader`) sem URL PC.
- [ ] Executar `cd frontend && npm run build`, testes Node, `cd android && gradlew.bat assembleDebug`; instalar APK em modo avião com o PC desligado e confirmar tela inicial/local.

### Task 3: Configurar e proteger a chave BYOK

**Files:**
- Create: `android/app/src/main/kotlin/br/com/jonesmoraes/ultron/security/ApiKeyStore.kt`, `GeminiCredentialProvider.kt`
- Modify: `WebAppBridge.kt`, `frontend/src/settings.ts` (tela/fluxo BYOK Android)
- Test: `ApiKeyStoreTest.kt`, `GeminiCredentialProviderTest.kt`

**Interfaces:** `ApiKeyStore.save(provider: String, key: CharArray)`, `read(provider: String): CharArray?`, `delete(provider: String)`; bridge nunca retorna a chave à página. A chave de criptografia local é gerada/protegida pelo Android Keystore.

- [ ] Adicionar testes para salvar, reabrir, excluir e rejeitar chave vazia; garantir que representação da chave não aparece em mensagens de erro.
- [ ] Implementar cofre com Android Keystore, armazenamento privado e exclusão explícita; evitar `SharedPreferences` em claro.
- [ ] Implementar entrada, validação e remoção da chave no fluxo de configurações Android; ocultar valor e não sincronizá-lo.
- [ ] Rodar testes JVM/Android e inspeção automatizada do APK/logs para confirmar ausência de chave de fixture e de segredo em logs.

### Task 4: Implementar conversa de texto e voz no gateway nativo

**Files:**
- Create: `android/app/src/main/kotlin/br/com/jonesmoraes/ultron/conversation/ConversationGateway.kt`, `GeminiTextGateway.kt`, `GeminiLiveGateway.kt`, `GeminiUsagePolicy.kt`
- Modify: `WebAppBridge.kt`, `frontend/src/main.ts`, `frontend/src/platform/platform-client.ts`
- Test: `GeminiTextGatewayTest.kt`, `GeminiLiveGatewayTest.kt`, `GeminiUsagePolicyTest.kt`, `tests/android-gemini-boundary.test.mjs`

**Interfaces:** `ConversationGateway.sendText(request: TextRequest): Flow<ConversationEvent>`, `startLive(request: LiveRequest): Flow<ConversationEvent>`, `stopLive()`; `GeminiUsagePolicy.allow(estimatedTokens: Long, audioSeconds: Long): UsageDecision`.

- [ ] Fixar testes para seleção de modelo/fallback, API `v1beta` do Live, timeout, cancelamento, erros de rede e recusa por quota.
- [ ] Confirmar documentação oficial de modelos e Live API na implementação; para voz, solicitar token efêmero limitado usando a chave nativa e nunca injetar a chave principal no JS. Se token efêmero não for suportado pelo fluxo real, parar antes de implementar o transporte e atualizar a decisão de segurança.
- [ ] Implementar chamadas de texto no Kotlin com fallback na ordem do `gemini_models.py`, sanitização de telemetria e cancelamento de requisições.
- [ ] Implementar áudio Live por conexão nativa; passar somente eventos áudio/texto serializados no bridge, encerrar microfone/socket em `stopLive()` e ciclo de vida da Activity.
- [ ] Implementar contador mensal local de tokens/minutos e preferências de teto; avisos em 80%, bloqueio configurável em 100%.
- [ ] Rodar testes Kotlin e frontend; testar fala e texto em dispositivo, desconexão durante Live e chave ausente/revogada.

### Task 5: Persistência local de conversa, memória, diário e agenda

**Files:**
- Create: `android/app/src/main/kotlin/br/com/jonesmoraes/ultron/data/UltronDatabase.kt`, entidades/DAOs/repos por categoria, `LocalConversationRepository.kt`
- Modify: `AndroidManifest.xml`, frontend adapters para memória/diário/agenda
- Test: `LocalDataRepositoryTest.kt`, `LocalDataMigrationTest.kt`

**Interfaces:** `LocalDataRepository` implementa operações tipadas para criar, listar, atualizar e remover registros; cada entidade tem ID estável, `updatedAt` e versão local.

- [ ] Escolher mecanismo documentado de criptografia em repouso compatível com Room/SQLite e rotação/backup do Keystore; não rotular o banco como criptografado antes de validar.
- [ ] Criar migrações versionadas e testes de persistência entre reinicialização, atualização de esquema e corrupção/erro de chave.
- [ ] Implementar repositórios locais para memória, diário, conversa e agenda no primeiro escopo; manter todos fora da fila cloud por padrão.
- [ ] Verificar que backup Android continua desativado e que exportação local futura não inclui chaves/tokens.
- [ ] Validar criar/editar/excluir, fechar/reabrir e funcionar sem rede e sem PC.

### Task 6: Permissões e ações disponíveis no Android

**Files:**
- Create: `android/app/src/main/kotlin/br/com/jonesmoraes/ultron/platform/AndroidCapabilityGateway.kt`, `PermissionCoordinator.kt`, `ActionConfirmation.kt`
- Modify: `AndroidManifest.xml`, `MainActivity.kt`, `PairingActivity.kt`, frontend capability labels
- Test: `PermissionCoordinatorTest.kt`, `AndroidCapabilityGatewayTest.kt`, instrumented tests de permissão

**Interfaces:** `AndroidCapabilityGateway.getCapabilities(): PlatformCapabilities`, `execute(action: AndroidAction, input: ActionInput): ActionResult`; ações que enviam dados/afetam terceiros exigem objeto de confirmação com destino e conteúdo exatos.

- [ ] Testar microfone/câmera ausentes, permissão negada, revogação em Settings e novo pedido; pedir acesso só ao iniciar a função.
- [ ] Implementar áudio, seleção/compartilhamento via seletor do sistema e câmera somente para QR no marco de sincronização.
- [ ] Exigir confirmação visível para enviar mensagem/e-mail, compartilhar, publicar, ligar, alterar agenda e encaminhar ação ao PC; leituras locais permanecem somente leitura.
- [ ] Fazer build debug e testar permissões aceitas/negadas no Android; conferir que áreas não migradas explicam a limitação sem erro silencioso.

### Task 7: Fechar matriz de paridade e documentação de distribuição

**Files:**
- Create/Modify: `docs/PARITY-GAP.md`, `docs/ANDROID-APK.md`
- Test: checklist funcional manual referenciado nos documentos

- [ ] Comparar cada ferramenta em `elo_tools.py` e cada tela/ação do frontend com categorias v4; dar status e marco para 100% das entradas.
- [ ] Separar Android nativo, compartilhado por nuvem, encaminhado ao Windows, incompatível e ainda não migrado.
- [ ] Atualizar instruções de APK debug e explicar dependências que seguem Windows-only.
- [ ] Build final debug, testes Python e Node exigidos pelo `AGENTS.md`; anexar resultados reais à documentação de revisão.

---

## Review Focus tests

- PC desligado: teste instrumentado abre app empacotado, envia texto e reabre diário sem rede local.
- Segredo ausente/revogado: gateway retorna evento de configuração/autorização, nunca valor da chave.
- Permissões negadas: UI continua utilizável e explica a capacidade desativada.
- Quota ultrapassada: nenhuma chamada de rede é aberta para a modalidade bloqueada.
- Desconexão Live: socket, captura de áudio e nós de áudio são encerrados e conversa local permanece intacta.
