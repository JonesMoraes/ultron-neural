# ULTRON Neural — APK Android (Companion do PC)

## Arquitetura

O APK é um shell nativo (Kotlin + WebView) que carrega a mesma interface servida pelo PC
via Tailscale Funnel (`https://<pc>.<tailnet>.ts.net`). O cérebro (Gemini, memória, agenda,
ferramentas do Windows) continua no PC.

## Pré-requisitos

- JDK 17+
- Android Studio (SDK 35, platform-tools, build-tools)
- Tailscale instalado no PC e no celular (opcional no celular — o Funnel é público)
- `tailscale funnel --bg 13028` ativo no PC

## Build do APK

```powershell
cd android
.\gradlew.bat assembleDebug
# APK em app/build/outputs/apk/debug/app-debug.apk
```

Release (assinado):

```powershell
cd android
.\gradlew.bat assembleRelease
# APK em app/build/outputs/apk/release/app-release.apk
```

AAB para a Play Store:

```powershell
cd android
.\gradlew.bat bundleRelease
```

## Pareamento

1. No PC, abra o Painel de Controle → Acesso remoto → selecione "Tailscale Funnel" → Gerar QR Code.
2. No APK, toque em "Escanear QR Code" e aponte para o código.
3. O APK envia o token; o PC mostra "Permitir novo dispositivo?" → confirme.
4. A sessão dura 30 dias e pode ser revogada no painel do PC.

## Permissões

- Microfone e câmera (concedidas no WebView via `WebChromeClient.onPermissionRequest`).
- O app não acessa armazenamento local; anexos usam o seletor de arquivos do sistema.

## Limitações conhecidas

- O PC precisa estar ligado e com o ULTRON (ou o Modo Servidor) ativo.
- Visualização da tela do PC depende de `screenEnabled` no painel.
- `getDisplayMedia` não existe no WebView do Android; a visão de tela é feita por polling.
- Funnel tem limites de banda não divulgados (uso pessoal).

## Modo Demonstração (revisão da Play Store)

O app inclui uma tela "Ver demonstração" no pareamento que carrega uma UI local
sem exigir PC, para que a Google possa revisar o app.
