# Atualizações do ULTRON em outros computadores

## Publicação automática

O workflow `.github/workflows/ci.yml` executa os testes de backend e frontend. Em pushes para `main` ou `codex/android-independent`, se os dois trabalhos passarem, o GitHub compila o aplicativo Windows, gera um instalador versionado, calcula o SHA-256 e publica uma release.

Para distribuir uma alteração, faça commit e push para uma dessas branches. O push inicia a validação e, se ela passar, cria a versão que os outros computadores poderão consultar. Commits ainda não enviados ao GitHub não ficam disponíveis remotamente.

## Instalação e atualização

- Instale a primeira versão em cada computador pelo instalador anexado à release mais recente.
- Depois, abra o ULTRON e use **Central → Atualizações → Buscar atualizações**.
- Quando houver uma versão nova, clique em **Instalar atualização** e siga o instalador.
- A chave DPAPI, as memórias e as configurações ficam no perfil local e não são incluídas na release.

O instalador é validado pelo SHA-256 do manifesto da release antes de ser iniciado. Cópias abertas pelo código-fonte continuam usando atualização Git fast-forward e preservam alterações locais não commitadas.

## Primeira atualização das instalações existentes

Versões instaladas antes deste mecanismo não sabem consultar releases. Atualize-as uma vez instalando manualmente o instalador mais recente; as versões seguintes poderão ser instaladas pelo botão dentro do ULTRON.

## Versão-base

`ultron_version.json` guarda a versão-base de três partes, atualmente `2.8.1`. O workflow acrescenta o número sequencial da execução para identificar cada instalador publicado. Quando houver uma mudança de versão principal, secundária ou de correção, atualize esse arquivo.
