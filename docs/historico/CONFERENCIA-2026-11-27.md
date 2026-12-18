# Conferência técnica de 27 de novembro de 2026

## Escopo da verificação

O levantamento incluiu a sintaxe de 132 arquivos Python do aplicativo, ferramentas e testes, a checagem TypeScript, o build de distribuição e três suítes de testes. Dependências de terceiros, cópias de recuperação e executáveis ficaram fora da revisão de fonte. A conferência do pacote web incluiu as referências locais do HTML e os imports locais do JavaScript de entrada.

| Verificação | Resultado da conferência inicial |
| --- | --- |
| Backend Python | 624 testes passaram na última execução. Em uma execução anterior, o teste de encerramento após fechar o cliente falhou na espera de 60 ms. |
| TypeScript e build de produção | Ambos concluídos |
| Testes Node na pasta `tests/` | 164 passaram e 8 falharam |
| Testes adicionais em `frontend/tests/` | 22 passaram e 5 falharam |
| Dependências do ambiente Python ativo | `pip check` passou após instalar a versão de `httpx` já declarada no lock de Windows |

## Achados da conferência inicial

| Área | Evidência |
| --- | --- |
| Captação de voz | Cinco testes com áudio sintético falharam. Dois esperam silenciamento estrito sem habilitar a opção no teste. Os demais cobrem um pico isolado, música baixa e recuperação do início da fala. A resposta com microfone e alto-falante físicos continua sem validação. |
| Primeira execução | Três testes procuram elementos da introdução antiga, incluindo o botão do AI Studio. O link do painel de configurações existe. O teste conjunto falha antes de verificar esse link. |
| HUD e avatar | Os testes apontam opacidade de 0,74 no cartão de busca frente ao limite esperado de 0,68, divergência no brilho do Conatus e uma camada invisível no cenário de montanhas. |
| Encerramento da interface | Duas verificações procuram padrões literais no TypeScript. Uma limita a distância entre a declaração da função e o reset do planeta. A outra procura o contexto de áudio do tutorial antigo. Falhar nessas verificações, por si só, não demonstra vazamento de recursos. |
| Modelos de mídia | O gerador de imagens e a prévia de voz ainda referenciam modelos especializados 3.1. A substituição exige validar geração de imagem e síntese de voz em seus respectivos endpoints. |

## Correções da segunda revisão

A captura de áudio agora rejeita ruído agudo ao decidir se deve interromper a voz do assistente. Durante a escuta, continua aceitando consoantes de frequência mais alta. O limiar de abertura para microfones dedicados evita que a música baixa simulada abra a transmissão e preserva os primeiros quadros da fala. Os testes de silenciamento estrito ativam esse modo explicitamente. A avaliação acústica usou sinais sintéticos.

O fundo dos cartões foi ajustado no CSS fonte e na interface recuperada distribuída. As verificações do avatar selecionam o cenário de montanhas e conferem que a camada de ondas fica oculta. Os testes de encerramento e do link do AI Studio exercitam os recursos presentes na interface atual.

A verificação do prazo de encerramento usa relógio controlado. O teste de identificação de astros usa respostas locais para conferir a seleção do planeta independentemente do título que um provedor externo atribui à fotografia.

**Verificação final:** 624 testes Python, 172 testes da interface e 27 testes adicionais passaram (823 no total). O build de produção, a checagem TypeScript e a análise de sintaxe do JavaScript distribuído também passaram.

## Onde manter cada parte

Os módulos Python na raiz contêm o backend. A política compartilhada de modelos de texto e Live fica em `gemini_models.py`. Os logs de diagnóstico que estavam na raiz foram reunidos em `logs/startup/`.

O comando `npm --prefix frontend run build` copia a interface de `frontend/recovered/` e dois scripts de `frontend/public/` para `frontend/dist/`. Alterar somente `frontend/src/` e executar esse comando pode produzir um build bem-sucedido sem entregar a alteração. O comando `npm --prefix frontend run build:official` usa TypeScript e Vite e grava em `frontend/dist-official/`.
