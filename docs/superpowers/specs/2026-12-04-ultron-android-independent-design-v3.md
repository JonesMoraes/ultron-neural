# ULTRON Android independente — desenho v3

**Status:** proposta para revisão; ainda sem aprovação para implementar.
**Base:** correções da v2 e revisão técnica subsequente.

## 1. Objetivo e definição de sucesso

Criar um APK que funcione com internet mesmo quando o PC Windows estiver desligado. Android e Windows podem operar separadamente; quando ambos estiverem online e vinculados, podem sincronizar dados escolhidos pelo usuário e encaminhar ações compatíveis com cada aparelho.

O APK atual é um contêiner WebView que depende de uma URL hospedada pelo PC e das APIs de `ws_server.py`. O primeiro objetivo, portanto, é remover essa dependência para o fluxo principal de uso.

**Primeiro marco:** com o Windows desligado, instalar e abrir o APK, configurar uma chave própria do usuário, conversar por texto e voz, manter memória e diário locais, fechar e reabrir o app sem perder os dados.

**Objetivo final:** cobrir as funções compatíveis com Android e oferecer as funções exclusivas do Windows por encaminhamento seguro quando o PC estiver conectado. Não se promete executar ações de Windows com o PC desligado.

## 2. Abordagem escolhida

Hospedar apenas uma camada pequena de identidade e sincronização no Cloudflare Free. O Android chama a API Gemini diretamente com uma chave BYOK do usuário, armazenada no aparelho. O servidor Python e as ferramentas Windows continuam locais no PC.

Isso evita tentar publicar o monólito Python, que inclui dependências e ações específicas do Windows. A hospedagem não armazena nem recebe chaves Gemini. A IA e a sincronização são serviços separados.

## 3. Arquitetura

### 3.1 Responsabilidades separadas

Não usar uma única abstração de transporte para responsabilidades distintas. A interface do app conversa com três serviços separados:

- **`ConversationGateway`:** texto, voz em tempo real, histórico de conversa e ciclo de function calling do cliente.
- **`PlatformCapabilityGateway`:** ferramentas disponíveis no Android ou no Windows; cada plataforma declara capacidades e permissões próprias.
- **`SyncRepository`:** envio e recebimento de registros no Cloudflare; tem fila local, estado de conexão e resolução de conflitos.

No Windows, `ConversationGateway` e as ferramentas locais continuam usando o backend Python atual. No Android, o gateway usa a integração nativa com Gemini e ferramentas Android. `SyncRepository` pode operar nos dois clientes e nunca é necessário para conversar quando o dispositivo está online.

A interface web compilada será incluída no APK, sem carregar uma página do PC. O frontend atual tem chamadas diretas a muitas rotas `/api` e WebSockets; a primeira etapa fará inventário dessas chamadas e criará adaptadores por função. Telas e funções sem suporte móvel serão identificadas como indisponíveis, em vez de falharem silenciosamente.

### 3.2 Android independente

- Manter Kotlin como contêiner nativo e empacotar o frontend compilado no APK.
- Integrar o fluxo Gemini no app Android, sem `localhost`, portas do PC ou credenciais embutidas no pacote.
- Seguir os invariantes do projeto para modelos e API: texto `gemini-3.7-flash` com fallbacks aprovados; voz Live `gemini-3.8-live` via `v1beta`.
- A chave BYOK é digitada pelo usuário e protegida em repouso pelo Android Keystore. Ela não é sincronizada, inserida no código-fonte, registrada em logs nem incluída no APK. Como a chave precisa ser usada pelo app, um aparelho comprometido ainda pode expô-la em tempo de execução; o usuário deve poder removê-la e revogá-la no provedor.
- Guardar estado local em armazenamento privado. Para dados sensíveis, escolher e documentar um mecanismo de criptografia de banco antes de declarar Room/SQLite como “criptografado”. Uma chave local deve ser protegida pelo Keystore.
- Solicitar microfone, câmera e acesso a arquivos somente quando a função correspondente for acionada. O uso da câmera fica limitado ao pareamento por QR no marco de sincronização; fornecer também código copiável para acessibilidade e aparelhos sem câmera.

### 3.3 Cloudflare Free

- **Workers:** API de identidade, cadastro/revogação de aparelhos e sincronização.
- **D1:** registros compartilhados, particionados por uma identidade obtida de token validado no servidor. Nunca confiar em `owner_id` enviado pelo cliente.
- **Durable Objects:** adicionar somente se a sincronização ou o encaminhamento de ações realmente exigir canal em tempo real. Usar o backend SQLite disponível no plano Free e verificar cotas vigentes antes do deploy.
- O serviço não chama Gemini e não guarda chaves de provedores.
- Permanecer no plano Free e sem faturamento habilitado. Ao atingir cota, operações devem falhar claramente e os clientes devem continuar em modo local; não fazer upgrade automático.
- O uso do Gemini é separado da hospedagem: pode depender de cotas gratuitas, modelo e modalidade da conta. Não prometer custo zero para IA.

### 3.4 Windows e encaminhamento de ações

- Manter o `ws_server.py`, o cofre DPAPI e as ferramentas existentes funcionando localmente, mesmo sem Cloudflare.
- Adicionar a sincronização como componente gerenciado pelo ciclo de vida existente do servidor desktop, sem criar um processo residente independente que possa ficar órfão.
- O PC mantém conexão autenticada ao serviço quando estiver online. Um pedido do Android é validado e apresentado ao agente local; a nuvem não recebe shell, credenciais nem acesso direto ao computador.
- Começar com uma lista positiva pequena de ações reversíveis. Comandos arbitrários, terminal, exclusão e envio de arquivos ficam fora do primeiro marco. Ações de risco precisam de confirmação no PC.
- Pedidos têm ID idempotente, autor, aparelho de origem e validade curta (proposta: 10 minutos). Pedido vencido, repetido, revogado ou não listado é recusado. Toda execução local gera auditoria.

## 4. Identidade, pareamento e autorização

- **Identidade principal proposta:** login Google pelo navegador com OAuth e PKCE. O servidor valida a identidade e deriva o identificador do usuário do token validado, não de campos do cliente.
- Android e Windows que sincronizam a mesma conta devem pertencer à mesma identidade Google. Contas diferentes não compartilham dados automaticamente.
- Pareamento por QR/código é somente um método de cadastrar um novo aparelho na conta de um aparelho já autorizado; não é uma identidade alternativa nem forma de entrar em outra conta. O aparelho existente exibe a confirmação e aprova a inclusão.
- Código de uso único, entropia adequada, validade curta, limite de tentativas e proteção contra repetição. O token emitido é exclusivo do aparelho, revogável e com escopos mínimos.
- Se o novo aparelho estiver logado em outra conta, interromper o pareamento e pedir que o usuário escolha a conta correta. Nunca mesclar contas pela posse de um código.
- Tela de aparelhos autorizados mostra nome, tipo, atividade recente e revogação individual. A revogação invalida futuras operações daquele token.

## 5. Dados, privacidade e sincronização

| Categoria | Padrão inicial | Sincronização e conflitos |
|---|---|---|
| Memórias | Local; sincronização opt-in | Versão por registro; conflito exige revisão |
| Diário | Local; sincronização opt-in | Entradas append-only; edição cria versão |
| Conversas | Não sincronizar por padrão | Opt-in; eventos append-only com IDs idempotentes |
| Agenda | Local até opt-in | Controle de versão; conflito exige revisão, sem último-a-escrever silencioso |
| Preferências não secretas | Opt-in | Versão por registro |
| Chaves, tokens e permissões locais | Nunca sincronizar | Cofre específico de cada dispositivo |

O cliente mantém alterações pendentes em fila local. Cada escrita inclui `operation_id`, versão-base e versão do registro; repetição é idempotente. O servidor aceita a escrita se a versão-base ainda for atual. Em conflito, mantém ambas as versões e pede decisão, sem descartar dados silenciosamente. Exclusões usam tombstones para que um aparelho offline não restaure um item apagado.

**Criptografia em trânsito:** HTTPS/WSS. **Criptografia no dispositivo:** mecanismo local a definir antes de guardar conteúdos sensíveis. **Criptografia ponta a ponta no D1:** decisão aberta; enquanto não aprovada, diário e conversas permanecem somente locais por padrão. Se o conteúdo for sincronizado sem E2EE, deixar claro que o provedor de hospedagem pode processá-lo.

Antes de habilitar sincronização, oferecer exportação, exclusão da conta/aparelhos e aviso das categorias enviadas e dos prestadores envolvidos. A seção jurídica não declara conformidade: a aplicabilidade da LGPD, a base legal e o mecanismo para eventual transferência internacional precisam ser avaliados para a forma real de distribuição e operação. Consentimento não será declarado como única base legal sem essa avaliação.

O plano Gemini gratuito pode usar conteúdo enviado para melhoria de produtos; o plano pago tem termos diferentes. Antes de enviar diário, memórias ou conversas, informar o modo de conta e permitir manter essas categorias locais. Os modelos, termos e preços devem ser verificados novamente antes do lançamento.

## 6. Escopo e paridade de funções

O primeiro marco cobre independência do PC, configuração BYOK, texto, voz, estado local e uso seguro das permissões Android. Ele não representa paridade total.

Antes de declarar o APK equivalente ao ULTRON, produzir uma matriz das ferramentas e telas atuais (incluindo o registro de ferramentas do `elo_tools.py`) com uma destas situações: **Android nativo**, **compartilhada por nuvem**, **encaminhada ao Windows online**, **não compatível com Android** ou **ainda não migrada**. Essa matriz define os marcos seguintes e impede ocultar funções ausentes.

Ferramentas Android incluem voz, câmera quando habilitada, seleção/compartilhamento de arquivos e integrações móveis aprovadas. Controle de janelas, terminal, arquivos locais do PC, automação desktop, instalador e atualizador Windows só existem via PC conectado e autorizado.

## 7. Build, distribuição e limites do projeto atual

- O módulo Android atual não compila hoje: o manifesto referencia ícones `ic_launcher` que não existem. O repositório também não contém `gradlew.bat` nem o JAR do wrapper; a documentação de build precisa ser corrigida.
- A compilação anterior chegou a falhar em linking de recursos antes de completar validação Kotlin. Depois de corrigir os ícones, compilar novamente e corrigir erros de Kotlin/API que surgirem.
- Primeiro distribuir um APK **debug** instalável para revisão manual. Release exige keystore de assinatura controlado pelo proprietário, fora do Git, configurado por variáveis/segredos locais. Não embutir nem commitar keystore ou senha. A publicação em loja será decidida separadamente.
- Confirmar `minSdk`, `compileSdk`, `targetSdk`, AGP, Gradle e compatibilidade com JDK 17 na etapa de build, usando exigências da plataforma vigentes quando a distribuição for escolhida.

## 8. Etapas e critérios de aceite

1. **Base compilável:** wrapper Gradle oficial, ícones, manifest e permissões; corrigir os demais erros de compilação revelados. Aceite: `assembleDebug` gera APK instalável em Android limpo.
2. **Uso sem Windows:** frontend empacotado, configuração BYOK, conversa de texto, voz e armazenamento local. Aceite: PC desligado durante toda a sessão; fechar/reabrir preserva o estado; nenhuma credencial de usuário aparece em logs ou no APK distribuído.
3. **Paridade móvel básica:** permissões e ferramentas Android, além de UX móvel. Aceite: cada permissão é solicitada no momento certo, negada/revogada sem travar o app; suportes e limitações estão visíveis.
4. **Sincronização segura gratuita:** Worker/D1, login, tokens por aparelho, opt-ins, fila offline, exportação/exclusão e conflitos. Aceite: isolamento entre contas testado; replay e token revogado recusados; cota excedida mantém dados locais e não gera cobrança/upgrades.
5. **Windows conectado:** sincronização no ciclo de vida do servidor e allowlist local de ações. Aceite: PC desligado não bloqueia Android; ação fora da lista, vencida ou sem confirmação é recusada; PC desligado não executa fila vencida ao voltar.
6. **Paridade total:** comparar a matriz de capacidades e fechar cada item compatível com Android antes de chamar o APK de equivalente. Ferramentas próprias do Windows ficam claramente marcadas como encaminhadas ao PC.

## 9. Decisões restantes para aprovação

1. Confirmar login Google pelo navegador e regra de mesma conta para dispositivos sincronizados?
2. Aprovar sincronização por categoria com conversas/diário locais por padrão?
3. Para sincronizar diário e conversas, exigir criptografia ponta a ponta com frase de recuperação, ou aceitar que o provedor Cloudflare armazene o conteúdo legível mediante opt-in explícito?
4. Distribuir primeiro por instalação manual para revisão; decidir publicação na loja depois?

Após a revisão e aprovação deste desenho, preparar um plano detalhado por etapa antes de alterar o código do produto.
