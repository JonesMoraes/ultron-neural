# ULTRON Android independente — desenho v4

**Status:** proposta para revisão; ainda sem aprovação para implementar.
**Base:** v3 (2026-12-04), com as lacunas apontadas na revisão.
**Itens marcados "a verificar"** são afirmações que dependem de documentação ou de inspeção do repositório e não foram confirmadas. Não devem orientar implementação antes da verificação.

---

## 1. Objetivo e definição de sucesso

Criar um APK que funcione com internet mesmo quando o PC Windows estiver desligado. Android e Windows operam separadamente. Quando ambos estiverem online e vinculados à mesma conta, podem sincronizar as categorias escolhidas pelo usuário e encaminhar ações compatíveis com cada aparelho.

O APK atual é um contêiner WebView que depende de uma URL hospedada pelo PC e das APIs de `ws_server.py`. O primeiro passo é remover essa dependência do fluxo principal.

**Primeiro marco:** com o Windows desligado, instalar e abrir o APK, configurar uma chave Gemini própria do usuário, conversar por texto e voz, manter memória e diário locais, e fechar e reabrir o app sem perder dados.

**Objetivo final:** cobrir as funções compatíveis com Android e oferecer as funções exclusivas do Windows por encaminhamento seguro quando o PC estiver conectado. Não se promete executar ações do Windows com o PC desligado.

## 2. Abordagem escolhida

Hospedar apenas uma camada pequena de identidade e sincronização no Cloudflare Free. O Android chama a API Gemini diretamente com uma chave BYOK guardada no aparelho. O servidor Python e as ferramentas Windows continuam locais no PC.

Não se tenta publicar o monólito Python, que inclui dependências e ações específicas do Windows. A hospedagem não armazena nem recebe chaves Gemini. IA e sincronização são serviços separados.

## 3. Arquitetura

### 3.1 Responsabilidades separadas

A interface conversa com três componentes independentes:

- **`ConversationGateway`:** texto, voz em tempo real, histórico da conversa e ciclo de chamadas de função no cliente.
- **`PlatformCapabilityGateway`:** ferramentas disponíveis em cada plataforma, com permissões e capacidades próprias.
- **`SyncRepository`:** envio e recebimento de registros no Cloudflare, com fila local, estado de conexão e resolução de conflitos. Nunca é necessário para conversar.

No Windows, `ConversationGateway` e as ferramentas locais continuam no backend Python atual. No Android, o gateway usa a integração nativa com Gemini e as ferramentas Android.

A interface web compilada é empacotada no APK; não é carregada do PC. O frontend atual faz chamadas diretas a várias rotas `/api` e WebSockets. A primeira etapa faz o inventário dessas chamadas e cria um adaptador por função. Funções sem suporte móvel aparecem como indisponíveis com o motivo exibido, nunca falham em silêncio.

### 3.2 Android independente

- Kotlin como contêiner nativo; frontend compilado empacotado no APK.
- Chamadas ao Gemini a partir da camada Android, sem `localhost`, portas do PC ou credenciais no pacote.
- **Modelos:** os nomes citados em versões anteriores (texto `gemini-3.7-flash`, voz Live `gemini-3.8-live` via `v1beta`, e "fallbacks aprovados") são **a verificar** na documentação oficial da API. Os fallbacks devem ser listados explicitamente antes da etapa 2.
- **Chave BYOK:** digitada pelo usuário, guardada no Android Keystore. Não é sincronizada, não entra no código-fonte, não aparece em logs e não vai para o APK.
- **Transporte da chave na voz:** se a API Live oferecer tokens efêmeros para a sessão, o app usa token efêmero e nunca a chave principal. **A verificar** na documentação atual. Se não houver, o documento deve registrar que a chave trafega no cliente durante a sessão e avaliar a necessidade de um proxy.
- **Limite de exposição:** um aparelho comprometido em tempo de execução pode expor a chave. O usuário deve poder removê-la no app e revogá-la no painel do provedor.
- **Teto de uso local (restaurado):** contador mensal de tokens e de minutos de voz, com aviso ao usuário ao atingir 80% e bloqueio configurável ao atingir 100%. Os números-limite são definidos pelo usuário. Não há promessa de custo zero.
- **Armazenamento:** banco local em área privada. Antes de chamar o armazenamento de "criptografado", escolher e documentar o mecanismo; a chave do banco fica protegida pelo Keystore.
- **Backup do Android:** `android:allowBackup="false"` no manifesto, ou exclusão explícita dos arquivos sensíveis via regras de backup. Motivo: backup automático pode levar o banco local para fora do aparelho, e as chaves do Keystore não são restauradas com ele.
- **Permissões:** solicitadas somente quando a função é acionada. Microfone para voz. Arquivos e compartilhamento por seletor do sistema. Câmera apenas para pareamento por QR no marco de sincronização, com código copiável como alternativa.

### 3.3 Segurança de ferramentas e injeção de instruções (novo)

Conteúdo externo (e-mails, documentos, páginas, mensagens recebidas) pode conter instruções maliciosas que induzam o modelo a usar ferramentas. Portanto:

- Conteúdo vindo de fora é tratado como dado, não como instrução. Essa regra vai no prompt do sistema, mas **não é a proteção principal**.
- A proteção principal é a confirmação na interface, que não depende do modelo. Qualquer ação que **saia do aparelho ou tenha efeito externo** exige que o usuário toque em confirmar, mostrando exatamente o conteúdo que será enviado ou executado.
- Lista de ações com confirmação obrigatória no Android (primeiro marco): enviar mensagem ou e-mail; compartilhar arquivo; publicar; iniciar ligação; alterar agenda; enviar pedido ao PC.
- Ações de leitura local (consultar memória ou agenda, por exemplo) não exigem confirmação, mas não podem alterar nada.
- Nenhuma ferramenta recebe permissão para executar ação em outro aplicativo sem o usuário ter habilitado essa ferramenta explicitamente.

### 3.4 Cloudflare Free

- **Workers:** identidade, cadastro e revogação de aparelhos, e sincronização.
- **D1:** registros compartilhados, particionados pela identidade obtida de token validado no servidor. Nunca confiar em `owner_id` enviado pelo cliente.
- **Durable Objects:** só se a sincronização ou o encaminhamento exigirem canal em tempo real. **A verificar:** limites e tipos disponíveis no plano Free antes do deploy.
- O serviço não chama Gemini e não guarda chaves de provedores.
- Permanece no plano Free, sem faturamento habilitado. Ao atingir cota, operações falham com erro claro e os clientes continuam em modo local. Não há upgrade automático.
- **A verificar:** limites atuais de Workers, D1 e Durable Objects.

### 3.5 Windows e encaminhamento de ações

- `ws_server.py`, o cofre DPAPI e as ferramentas existentes continuam funcionando sem Cloudflare.
- A sincronização é um componente do ciclo de vida do servidor desktop, sem processo residente separado que possa ficar órfão.
- O PC mantém conexão autenticada ao serviço quando está online. Um pedido do Android é validado e apresentado ao agente local. A nuvem nunca recebe shell, credenciais nem acesso direto ao computador.
- **Lista positiva do primeiro marco (proposta):**
  1. Ler a lista de aplicativos em execução (somente leitura, sem confirmação).
  2. Abrir uma URL no navegador padrão (confirmação no PC).
  3. Exibir uma notificação no PC (confirmação no PC, pode ser desabilitada).
  4. Criar uma nota de texto em uma pasta designada pelo usuário (confirmação no PC).
  5. Mostrar o estado do próprio agente, como última sincronização (somente leitura).
- Fora do primeiro marco: terminal, comandos arbitrários, exclusão, envio de arquivos, alteração de configurações do sistema e instalação de software.
- Cada pedido tem ID idempotente, autor, aparelho de origem e validade de 10 minutos. Pedido vencido, repetido, revogado ou fora da lista é recusado. Toda execução local gera registro de auditoria.

## 4. Identidade, pareamento e autorização

- **Identidade principal proposta:** login Google pelo navegador, com OAuth e PKCE. O servidor deriva o identificador do usuário do token validado, nunca de campos enviados pelo cliente.
- Aparelhos que sincronizam devem pertencer à mesma conta Google. Contas diferentes não compartilham dados automaticamente.
- Pareamento por QR ou código só cadastra um novo aparelho na conta de um aparelho já autorizado. Não é identidade alternativa nem forma de entrar em outra conta. O aparelho existente exibe a confirmação e aprova.
- Código de uso único, entropia adequada, validade de 5 minutos, limite de tentativas e proteção contra repetição.
- Token exclusivo por aparelho, revogável, com escopos mínimos.
- Se o novo aparelho estiver em outra conta, o pareamento é interrompido e o usuário escolhe a conta correta. Contas nunca são mescladas pela posse de um código.
- Tela de aparelhos autorizados: nome, tipo, atividade recente e revogação individual. Revogar invalida as operações futuras daquele token.

## 5. Dados, privacidade e sincronização

| Categoria | Padrão inicial | Sincronização e conflitos |
|---|---|---|
| Memórias | Local; sincronização opt-in | Versão por registro; conflito exige revisão |
| Diário | Local; sincronização opt-in | Entradas append-only; edição cria versão |
| Conversas | Local; sincronização opt-in | Eventos append-only com IDs idempotentes |
| Agenda | Local até opt-in | Versão; conflito exige revisão |
| Preferências não secretas | Opt-in | Versão por registro |
| Chaves, tokens e permissões locais | Nunca sincronizar | Cofre específico de cada dispositivo |

- Cada escrita inclui `operation_id`, versão-base e versão do registro. Repetições são idempotentes. O servidor aceita a escrita somente se a versão-base for a atual.
- Em conflito, as duas versões são mantidas e o usuário decide. Nada é descartado em silêncio.
- Exclusões usam tombstones, para que um aparelho offline não restaure um item apagado.
- **Trânsito:** HTTPS e WSS. **Dispositivo:** mecanismo a definir antes de guardar conteúdo sensível. **E2EE no D1:** decisão aberta. Enquanto não aprovada, diário e conversas ficam somente locais.
- Sem E2EE, o conteúdo sincronizado fica legível para o provedor de hospedagem. Isso deve ser informado no opt-in.
- Antes de habilitar a sincronização: exportação, exclusão de conta e aparelhos, e aviso das categorias enviadas e dos prestadores envolvidos.
- **Base legal:** este documento não declara conformidade. A aplicabilidade da LGPD, a base legal e o mecanismo de eventual transferência internacional precisam de avaliação para a forma real de distribuição. Consentimento não é tratado como única base legal sem essa avaliação.
- **Planos do Gemini:** o plano gratuito pode usar o conteúdo enviado para melhoria de produtos; o plano pago tem termos diferentes. **A verificar** antes do lançamento. Antes de enviar diário, memórias ou conversas, o app informa o modo de conta e permite manter essas categorias locais.
- **Detecção de segredos:** antes de sincronizar, avisar se o conteúdo parecer conter senha ou chave de API.

## 6. Escopo e paridade de funções

O primeiro marco cobre independência do PC, configuração BYOK, texto, voz, estado local e uso seguro das permissões Android. Não representa paridade total.

Antes de declarar o APK equivalente ao ULTRON, produzir uma matriz de todas as ferramentas e telas atuais, incluindo o registro de ferramentas do `elo_tools.py`. Cada item recebe uma situação: **Android nativo**, **compartilhado por nuvem**, **encaminhado ao Windows online**, **não compatível com Android** ou **ainda não migrado**. A matriz define os marcos seguintes e impede ocultar funções ausentes.

Ferramentas Android: voz, câmera quando habilitada, seleção e compartilhamento de arquivos, integrações móveis aprovadas. Ferramentas Windows (controle de janelas, terminal, arquivos locais, automação de desktop, instalador e atualizador) só funcionam com o PC conectado e autorizado.

## 7. Build, distribuição e estado do repositório

- **A verificar antes da etapa 1:** o manifesto referencia ícones `ic_launcher` que podem não existir; o repositório pode não conter `gradlew.bat` nem o JAR do wrapper; uma compilação anterior falhou no linking de recursos. Confirmar com `git status`, `ls` e uma compilação limpa. Não tratar esses pontos como fatos até lá.
- Primeiro distribuir APK **debug** instalável para revisão manual.
- Release exige keystore controlada pelo proprietário, fora do Git, configurada por variáveis ou segredos locais. Keystore e senha nunca são commitados.
- Publicação em loja será decidida separadamente.
- Confirmar `minSdk`, `compileSdk`, `targetSdk`, versões de AGP, Gradle e JDK na etapa de build, conforme a plataforma vigente.

## 8. Etapas e critérios de aceite

1. **Base compilável:** wrapper Gradle oficial, ícones, manifesto (incluindo `allowBackup`) e permissões. Corrigir os erros revelados pela compilação. *Aceite:* `assembleDebug` gera APK instalável em Android limpo.
2. **Uso sem Windows:** frontend empacotado, BYOK no Keystore, transporte de voz verificado, texto, voz, armazenamento local e teto de uso. *Aceite:* PC desligado durante toda a sessão; fechar e reabrir preserva o estado; a chave não aparece em logs nem no APK descompilado.
3. **Paridade móvel básica:** permissões e ferramentas Android, com confirmação para as ações da seção 3.3. *Aceite:* cada permissão é pedida no momento certo; negar ou revogar não trava o app; ações com efeito externo só executam após confirmação; limitações visíveis.
4. **Sincronização segura:** Worker, D1, login, tokens por aparelho, opt-ins, fila offline, exportação, exclusão e conflitos. *Aceite:* isolamento entre contas testado automaticamente; replay e token revogado recusados; cota excedida mantém dados locais e não gera cobrança.
5. **Windows conectado:** sincronização no ciclo de vida do servidor e lista positiva local. *Aceite:* PC desligado não bloqueia o Android; ação fora da lista, vencida ou sem confirmação é recusada; fila vencida não executa ao voltar.
6. **Paridade total:** fechar cada item compatível da matriz antes de chamar o APK de equivalente. Ferramentas do Windows ficam marcadas como encaminhadas ao PC.

## 9. Decisões para aprovação

1. Login Google pelo navegador e regra de mesma conta para aparelhos sincronizados?
2. Sincronização por categoria, com conversas e diário locais por padrão?
3. Para sincronizar diário e conversas: exigir E2EE com frase de recuperação, ou aceitar armazenamento legível no Cloudflare mediante opt-in explícito?
4. Distribuição primeiro por APK manual, com decisão sobre loja depois?
5. Quais ações de ferramenta do Android exigem confirmação além da lista da seção 3.3?
6. A lista positiva do Windows (seção 3.5) está adequada para o primeiro marco?

Após aprovação, preparar um plano detalhado por etapa antes de alterar o código do produto.
