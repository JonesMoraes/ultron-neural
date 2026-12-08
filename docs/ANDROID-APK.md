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

- UI Android para agenda e ferramentas móveis adicionais, matriz completa de paridade e encaminhamento autenticado ao Windows.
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
