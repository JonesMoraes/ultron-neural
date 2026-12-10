# ULTRON — Identidade e Sincronização Opt-in — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Permitir que dispositivos autorizados na mesma conta sincronizem categorias escolhidas, com fila offline, conflitos explícitos, revogação e limites Free.

**Architecture:** Cloudflare Worker valida identidade e autorização por aparelho, D1 guarda somente os registros permitidos, e o cliente Android mantém a fonte local e fila idempotente. Gemini é chamado diretamente pelo dispositivo; Worker nunca recebe sua chave. Conteúdo sensível permanece local até decisão explícita sobre E2EE.

**Tech Stack:** Cloudflare Workers, D1, OAuth 2.0 Authorization Code + PKCE via navegador, Android Keystore, Kotlin; Durable Objects somente se requisito de entrega em tempo real provar necessidade.

**Spec:** `docs/superpowers/specs/2026-12-04-ultron-android-independent-design-v4.md`; roadmap em `docs/superpowers/plans/2026-12-04-ultron-android-independent-roadmap.md`.

## Global Constraints

- Login/identidade não é baseado em `owner_id` fornecido pelo cliente; validar issuer, audience, assinatura e expiração.
- Dispositivos sincronizados pertencem à mesma conta; tokens são por aparelho, escopo mínimo e revogáveis.
- Nunca armazenar chave Gemini, tokens de provedor ou permissões locais.
- Opt-in por categoria; conflitos preservam as duas versões; exclusões usam tombstones.
- Sem E2EE aprovada, diário/conversas não são aceitos para upload. A tela deve informar que conteúdo não criptografado no cliente é legível pelo serviço.
- Plano Free sem faturamento/upgrade; erro de cota mantém app local e não perde fila.

## Review Focus

- Token de usuário/aparelho inválido, expirado ou com audiência incorreta: `401/403`, sem leitura ou escrita cruzada. Testes Worker.
- Replay de operação: retornar resultado idempotente e não duplicar registro. Teste de `operation_id`.
- Duas escritas com mesma versão-base: preservar conflito e retornar ambas as versões. Teste concorrente D1/repository.
- Cota excedida/offline: preservar operação local pendente e apresentar erro recuperável. Testes de sync client.
- Opt-in revogado ou segredo detectado: barrar upload antes do envio. Teste de policy local.

---

### Gate 0: Aprovar privacidade e identidade antes de dados sensíveis

**Files:**
- Modify: `docs/superpowers/specs/2026-12-04-ultron-android-independent-design-v4.md` e `docs/ANDROID-APK.md` apenas após decisão

- [ ] Registrar se a conta Google é obrigatória e confirma a identidade dos aparelhos.
- [ ] Registrar categorias sincronizáveis por padrão (recomendado: nenhuma) e categorias nunca sincronizadas.
- [ ] Decidir E2EE com frase de recuperação ou manter diário/conversas locais; até lá, Worker rejeita essas categorias.
- [ ] Avaliar base legal, transferência internacional e termos Gemini/Cloudflare para o modelo de distribuição antes do lançamento; não declarar conformidade automática.

### Task 1: Definir contrato e esquema de sincronização

**Files:**
- Create: `cloud/schema/0001_initial.sql`, `cloud/src/contracts.ts`, `cloud/src/policy.ts`
- Test: `cloud/test/schema.test.ts`, `cloud/test/policy.test.ts`

**Interfaces:** `SyncRecord { id, category, operationId, baseVersion, version, payload, deletedAt }`; `SyncRepository.push(records, deviceToken)` e `pull(cursor, deviceToken)` retornam `SyncResult` com `accepted`, `conflicts`, `cursor` e `quotaState`.

- [ ] Criar esquema D1 particionado por `account_id` validado; chave composta impede consulta sem escopo da conta.
- [ ] Limitar categorias por allowlist e payload por tamanho/tipo; rejeitar `api_key`, tokens e categorias não aprovadas.
- [ ] Testar isolamento de conta no esquema/policy, idempotência e conflito de versão-base.

### Task 2: Implementar autenticação e tokens por dispositivo

**Files:**
- Create: `cloud/src/auth.ts`, `cloud/src/devices.ts`, migração de dispositivos, `android/app/src/main/kotlin/br/com/jonesmoraes/ultron/identity/GooglePkceAuth.kt`
- Modify: `android/app/src/main/AndroidManifest.xml` para callback seguro de OAuth, conforme decisão de implementação
- Test: `cloud/test/auth.test.ts`, `cloud/test/device-revocation.test.ts`, `GooglePkceAuthTest.kt`

**Interfaces:** Worker `requirePrincipal(request): Promise<{ accountId: string; deviceId: string; scopes: string[] }>`; Android `signIn(): Flow<AuthState>`, `revokeDevice(deviceId): Result<Unit>`.

- [ ] Implementar OAuth Google com navegador e PKCE; validar token no Worker com checks de issuer, audience, assinatura e expiração.
- [ ] Não usar QR/código como login; usar apenas para parear um aparelho novo a uma conta já autenticada e aprovada.
- [ ] Criar código de pareamento de uso único, expiração 5 min, limite de tentativas e proteção contra replay.
- [ ] Emitir credencial por aparelho com escopos mínimos; listar, revogar e testar que chamadas seguintes são negadas.

### Task 3: Fila offline, conflitos e ações de privacidade

**Files:**
- Create: `android/app/src/main/kotlin/br/com/jonesmoraes/ultron/sync/SyncQueueDao.kt`, `SyncRepository.kt`, `ConflictResolver.kt`, `SecretDetector.kt`
- Modify: `cloud/src/sync.ts`, D1 repository
- Test: `SyncRepositoryTest.kt`, `ConflictResolverTest.kt`, `SecretDetectorTest.kt`, `cloud/test/sync.test.ts`

**Interfaces:** fila persiste `operationId`, versão-base, tentativa e categoria; `ConflictResolver.resolve(local, remote): ConflictState` nunca descarta dados automaticamente.

- [ ] Enfileirar mudanças localmente; repetir com mesmo ID não duplica no Worker/D1.
- [ ] Resolver conflitos exibindo as duas versões; tombstones impedem restauração por aparelho offline.
- [ ] Implementar opt-in/out independente por categoria, exportação e exclusão da conta/dispositivo.
- [ ] Detectar possíveis segredos em texto antes do upload; pedir revisão ou bloquear conforme política definida, nunca enviar silenciosamente.
- [ ] Testar revogação de opt-in, modo offline, quota excedida, exportação e exclusão.

### Task 4: Implantar no plano Free com limites explícitos

**Files:**
- Create: `cloud/wrangler.toml`, `cloud/README.md`, pipeline de testes/deploy sem segredos versionados
- Test: testes locais Worker/D1; teste de deploy controlado separado

- [ ] Confirmar limites atuais de Workers, D1 e eventual Durable Objects no painel/documentação oficial antes da publicação.
- [ ] Não ativar billing; validar comportamento de limite e retorno ao modo local. Não incluir modo de pagamento automático.
- [ ] Usar Durable Objects somente se o fluxo de fila/canal precisar de entrega em tempo real, com ADR demonstrando necessidade.
- [ ] Implantar primeiro em ambiente de desenvolvimento; fazer revisão humana de dados/categorias e política antes de ambiente real.
- [ ] Registrar URL, cota e modo de falha na UI; verificar que Gemini segue direto entre Android e Google.

---

## Review Focus tests

- Contas distintas nunca leem dados umas das outras, ainda que enviem `owner_id` forjado.
- Token revogado, pareamento expirado e código repetido não autorizam novo aparelho/operação.
- Conflito retorna ambas versões e tombstone vence sincronização atrasada sem apagar a versão visível ao usuário.
- Sem rede/cota, dados e operações permanecem no aparelho e não são descartados.
- Com sync desligado, a camada cloud não recebe diário/conversa; com E2EE pendente, essas categorias são recusadas.
