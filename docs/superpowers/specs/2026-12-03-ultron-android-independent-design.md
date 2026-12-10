# ULTRON Android independente — desenho

**Status:** proposta para revisão; nenhuma implementação iniciada.

## Intenção

Criar um APK que continue útil quando o computador Windows estiver desligado, usando internet para conversar com o provedor de IA. Quando os dois aparelhos estiverem online, Android e Windows podem sincronizar dados e encaminhar ações compatíveis com cada plataforma.

O APK atual não atende a isso: `MainActivity` carrega uma URL do PC pareado, e a interface depende das APIs HTTP e WebSocket servidas pelo `ws_server.py`.

## Abordagens consideradas

1. **Backend online compartilhado.** Hospedar toda a aplicação Python atual e mover os dois clientes para ele. Daria uma API única, mas o backend contém integrações e ferramentas específicas do Windows e não cabe em uma hospedagem gratuita de forma direta.
2. **Android com IA local na nuvem do provedor e estado sincronizado.** O APK chama o Gemini diretamente, mantendo as chaves no aparelho; um serviço online pequeno sincroniza dados entre Android e Windows. **Recomendado e escolhido para este desenho:** reduz o backend hospedado, preserva as ferramentas locais do Windows e permite que o Android funcione sem o PC.
3. **Backend Python gratuito em hospedagem tradicional.** Render pode executar Python, mas o serviço gratuito dorme após inatividade, acorda com atraso e não mantém arquivos locais. Isso não serve como base confiável para voz e estado compartilhado.

## Arquitetura proposta

### Android

- Manter o aplicativo nativo Kotlin como contêiner do cliente Android.
- Incluir a interface web compilada no APK e adaptá-la para os tamanhos de tela e recursos móveis.
- Criar uma camada Android para chamadas de texto e voz ao Gemini, sem depender de `localhost` ou do servidor Windows.
- Guardar chaves de provedor no Android Keystore e dados próprios do aparelho em armazenamento local.
- Expor ferramentas do telefone por permissões explícitas: microfone, câmera, seletor de arquivos e compartilhamento.
- Mostrar ações exclusivas do Windows como indisponíveis quando o PC não estiver conectado.

### Serviço gratuito de sincronização

- Cloudflare Workers Free para uma API pequena de autenticação, pareamento e sincronização.
- Cloudflare D1 para dados sincronizados. Durable Objects podem oferecer mensagens em tempo real; se os limites gratuitos forem atingidos, a sincronização pode falhar temporariamente até a cota resetar.
- Aplicar autenticação por usuário e isolamento por proprietário em toda leitura ou gravação.
- Não guardar chaves Gemini no Cloudflare. O serviço guarda somente dados necessários à sincronização.
- Permanecer no plano gratuito; exceder cotas deve bloquear operações e nunca mudar automaticamente para plano pago.

### Windows

- Manter `ws_server.py` e as ferramentas locais existentes no PC.
- Adicionar sincronização com o mesmo serviço Cloudflare, sem tornar o funcionamento local dependente dele.
- O Windows executa ações de computador apenas enquanto estiver ligado, conectado e autorizado pelo usuário.
- O pareamento deve poder começar em qualquer aparelho; cada novo aparelho é autorizado e revogável.

## Dados e segurança

- Sincronizar memórias, diário, conversas, agenda e preferências não secretas.
- Manter chaves de API, tokens e permissões locais no cofre seguro de cada dispositivo; não sincronizá-los por padrão.
- Usar HTTPS/WSS, tokens revogáveis por dispositivo, códigos de pareamento de uso único e validação de propriedade no serviço.
- Armazenar mudanças localmente quando sem conexão e sincronizar quando a rede voltar; conflitos devem ser detectáveis e resolvidos por registro/versão, sem sobrescrever dados silenciosamente.
- Proposta de login: autenticação pelo navegador com Google, alinhada à preferência anterior por autenticação via navegador. Essa escolha ainda precisa ser validada na revisão.

## Escopo

**Objetivos:** APK utilizável sem Windows; chat por texto e voz com internet; memória e diário locais; sincronização opcional e bidirecional; pareamento revogável; uso das capacidades nativas do Android.

**Limites de plataforma:** controles de janelas, terminal, arquivos do PC, automação desktop e outras ferramentas Windows só podem funcionar via agente Windows quando o PC estiver online. O APK não pode executar ferramentas exclusivas do Windows por conta própria.

**Fora do primeiro marco:** hospedar o backend desktop inteiro; sincronizar chaves de API; garantir IA sem internet; manter serviço cloud pago ou mudar de plano automaticamente.

## Restrições e custos

- Cloudflare publica limites gratuitos para Workers, D1 e Durable Objects; ao exceder limites do plano gratuito, as operações podem retornar erro. As cotas e regras podem mudar.
- Hospedagem gratuita não cobre automaticamente o consumo do Gemini. A API pode ter cotas gratuitas limitadas e uso pago conforme modelo e recursos escolhidos.
- O backend Python atual não pode ser publicado sem separação das dependências Windows. O serviço Cloudflare será uma camada nova e pequena, e não uma cópia do `ws_server.py`.

## Etapas propostas

1. Corrigir a base Android para compilar: wrapper Gradle, ícones, permissões iniciais e configuração de release.
2. Abrir uma experiência Android independente, com configuração segura de chave e chat de texto.
3. Adicionar voz em tempo real e ferramentas próprias do telefone.
4. Implementar serviço Cloudflare, autenticação, armazenamento D1 e pareamento bidirecional.
5. Integrar o cliente de sincronização do Windows e encaminhamento seguro de ações desktop.
6. Validar build APK, cotas gratuitas, reconexão e funcionamento quando cada dispositivo estiver desligado.

## Aprovação necessária

Confirmar a abordagem compartilhada com Cloudflare e a proposta de autenticação Google pelo navegador. Após aprovação deste desenho, preparar o plano de implementação por etapas antes de alterar o produto.
