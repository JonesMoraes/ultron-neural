# mcp-bundle

Pasta com os runtimes e conectores MCP que acompanham o instalador. Ela fica **fora do Git** (`/mcp-bundle/` no `.gitignore`, cerca de 18 mil arquivos binários) e é copiada para `dist/ULTRON/` pelo `GERAR-ULTRON.ps1`, se existir na raiz do projeto.

## Layout esperado

| Caminho | Quem usa |
| --- | --- |
| `mcp-bundle/node/node.exe` | `remote_access.py` (acesso remoto). Sem ele, usa o `node` do PATH. |
| `mcp-bundle/cloudflared/cloudflared.exe` | `remote_access.py` (túnel Cloudflare). Sem ele, procura no PATH e em `Program Files`. |
| `mcp-bundle/python313/python.exe` | `packaging/ultron.iss`, passo final da instalação. |
| `mcp-bundle/register_mcps.py` | Executado pelo instalador com o Python acima para registrar os conectores. |

`scripts/restaurar_mcps.py` reaponta caminhos absolutos que contêm `mcp-bundle` para a cópia local.

## O que acontece sem a pasta

O build e o instalador funcionam, mas o pacote sai **sem os conectores MCP embutidos**. O instalador ignora a pasta e o passo de registro (`skipifsourcedoesntexist` / `skipifdoesntexist`), e o app cai para `node` e `cloudflared` do PATH. O `GERAR-ULTRON.ps1` agora emite um aviso nesse caso.

Para impedir um pacote incompleto por engano:

```powershell
.\GERAR-ULTRON.ps1 -Instalador -ExigirMcpBundle
```

## Origem

A pasta foi recuperada do pacote instalado anterior (veja `RECUPERACAO.md`). Não há script que a recrie do zero. Guarde uma cópia de segurança fora do repositório (por exemplo, um ZIP ou um disco externo), copie-a para a raiz do projeto antes de gerar o instalador e não a versione.
