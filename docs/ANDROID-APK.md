# ULTRON Neural — APK Android

## Migração independente do Windows

O APK abre um frontend móvel empacotado e não precisa conectar ao servidor do Windows para iniciar. O usuário pode guardar sua chave Gemini neste aparelho, conversar por texto e voz via internet, e manter conversa, memórias e diário no armazenamento local cifrado com AES-GCM e chave Android Keystore.

O primeiro fluxo Android já está implementado, mas a migração total do ULTRON continua em andamento. A voz usa token efêmero Gemini de uso único, restrito à configuração Live, e uma conexão WebSocket nativa. A chave Gemini permanente permanece no código nativo e não é enviada ao JavaScript.

## Build debug

Pré-requisitos verificados: JDK 17, Android SDK com Platform 35, Node.js/npm e Gradle 8.7 pelo wrapper do projeto.

```powershell
cd frontend
npm run build
cd ..\android
.\gradlew.bat assembleDebug
```

APK: `android/app/build/outputs/apk/debug/app-debug.apk`.

O Gradle copia `frontend/dist` para os assets do APK e falha com uma mensagem clara se `frontend/dist/index.html` não existir. O build atual pode mostrar um aviso do AGP 8.5.2, testado oficialmente até `compileSdk 34`, enquanto o projeto usa 35; o aviso não bloqueia a compilação.

## Fluxos disponíveis

- **Chave Gemini:** entrada em diálogo Android protegido, armazenamento `EncryptedSharedPreferences` com Android Keystore, indicador sem expor o valor e remoção no mesmo diálogo.
- **Chat:** chamada HTTPS nativa para os modelos de texto configurados no projeto; mantém as últimas 20 mensagens como contexto.
- **Voz Live:** permissão de microfone pedida somente ao iniciar; token efêmero `uses=1`; `gemini-3.8-live` por `v1beta`; áudio PCM de entrada 16 kHz e saída 24 kHz; parar ao sair da tela/app.
- **Conversa, memórias e diário:** dados cifrados no armazenamento privado Android; criação, edição e exclusão de memórias/diário; chat local reabre junto com o histórico. A agenda já tem categoria de armazenamento local, mas ainda não ganhou tela Android.
- **Uso:** contador local mensal de tokens (usa `usageMetadata` do Gemini, com estimativa de reserva quando não vem no retorno) e segundos de voz. Limites de tokens/minutos são opcionais e definidos pelo usuário; alerta em 80%, bloqueio em 100%. A contagem é uma estimativa de controle do app, não substitui a medição/fatura do provedor.
- **Rede:** Gemini é acessado diretamente pelo aparelho. O Windows pode permanecer desligado. Sem internet ou chave válida, a UI local e os dados continuam acessíveis, mas chamadas ao Gemini não.

## Verificação e limite de validação

Na verificação mais recente, os testes Node passaram (206/206), os testes unitários Kotlin passaram e os testes instrumentados passaram (6/6). O APK foi instalado e aberto no emulador; a navegação da aba Uso, os contadores e os campos de limite mensal foram conferidos visualmente. O fluxo de registros locais e a persistência cifrada entre instâncias do repositório também foram exercitados. Os testes Live verificam o protocolo e a configuração do token; uma conversa real por texto ou voz ainda precisa ser validada com uma chave Gemini do proprietário e conexão de internet, credenciais que não ficam no repositório.

## Ainda não migrado

- UI Android para agenda e ferramentas móveis adicionais, matriz completa de paridade e ferramentas do Windows dentro da conversa nativa. Para operar o desktop, use Conectar ao PC (2.8.4).
- Login, pareamento e sincronização na nuvem, que são marcos posteriores.
- Build de release e assinatura. A keystore de publicação deve pertencer ao responsável, ficar fora do Git e ser configurada separadamente.

Não trate este APK como substituto completo do desktop até esses itens serem concluídos. Recursos exclusivos do Windows continuarão exigindo um PC ligado e autorizado.

## Correção de serialização Android

Requisições de texto e voz agora usam JSONArray explícito nos campos parts e responseModalities, evitando listas Kotlin serializadas como texto no org.json nativo do Android. A validação com a conta Gemini do proprietário continua necessária.

Build local da correção: assembleDebug e 15 testes unitários Android passaram; 214 testes Node passaram. O teste instrumentado de serialização nativa foi acrescentado, mas não executado: não há aparelho/emulador conectado. A assinatura debug local difere do APK fornecido na Área de Trabalho; uma atualização que preserve os dados exige a keystore original. Não desinstale o app com dados importantes para contornar essa diferença.

## APK 2.8.2

versionCode 20802. O indicador usa BuildConfig.VERSION_NAME em vez da versão fixa, permitindo identificar a instalação. Teste de regressão cobre o detalhe INVALID_ARGUMENT no HTTP 400. O erro real da conta ainda depende de reprodução no aparelho.

## 2.8.3 — identidade e memórias

Memórias inclui um botão para preencher Meu perfil. Os registros continuam editáveis e cifrados. Texto e novas sessões de voz recebem a personalidade ULTRON e até 30 memórias recentes (1500 caracteres cada). O diário não é enviado automaticamente. Alterações em memória durante uma sessão de voz entram ao reiniciar a voz. Não há extração automática de fatos da conversa.

## 2.8.4 — acesso ao PC pela internet

`versionCode 20804`. O botão **Conectar ao PC** abre as opções **Ler QR Code**, **Colar link de acesso** e, depois do primeiro vínculo, **Reconectar ao PC**. O modo independente e seus registros locais continuam disponíveis ao voltar ao app.

1. No computador, abra o ULTRON atualizado desta pasta e vá a **Painel de Controle → Acesso remoto**.
2. Selecione **Cloudflare Quick Tunnel**, informe o e-mail autorizado e gere o QR Code. A versão portátil do `cloudflared` pode ficar em `mcp-bundle/cloudflared/cloudflared.exe`, fora do Git; o backend também procura no PATH e nos diretórios de instalação do Windows.
3. No APK, toque em **Conectar ao PC → Ler QR Code** e permita a câmera, ou use **Colar link de acesso**.
4. Confirme o código de e-mail quando solicitado e toque em **Vincular este navegador**. Para testar fora de casa, desligue o Wi-Fi do celular e use os dados móveis.

O computador e o túnel precisam permanecer ligados. O convite dura dez minutos e só pode ser usado uma vez; a sessão vinculada dura até trinta dias, salvo revogação. Reconectar usa a sessão salva enquanto o endereço do túnel continua válido. Se o túnel reiniciar ou a sessão for revogada, gere outro QR Code no computador. Tailscale Funnel também é aceito quando já estiver instalado, autenticado e habilitado no PC.

A conexão abre em uma WebView separada, sem a ponte nativa de chaves ou dados Android. Convites exigem HTTPS, host Cloudflare/Tailscale válido e token; microfone e câmera remotos só são liberados para o computador vinculado e com a permissão Android correspondente. Ao sair para segundo plano, a sessão de áudio do desktop é encerrada; ao voltar, a página do PC é reaberta. O PIN de e-mail pode ser consultado em outro app antes do pareamento sem descartar a tela de entrada.

Build `assembleDebug` e 21 testes unitários Android passaram, incluindo quatro testes da validação de URLs. O fluxo local do gateway também foi testado com pareamento, autenticação, API, WebSockets de voz/eventos e revogação. Não há aparelho conectado por ADB; leitura da câmera, voz e autenticação pelo túnel real no celular ainda precisam de validação no dispositivo.

## 2.8.5 — recuperação do convite e ícone original

`versionCode 20805`. O ícone do launcher agora usa o frame original de 256 × 256 de `ultron.ico`, sem redesenhar a arte. Os pixels do recurso empacotado no APK foram comparados com o original.

A página de vinculação sempre oferece um formulário para colar o link completo ou o código do convite, inclusive quando o endereço chega sem o fragmento após autenticação. O formulário também funciona sem JavaScript; falhas de rede permitem tentar novamente. Uma sessão já vinculada é encaminhada à interface do PC.

O APK reaplica o convite original somente na página de pareamento do mesmo computador. A WebView permite os frames específicos do desafio Cloudflare (`challenges.cloudflare.com`, `about:blank` e `about:srcdoc`) e cookies de terceiros apenas no transporte Cloudflare. Navegações principais para outros hosts e acesso dessas páginas ao microfone/câmera ou à ponte nativa continuam bloqueados. Referência: [requisitos para WebView da Cloudflare](https://developers.cloudflare.com/turnstile/get-started/mobile-implementation/).

Atualize o APK, reinicie o ULTRON atualizado no computador e gere um novo convite. No APK, use **Conectar ao PC → Colar link de acesso**, conclua a verificação do Cloudflare e toque em **Vincular este navegador**. No navegador, se o código não vier preenchido, cole o link completo nesse formulário.

`assembleDebug` e 23 testes unitários Android passaram. Os testes locais do gateway cobrem o formulário sem JavaScript, recuperação de convite, repetição após falha de rede, rejeição de convites de outro host e redirecionamento de sessão já vinculada. Foi acrescentado um teste instrumentado da WebView; sua execução ficou bloqueada pela ausência de dependências AndroidX de teste no cache offline e do driver de aceleração do emulador. O comportamento no aparelho e a autenticação real ainda precisam ser conferidos; não foram marcados como aprovados.

## Validação local — 10/12/2026

A pasta local foi atualizada para `codex/android-independent`, commit `23036c1`. Após `npm run build`, `gradlew.bat --no-daemon assembleDebug testDebugUnitTest` passou: 23 testes, zero falhas, erros ou testes pulados. APK 2.8.5 gerado em `android/app/build/outputs/apk/debug/app-debug.apk`.

O Java 25.0.4 do Android Studio falhou ao carregar o Kotlin do Gradle. O build passou com Temurin 17, baixado da API oficial do Adoptium e conferido por SHA-256. Para repetir neste computador, use as variáveis apenas na sessão do PowerShell:

```powershell
$env:JAVA_HOME = "$env:LOCALAPPDATA\UltronBuildTools\jdk17\jdk-17.0.21.1+2"
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
$env:ANDROID_SDK_ROOT = $env:ANDROID_HOME
cd android
.\gradlew.bat --no-daemon assembleDebug testDebugUnitTest
```

Não havia aparelho ou emulador conectado ao ADB; testes instrumentados, instalação no celular e conversa com credenciais reais não foram executados nesta validação.
