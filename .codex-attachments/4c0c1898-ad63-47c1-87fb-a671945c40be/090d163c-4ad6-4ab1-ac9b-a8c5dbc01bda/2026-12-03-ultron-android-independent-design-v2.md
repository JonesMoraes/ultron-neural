# ULTRON Android independente — desenho (v2)

**Status:** proposta revisada para aprovação; nenhuma implementação iniciada.
**Base:** `2026-12-03-ultron-android-independent-design.md` (v1).
**Principais mudanças da v2:** resolução de contradições entre seções, modelo de ameaça para ações no PC, privacidade e LGPD, regras de sincronização definidas, camada de transporte única, critérios de aceite e perguntas abertas explícitas.

---

## 1. Intenção

Criar um APK que continue útil quando o computador Windows estiver desligado, usando a internet para falar com o provedor de IA. Quando os dois aparelhos estiverem online, Android e Windows sincronizam dados e encaminham ações compatíveis com cada plataforma.

O APK atual não atende a isso: `MainActivity` carrega uma URL do PC pareado, e a interface depende das APIs HTTP e WebSocket do `ws_server.py`.

**Critério de sucesso do primeiro marco:** com o PC desligado e o celular em modo avião desativado, o usuário conversa por texto e voz, lê e escreve memórias e diário, e nada se perde ao reconectar o PC.

## 2. Abordagens consideradas

1. **Backend online compartilhado.** Hospedar toda a aplicação Python. Descartada: depende de ferramentas exclusivas do Windows e não roda de forma confiável em hospedagem gratuita.
2. **Android com IA direta no provedor e estado sincronizado.** APK chama o Gemini diretamente; um serviço pequeno na Cloudflare sincroniza dados entre os aparelhos. **Escolhida.**
3. **Backend Python gratuito em hospedagem tradicional.** Descartada: serviço gratuito adormece, acorda com atraso e não mantém arquivos locais.

**Ajuste em relação à v1:** a opção 2 dizia "chamar o Gemini diretamente, mantendo as chaves no aparelho". Isso só é seguro no modelo **BYOK** (*bring your own key*): o usuário informa a própria chave no primeiro uso, e ela fica no Android Keystore. **Nenhuma chave pode ser embutida no APK**, porque chaves dentro de um APK são extraíveis por qualquer pessoa que o baixe.

## 3. Arquitetura

### 3.1 Camada de transporte única (novidade)

A interface web é a mesma nos dois clientes, mas o endereço de comunicação muda. Para evitar duas bases de código divergentes, a interface fala apenas com uma interface `Transporte` com três implementações:

- `TransporteLocal`: HTTP/WebSocket para o `ws_server.py` (Windows e, opcionalmente, rede local).
- `TransporteGemini`: Android chama o Gemini diretamente (texto e voz em tempo real).
- `TransporteSync`: Cloudflare, usado apenas para sincronizar dados e encaminhar ações ao PC.

A interface nunca referencia `localhost`. Ações exclusivas do Windows aparecem desabilitadas quando o PC não está disponível, com o motivo exibido.

### 3.2 Android

- Aplicativo Kotlin nativo como contêiner; interface web compilada e empacotada no APK.
- Chamadas ao Gemini a partir da camada Android, com chave BYOK guardada no Android Keystore.
- Armazenamento local (Room/SQLite criptografado) para memórias, diário, conversas e fila de sincronização.
- Permissões solicitadas somente quando a função for usada: microfone (voz), seletor de arquivos e compartilhamento. **Câmera fica fora do primeiro marco** até haver caso de uso definido (v1 não explicava para que serviria).
- Versão mínima de Android e `targetSdk` definidos na etapa 1 conforme exigências atuais da loja de aplicativos, se houver publicação.

### 3.3 Serviço de sincronização (Cloudflare)

- Workers Free para API de autenticação, pareamento e sincronização.
- D1 para registros sincronizados; Durable Objects apenas se for necessário tempo real. Antes de adotar, verificar nos limites atuais se o plano gratuito inclui o tipo de Durable Object escolhido.
- Toda leitura e escrita valida o proprietário (`owner_id`) do token antes de executar.
- **Não guardar chaves Gemini no serviço.**
- Ao atingir cota gratuita, o serviço retorna erro explícito; o cliente entra em modo local e nunca migra automaticamente para plano pago.
- Região dos dados: a Cloudflare processa globalmente. Ver seção 5 (LGPD).

### 3.4 Windows

- `ws_server.py` e ferramentas locais permanecem como estão.
- Um agente de sincronização separado do servidor local (processo próprio) conversa com o serviço Cloudflare. Assim, o funcionamento local não depende da nuvem e a nuvem não recebe acesso às dependências Windows.
- O agente só executa ações que estejam na **lista de permissões** (seção 4.2) e somente com o PC ligado e o usuário logado.

## 4. Dados, sincronização e segurança

### 4.1 O que sincroniza

| Dado | Sincroniza? | Regra de conflito |
|---|---|---|
| Memórias | Sim | Versão por registro; conflito abre revisão manual |
| Diário | Sim | Append-only por entrada; edições criam nova versão |
| Conversas | Sim, com opção de desligar | Append-only |
| Agenda | Sim | Último a escrever vence, com aviso ao usuário |
| Preferências não secretas | Sim | Último a escrever vence |
| Chaves de API, tokens, permissões locais | **Não** | Nunca saem do dispositivo |

### 4.2 Ações encaminhadas ao PC (novidade, crítica)

Um celular roubado ou um token vazado não pode controlar o computador. Regras obrigatórias:

- **Lista de permissões fechada:** só ações cadastradas podem ser executadas remotamente. Ações destrutivas (apagar, executar comandos arbitrários, enviar dados) ficam de fora do primeiro marco.
- **Confirmação no PC** para ações de risco médio ou alto, mesmo quando vindas do celular autenticado.
- **Expiração:** ações enfileiradas têm validade curta (por exemplo, 10 minutos). Se o PC voltar depois disso, a ação é descartada e o usuário é avisado.
- **Registro de auditoria** local no PC de cada ação remota, com origem (qual dispositivo).

### 4.3 Pareamento e identidade

A v1 tinha pareamento por código e login Google ao mesmo tempo, sem explicar a relação. Proposta:

- A identidade principal é a **conta Google** (login pelo navegador, OAuth com PKCE, sem armazenar senha).
- Cada aparelho recebe um **token próprio, revogável**, emitido após login. Revogar um aparelho invalida só o token dele.
- O código de pareamento de uso único serve apenas para vincular um aparelho **sem o login Google disponível** no PC (por exemplo, PC com outra conta). Validade: 5 minutos, uso único, limite de tentativas.
- Tela de "aparelhos conectados" com última atividade e botão de revogar.

### 4.4 Privacidade e LGPD (novidade, obrigatória)

Os dados sincronizados são pessoais e sensíveis (diário, conversas, memórias). O usuário está no Brasil, então a LGPD se aplica. Requisitos:

- Consentimento explícito e separado para sincronização e para envio de conversas ao provedor de IA.
- Minimização: sincronizar só o necessário; conversas podem ficar só no aparelho.
- Direitos do titular: exportar todos os dados e apagar a conta, incluindo registros no D1 em prazo definido.
- Transferência internacional: Cloudflare e Google processam dados fora do Brasil. Registrar isso no consentimento.
- **Termos do Gemini:** no plano gratuito, o Google pode usar os dados enviados para melhorar produtos. Verificar a política vigente antes de liberar o modo gratuito para conteúdo pessoal, ou exigir chave de faturamento para o modo com diário e memórias.
- **Criptografia opcional de ponta a ponta:** os registros sincronizados podem ser cifrados no aparelho com chave derivada de uma senha do usuário. Trade-off: o serviço não consegue indexar nem resumir o conteúdo, e perder a senha significa perder os dados sincronizados. **Pergunta aberta** (seção 8).
- Detecção de segredos antes de sincronizar: avisar se uma mensagem parecer conter senha ou chave de API.

### 4.5 Modo offline e reconexão

- Gravações vão para uma fila local persistente, com identificador e versão.
- Ao reconectar, a fila é enviada em ordem; o servidor aceita a escrita somente se a versão base for a atual (escrita condicional). Caso contrário, o registro entra em conflito e nada é sobrescrito em silêncio.

## 5. Escopo

**Objetivos do primeiro marco:** APK utilizável sem Windows; chat por texto e voz com internet; memórias e diário locais; sincronização opcional e bidirecional; pareamento e revogação; primeiros recursos nativos do Android.

**Limites de plataforma:** controle de janelas, terminal, arquivos do PC e automação de desktop só funcionam via agente Windows com o PC online. O APK não executa nada disso por conta própria.

**Fora do primeiro marco:** hospedar o backend desktop; sincronizar chaves de API; IA sem internet; plano pago automático; câmera; ações destrutivas remotas.

## 6. Restrições e custos

- Limites gratuitos da Cloudflare (Workers, D1, Durable Objects) mudam com o tempo. Conferir na documentação antes da etapa 4.
- Gemini não tem custo zero garantido: cotas gratuitas são limitadas e o uso de voz em tempo real costuma ser mais caro. Definir teto de uso mensal no cliente (contador local com aviso).
- Cloudflare gratuita e Gemini gratuito precisam ser tratados como "pode parar". A interface deve mostrar o estado de cota, não apenas falhar.

## 7. Etapas e critérios de aceite

1. **Base Android compilável.** Wrapper Gradle, ícones, `minSdk`/`targetSdk`, assinatura de release, regras do R8. *Aceite:* `assembleRelease` gera APK assinado instalável em aparelho limpo.
2. **Experiência independente com texto.** Chave BYOK no Keystore, chat por texto com Gemini, memórias e diário locais, transporte única implementada. *Aceite:* funciona com PC desligado e modo avião desligado; chave não aparece em logs nem no APK descompilado.
3. **Voz e recursos do telefone.** Voz em tempo real, seletor de arquivos, compartilhamento. *Aceite:* latência e custo medidos em uso real de 30 minutos.
4. **Serviço Cloudflare.** Login Google, tokens por aparelho, pareamento de fallback, D1 com escrita condicional, exportação e exclusão de dados. *Aceite:* teste de isolamento (um usuário não lê dados de outro) automatizado; revogação surte efeito em até um minuto.
5. **Agente Windows.** Sincronização, lista de permissões, confirmação, expiração e auditoria. *Aceite:* ação de lista negra é recusada; ação expirada não executa; PC offline não quebra o uso local.
6. **Validação final.** Build APK, testes de reconexão com conflito proposital, consumo de cota gratuita, comportamento com cada dispositivo desligado.

## 8. Perguntas abertas para aprovação

1. Aprovar a abordagem Cloudflare + BYOK com Gemini chamado diretamente do Android?
2. Login Google pelo navegador: confirmar que esta é a escolha (a v1 cita "preferência anterior" sem detalhar; não encontrei a origem nos registros disponíveis).
3. Criptografia ponta a ponta opcional: sim ou não para o primeiro marco?
4. Distribuição: APK por instalação manual ou publicação na loja? Isso muda requisitos de `targetSdk` e de políticas.
5. Modo gratuito do Gemini pode receber diário e memórias, ou esses dados exigem chave com faturamento?
6. Conversas devem sincronizar por padrão ou ficar só no aparelho?

Após aprovação das perguntas acima, preparar o plano de implementação detalhado por etapa antes de alterar o produto.
