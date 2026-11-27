#!/usr/bin/env python
"""
SOL COMPUTER USE - MCP SERVER (Model Context Protocol) V2
Compatível com Antigravity, LM Bionic, Claude Desktop e LM Studio.
Comunicação via stdio JSON-RPC.
"""

import sys
import json
import os
import io
import base64
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import SolComputerUse

computer = SolComputerUse(enable_visual_aura=True)

TOOLS = [
    {
        "name": "computer_list_windows",
        "description": "Lista todas as janelas e aplicativos abertos no Windows, com título, processo, HWND, coordenadas e estado.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "only_visible": {
                    "type": "boolean",
                    "description": "Se verdadeiro, lista apenas janelas visíveis (padrão: true)."
                }
            }
        }
    },
    {
        "name": "computer_screenshot",
        "description": "Captura uma screenshot em alta resolução de uma janela específica. Salva localmente e retorna o caminho do arquivo para economizar tokens de contexto.",
        "inputSchema": {
            "type": "object",
            "required": ["window"],
            "properties": {
                "window": {
                    "type": "string",
                    "description": "O HWND da janela (ex: '0x507a2') ou parte do título/processo (ex: 'Chrome', 'Calculadora')."
                },
                "output_path": {
                    "type": "string",
                    "description": "Caminho opcional para salvar o arquivo de imagem PNG/JPEG no disco. Se omitido, salva no cache local."
                },
                "include_base64": {
                    "type": "boolean",
                    "description": "Se verdadeiro, inclui a string base64 completa da imagem (AVISO: consome dezenas de milhares de tokens). Padrão falso: retorna apenas o caminho local e metadados leves."
                }
            }
        }
    },
    {
        "name": "computer_crop",
        "description": "Captura um recorte leve de uma região retangular específica (x, y, largura, altura) de uma janela. Economiza muito contexto e memória.",
        "inputSchema": {
            "type": "object",
            "required": ["window", "x", "y", "width", "height"],
            "properties": {
                "window": {
                    "type": "string",
                    "description": "O HWND ou parte do título da janela."
                },
                "x": {"type": "number", "description": "Coordenada X relativa ao topo-esquerdo da janela."},
                "y": {"type": "number", "description": "Coordenada Y relativa ao topo-esquerdo da janela."},
                "width": {"type": "number", "description": "Largura da região a recortar."},
                "height": {"type": "number", "description": "Altura da região a recortar."},
                "output_path": {"type": "string", "description": "Caminho opcional para salvar o recorte no disco."},
                "include_base64": {"type": "boolean", "description": "Se verdadeiro, inclui string base64 do recorte."}
            }
        }
    },
    {
        "name": "computer_focus",
        "description": "Traz uma janela para primeiro plano, restaura se minimizada e exibe a aura visual da Sol.",
        "inputSchema": {
            "type": "object",
            "required": ["window"],
            "properties": {
                "window": {
                    "type": "string",
                    "description": "O HWND da janela ou parte do título."
                }
            }
        }
    },
    {
        "name": "computer_click",
        "description": "Clica em coordenadas da tela ou dentro de uma janela com feedback visual do cursor.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "window": {
                    "type": "string",
                    "description": "Opcional: janela alvo. Se fornecida, as coordenadas x e y serão relativas à janela."
                },
                "x": {
                    "type": "number",
                    "description": "Coordenada X (relativa à janela se 'window' fornecida, ou absoluta da tela)."
                },
                "y": {
                    "type": "number",
                    "description": "Coordenada Y (relativa à janela se 'window' fornecida, ou absoluta da tela)."
                },
                "button": {
                    "type": "string",
                    "enum": ["left", "right", "middle"],
                    "description": "Botão do mouse a clicar (padrão: 'left')."
                },
                "clicks": {
                    "type": "number",
                    "description": "Número de cliques (1 para simples, 2 para duplo)."
                }
            },
            "required": ["x", "y"]
        }
    },
    {
        "name": "computer_type",
        "description": "Digita texto no controle ativo do Windows com suporte universal a caracteres Unicode, acentos e emojis.",
        "inputSchema": {
            "type": "object",
            "required": ["text"],
            "properties": {
                "text": {
                    "type": "string",
                    "description": "O texto exato a digitar."
                }
            }
        }
    },
    {
        "name": "computer_key",
        "description": "Pressiona teclas ou combinações de atalhos do teclado (ex: 'enter', 'tab', 'esc', 'ctrl+c', 'ctrl+v', 'alt+f4').",
        "inputSchema": {
            "type": "object",
            "required": ["key"],
            "properties": {
                "key": {
                    "type": "string",
                    "description": "Tecla ou combinação de teclas (ex: 'enter', 'ctrl+s', 'alt+tab')."
                }
            }
        }
    },
    {
        "name": "computer_batch",
        "description": "SUPER RÁPIDO: Executa uma cadeia de ações seguidas em uma janela em um único turno sem esperar resposta da IA para cada clique.",
        "inputSchema": {
            "type": "object",
            "required": ["window", "actions"],
            "properties": {
                "window": {
                    "type": "string",
                    "description": "Janela alvo."
                },
                "actions": {
                    "type": "array",
                    "description": "Lista de ações em ordem (ex: [{'click': [100, 200]}, {'type': 'Olá'}, {'key': 'enter'}])."
                }
            }
        }
    },
    {
        "name": "computer_scroll",
        "description": "Rola a rodinha do mouse para cima ou para baixo.",
        "inputSchema": {
            "type": "object",
            "required": ["delta"],
            "properties": {
                "delta": {
                    "type": "number",
                    "description": "Valor da rolagem (positivo para cima, negativo para baixo)."
                }
            }
        }
    },
    {
        "name": "computer_launch",
        "description": "Abre qualquer programa ou arquivo no computador do usuário.",
        "inputSchema": {
            "type": "object",
            "required": ["command"],
            "properties": {
                "command": {
                    "type": "string",
                    "description": "Comando ou executável a abrir (ex: 'notepad.exe', 'calc.exe')."
                }
            }
        }
    },
    {
        "name": "computer_close",
        "description": "Fecha a janela especificada.",
        "inputSchema": {
            "type": "object",
            "required": ["window"],
            "properties": {
                "window": {
                    "type": "string",
                    "description": "O HWND ou nome da janela a fechar."
                }
            }
        }
    },
    {
        "name": "computer_minimize",
        "description": "Minimiza uma janela, programa ou pasta aberta no Windows. Se omitido ou 'todas', minimiza todas as janelas e exibe a Área de Trabalho.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "window": {
                    "type": "string",
                    "description": "Opcional. Título, processo, pasta ou HWND da janela a minimizar (ex: 'Chrome', 'pasta Downloads', 'Bloco de Notas'). Se omitido ou 'todas', minimiza tudo."
                }
            }
        }
    },
    {
        "name": "computer_maximize",
        "description": "Maximiza uma janela, programa ou pasta no Windows em tela cheia.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "window": {
                    "type": "string",
                    "description": "Opcional. Título, processo, pasta ou HWND da janela a maximizar (ex: 'pasta Downloads', 'Chrome', 'Calculadora'). Se omitido, maximiza a janela ativa."
                }
            }
        }
    },
    {
        "name": "computer_restore",
        "description": "Restaura o tamanho padrão (flutuante) de uma janela minimizada ou maximizada no Windows.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "window": {
                    "type": "string",
                    "description": "Título, processo, pasta ou HWND da janela a restaurar."
                }
            }
        }
    }
]

def handle_call_tool(name, arguments):
    if name == "computer_list_windows":
        only_vis = arguments.get("only_visible", True)
        wins = computer.list_windows(only_visible=only_vis)
        return {"windows": wins, "count": len(wins)}

    elif name == "computer_screenshot":
        target = arguments["window"]
        w = computer.find_window(target)
        if not w:
            return {"error": f"Janela '{target}' não encontrada."}
        hwnd = w["hwnd"]
        out_path = arguments.get("output_path")
        include_b64 = arguments.get("include_base64", False)

        if not out_path:
            cache_dir = os.path.join(os.path.expanduser("~"), ".cache", "sol_vision")
            os.makedirs(cache_dir, exist_ok=True)
            out_path = os.path.join(cache_dir, f"shot_{hwnd}_{int(time.time())}.jpg")

        img = computer.capture_window(hwnd, output_path=out_path, as_base64=False)
        resp = {
            "window": w,
            "captured": True,
            "file_path": out_path,
            "dimensions": [img.width, img.height]
        }
        if include_b64:
            bio = io.BytesIO()
            img.save(bio, format="JPEG", quality=85)
            resp["image_data_url"] = f"data:image/jpeg;base64,{base64.b64encode(bio.getvalue()).decode('ascii')}"
        return resp

    elif name == "computer_crop":
        target = arguments["window"]
        w = computer.find_window(target)
        if not w:
            return {"error": f"Janela '{target}' não encontrada."}
        hwnd = w["hwnd"]
        x = arguments["x"]
        y = arguments["y"]
        width = arguments["width"]
        height = arguments["height"]
        out_path = arguments.get("output_path")
        include_b64 = arguments.get("include_base64", False)

        if not out_path:
            cache_dir = os.path.join(os.path.expanduser("~"), ".cache", "sol_vision")
            os.makedirs(cache_dir, exist_ok=True)
            out_path = os.path.join(cache_dir, f"crop_{hwnd}_{int(time.time())}.jpg")

        cropped = computer.crop_window(hwnd, x, y, width, height, output_path=out_path)
        resp = {
            "window": w,
            "crop": [x, y, width, height],
            "file_path": out_path,
            "dimensions": [cropped.width, cropped.height]
        }
        if include_b64:
            bio = io.BytesIO()
            cropped.save(bio, format="JPEG", quality=85)
            resp["image_data_url"] = f"data:image/jpeg;base64,{base64.b64encode(bio.getvalue()).decode('ascii')}"
        return resp

    elif name == "computer_focus":
        target = arguments["window"]
        w = computer.find_window(target)
        if not w:
            return {"error": f"Janela '{target}' não encontrada."}
        computer.focus_window(w["hwnd"], show_aura=True)
        return {"focused": True, "window": w}

    elif name == "computer_click":
        target = arguments.get("window")
        x = arguments["x"]
        y = arguments["y"]
        btn = arguments.get("button", "left")
        clicks = arguments.get("clicks", 1)

        if target:
            w = computer.find_window(target)
            if not w:
                return {"error": f"Janela '{target}' não encontrada."}
            computer.click_window(w["hwnd"], x, y, button=btn, clicks=clicks)
            return {"clicked": True, "window": w, "rel_coords": [x, y], "button": btn}
        else:
            computer.click(x, y, button=btn, clicks=clicks)
            return {"clicked": True, "abs_coords": [x, y], "button": btn}

    elif name == "computer_type":
        text = arguments["text"]
        computer.type_text(text)
        return {"typed": True, "length": len(text)}

    elif name == "computer_key":
        key = arguments["key"]
        computer.press_key(key)
        return {"pressed": True, "key": key}

    elif name == "computer_batch":
        target = arguments["window"]
        actions = arguments["actions"]
        res = computer.execute_batch(target, actions)
        return res

    elif name == "computer_scroll":
        delta = arguments["delta"]
        computer.scroll(delta)
        return {"scrolled": True, "delta": delta}

    elif name == "computer_launch":
        cmd = arguments["command"]
        computer.launch_app(cmd)
        return {"launched": True, "command": cmd}

    elif name == "computer_close":
        target = arguments["window"]
        w = computer.find_window(target)
        if not w:
            return {"error": f"Janela '{target}' não encontrada."}
        try:
            computer.close_window(w["hwnd"])
            return {"closed": True, "window": w}
        except PermissionError as pe:
            return {"closed": False, "error": str(pe)}

    elif name == "computer_minimize":
        target = arguments.get("window")
        try:
            res = computer.minimize_window(target)
            return res
        except Exception as exc:
            return {"minimized": False, "error": str(exc)}

    elif name == "computer_maximize":
        target = arguments.get("window")
        try:
            res = computer.maximize_window(target)
            return res
        except Exception as exc:
            return {"maximized": False, "error": str(exc)}

    elif name == "computer_restore":
        target = arguments.get("window")
        try:
            res = computer.restore_window(target)
            return res
        except Exception as exc:
            return {"restored": False, "error": str(exc)}

    raise ValueError(f"Ferramenta desconhecida: {name}")

def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            continue

        req_id = req.get("id")
        method = req.get("method")
        params = req.get("params", {})

        if method == "initialize":
            res = {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {
                        "tools": {}
                    },
                    "serverInfo": {
                        "name": "sol-computer-use",
                        "version": "2.0.0"
                    }
                }
            }
            sys.stdout.write(json.dumps(res) + "\n")
            sys.stdout.flush()

        elif method == "notifications/initialized":
            pass

        elif method == "tools/list":
            res = {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "tools": TOOLS
                }
            }
            sys.stdout.write(json.dumps(res) + "\n")
            sys.stdout.flush()

        elif method == "tools/call":
            tool_name = params.get("name")
            tool_args = params.get("arguments", {})
            try:
                out = handle_call_tool(tool_name, tool_args)
                res = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [
                            {
                                "type": "text",
                                "text": json.dumps(out, indent=2, ensure_ascii=False)
                            }
                        ]
                    }
                }
            except Exception as e:
                res = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [
                            {
                                "type": "text",
                                "text": f"Erro ao executar {tool_name}: {str(e)}\n{traceback.format_exc()}"
                            }
                        ],
                        "isError": True
                    }
                }
            sys.stdout.write(json.dumps(res) + "\n")
            sys.stdout.flush()

        elif req_id is not None:
            res = {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {
                    "code": -32601,
                    "message": f"Método não encontrado: {method}"
                }
            }
            sys.stdout.write(json.dumps(res) + "\n")
            sys.stdout.flush()

if __name__ == "__main__":
    main()
