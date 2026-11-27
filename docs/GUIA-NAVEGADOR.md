# Navegador — integração opcional preservada

Por decisão do autor, esta edição conserva a ponte existente com a integração da OpenAI. Não foi substituída por Playwright.

- O pacote contém somente o código da ponte; não inclui extensão proprietária, native host ou cookies/perfil de navegador.
- O comprador precisa instalar separadamente a integração oficial compatível, ter seus próprios acessos e instalar Node.js.
- Habilitar a permissão `browser` é obrigatório. Sem integração, a ferramenta devolve erro, sem encerrar o aplicativo.
- A ponte depende do canal local `codex-browser-use`. Não é uma API pública com compatibilidade futura garantida, nem um navegador independente do Codex.
- A sessão da ponte fica no diretório de dados do comprador (`ELO_DATA_DIR`, quando definido), nunca junto ao código comercial.
- A integração pode operar no navegador autenticado do comprador. Não habilite em um perfil com contas sensíveis sem entender esse acesso. A permissão concede controle das abas; não é sandbox por site.

## Boas Práticas e Segurança

- Sempre revise as abas abertas antes de autorizar navegação autônoma em sites com dados confidenciais.
- O ULTRON opera com total respeito à privacidade local do operador.
