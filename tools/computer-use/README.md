# ULTRON Computer Use — Motor de Visão e Automação Desktop

Desenvolvido pela **Jones Moraes** para o ecossistema **ULTRON Neural**.

Permite que o assistente enxergue janelas do Windows e execute ações automatizadas na área de trabalho quando autorizado pelo usuário (mouse, teclado, rolagem e abertura de aplicativos).

---

## 🌟 Recursos Principais

1. **Visão Oculta com Aceleração DWM (`PW_RENDERFULLCONTENT`):**
   - Captura janelas em segundo plano com fidelidade de hardware.
   - Resolução de alta definição direta via GPU.
2. **Mapeamento Preciso de Janelas:**
   - Identifica HWND, título e coordenadas reais de tela.
3. **Controle Fino de Hardware (`SendInput`):**
   - Cliques relativos à janela ou absolutos na tela.
   - Digitação com suporte a caracteres Unicode e atalhos de teclado.

---

## 🛠️ Ferramentas MCP Disponíveis

| Ferramenta | Descrição |
|---|---|
| `computer_list_windows` | Lista janelas ativas com título, processo, PID e coordenadas. |
| `computer_screenshot` | Tira foto de uma janela em HD. |
| `computer_focus` | Traz a janela para a frente e restaura. |
| `computer_click` | Clica em coordenadas relativas à janela ou na tela inteira. |
| `computer_type` | Digita texto no controle ativo do Windows. |
| `computer_key` | Executa atalhos de teclado (`ctrl+s`, `enter`, `tab`, `esc`). |
| `computer_scroll` | Rola a tela para cima ou para baixo. |
| `computer_launch` | Abre qualquer programa no computador. |
| `computer_close` | Fecha uma janela com segurança. |
