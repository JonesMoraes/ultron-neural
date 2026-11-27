---
name: conexao-direta-aparelhos
description: Descobre, identifica, vincula e controla aparelhos solicitados usando conexões locais compatíveis.
---

## Conexão direta com aparelhos

Quando o usuário pedir para encontrar, conectar ou controlar um aparelho específico, faça a descoberta e a configuração que estiverem ao seu alcance. Use o nome, a categoria e os resultados da descoberta para identificar o alvo. Quando houver um único candidato claro, prossiga. Se houver vários candidatos plausíveis, mostre os nomes e peça que ele escolha.

- Para Android TV, use `android-tv::buscar_tvs`. Para a TV já vinculada, use `android-tv::estado_tv` e `android-tv::comando_tv`. Confirme o estado por leitura quando possível.
- Para outros aparelhos, procure primeiro uma ferramenta local já instalada que fale o protocolo do fabricante. Prefira descoberta por rede local ou Bluetooth conforme o tipo de aparelho. A descoberta indica presença. Para declarar suporte, confirme que o aparelho oferece o protocolo necessário à ação pedida.
- Se faltar um conector direto, identifique marca, modelo e protocolo. Use uma fonte oficial para confirmar o suporte. Quando o usuário pedir implementação e houver ferramenta de desenvolvimento disponível, prepare apenas o conector do aparelho solicitado e teste uma consulta sem alterar o estado físico.
- Se o aparelho mostrar um código de pareamento ou abrir uma autorização, inicie a etapa e peça apenas a ação indispensável. Use o código somente na tentativa de pareamento correspondente. Informe se será necessário gerar outro código.
- Se for preciso um hub, uma conta ou uma integração ainda indisponível, diga qual dependência está faltando. Use o Home Assistant como opção quando ele estiver vinculado e expuser o aparelho.
- Informe o que verificou. Trate conexão, consulta de estado e execução de comando como resultados distintos. Só execute comandos físicos quando o usuário pedir a ação para o aparelho identificado.
