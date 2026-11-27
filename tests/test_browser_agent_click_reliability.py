"""Testes TDD de confiabilidade do Browser Agent (seleção de aba ativa, clique por texto/ref, CDP real)."""

import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")

import sys
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import elo_tools


class TestBrowserAgentClickReliability(unittest.TestCase):
    def test_browser_inspect_page_default_max_elements_covers_body(self):
        with patch.object(elo_tools, "_run_browser_agent", return_value="[ref=e1] <a> link") as mock_run:
            elo_tools.browser_inspect_page()
            args = mock_run.call_args[0][0]
            self.assertEqual(args[0], "snap")
            self.assertEqual(args[1], "--max")
            self.assertGreaterEqual(int(args[2]), 80)

    @unittest.skipUnless(NODE, "Node.js necessário")
    def test_bridge_resolve_active_tab_prefers_newest_user_tab_over_stale_session(self):
        bridge_uri = (ROOT / "tools" / "browser-agent" / "src" / "bridge.mjs").as_uri()
        script = f"""
import {{ BrowserBridge }} from {json.dumps(bridge_uri)};

const b = new BrowserBridge('\\\\.\\\\pipe\\\\fake', {{
  sessionId: 'test-sess',
  activeTabId: 100,
  activeTabUpdatedAt: '2026-11-21T19:00:00.000Z',
}});
b.getUserTabs = async () => [
  {{ id: 200, lastOpened: '2026-11-21T20:45:00.000Z', title: 'Nova Aba', url: 'https://example.com' }},
  {{ id: 100, lastOpened: '2026-11-21T18:30:00.000Z', title: 'Aba Antiga', url: 'https://old.example.com' }},
];
b.ensureTabReady = async (id) => {{ b._ensured = id; }};
const chosen = await b.resolveActiveTab();
console.log(JSON.stringify({{ chosen, ensured: b._ensured }}));
"""
        res = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=10)
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout.strip())
        self.assertEqual(data["chosen"], 200)
        self.assertEqual(data["ensured"], 200)

    @unittest.skipUnless(NODE, "Node.js necessário")
    def test_bridge_click_uses_trusted_cdp_input_and_safe_json_escaping(self):
        bridge_uri = (ROOT / "tools" / "browser-agent" / "src" / "bridge.mjs").as_uri()
        script = f"""
import {{ BrowserBridge }} from {json.dumps(bridge_uri)};

const b = new BrowserBridge('\\\\.\\\\pipe\\\\fake', {{ sessionId: 'test-sess', activeTabId: 55 }});
const cdpCalls = [];
const evalExprs = [];
b.evalInTab = async (tabId, expr) => {{
  evalExprs.push(expr);
  if (expr === 'window.location.href') return 'https://loja.test/b';
  return {{ success: true, target: '<a> Comprar Agora', coords: [320, 410], urlBefore: 'https://loja.test/a' }};
}};
b.executeCdp = async (tabId, method, params) => {{
  cdpCalls.push({{ tabId, method, params }});
  return {{}};
}};
b.send = async () => ({{}});

const res = await b.click(55, "a[title='Mouse Branco']");
const firstExpr = evalExprs[0] || '';
console.log(JSON.stringify({{
  hasQuotedJson: firstExpr.includes(JSON.stringify("a[title='Mouse Branco']")),
  hasTextFallback: firstExpr.includes('innerText') && firstExpr.includes('normalize'),
  hasIsConnectedCheck: firstExpr.includes('isConnected'),
  cdpMethods: cdpCalls.map(c => c.method + ':' + (c.params?.type || '')),
  navigated: res.navigated,
  res
}}));
"""
        res = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=10)
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout.strip())
        self.assertTrue(data["hasQuotedJson"], "click() deve escapar seletor com JSON.stringify para evitar SyntaxError")
        self.assertTrue(data["hasTextFallback"], "click() deve suportar clique por texto visível do link/botão")
        self.assertTrue(data["hasIsConnectedCheck"], "click() deve verificar el.isConnected contra nós desconectados")
        self.assertIn("Input.dispatchMouseEvent:mousePressed", data["cdpMethods"])
        self.assertIn("Input.dispatchMouseEvent:mouseReleased", data["cdpMethods"])
        self.assertTrue(data["navigated"])

    @unittest.skipUnless(NODE, "Node.js necessário")
    def test_bridge_attach_sends_network_policy_for_chrome_ext_v1_26(self):
        bridge_uri = (ROOT / "tools" / "browser-agent" / "src" / "bridge.mjs").as_uri()
        script = f"""
import {{ BrowserBridge }} from {json.dumps(bridge_uri)};

const b = new BrowserBridge('\\\\.\\\\pipe\\\\fake', {{ sessionId: 'test-sess' }});
const sent = [];
b.send = async (method, params) => {{
  sent.push({{ method, params }});
  return {{}};
}};
await b.attachTab(999);
console.log(JSON.stringify(sent));
"""
        res = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=10)
        self.assertEqual(res.returncode, 0, res.stderr)
        calls = json.loads(res.stdout.strip())
        self.assertEqual(calls[0]["method"], "attach")
        self.assertEqual(calls[0]["params"]["tabId"], 999)
        self.assertEqual(calls[0]["params"]["networkPolicy"], {"timeoutMs": 15000, "constraints": []})

    @unittest.skipUnless(NODE, "Node.js necessário")
    def test_bridge_resolve_active_tab_ignores_elo_ui_tab_when_web_tab_exists(self):
        bridge_uri = (ROOT / "tools" / "browser-agent" / "src" / "bridge.mjs").as_uri()
        script = f"""
import {{ BrowserBridge }} from {json.dumps(bridge_uri)};

const b = new BrowserBridge('\\\\.\\\\pipe\\\\fake', {{ sessionId: 'test-sess' }});
b.getUserTabs = async () => [
  {{ id: 10, url: 'http://127.0.0.1:13000/', title: 'Elo Neural', active: true, lastOpened: '2026-11-21T20:05:00.000Z' }},
  {{ id: 20, url: 'https://lista.mercadolivre.com.br/mouse-gamer', title: 'Mouse Gamer | Mercado Livre', active: false, lastOpened: '2026-11-21T20:04:00.000Z' }},
];
b.ensureTabReady = async () => {{}};
const chosen = await b.resolveActiveTab();
console.log(JSON.stringify({{ chosen }}));
"""
        res = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=10)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(json.loads(res.stdout.strip())["chosen"], 20)

    @unittest.skipUnless(NODE, "Node.js necessário")
    def test_bridge_open_or_navigate_reuses_external_tab_and_protects_elo_ui_tab(self):
        bridge_uri = (ROOT / "tools" / "browser-agent" / "src" / "bridge.mjs").as_uri()
        script = f"""
import {{ BrowserBridge }} from {json.dumps(bridge_uri)};

const b1 = new BrowserBridge('\\\\.\\\\pipe\\\\fake', {{ sessionId: 's1' }});
const events1 = [];
b1.getUserTabs = async () => [
  {{ id: 10, url: 'http://127.0.0.1:13000/', active: true }},
  {{ id: 20, url: 'https://www.mercadolivre.com.br/', active: false }},
];
b1.ensureTabReady = async () => {{}};
b1.navigateTab = async (id, url) => events1.push({{ op: 'goto', id, url }});
b1.createTab = async (url) => {{ events1.push({{ op: 'create', url }}); return {{ id: 99, url }}; }};
const r1 = await b1.openOrNavigate('https://lista.mercadolivre.com.br/mouse', {{ newTab: false }});

const b2 = new BrowserBridge('\\\\.\\\\pipe\\\\fake', {{ sessionId: 's2' }});
const events2 = [];
b2.getUserTabs = async () => [{{ id: 10, url: 'http://127.0.0.1:13000/', active: true }}];
b2.createTab = async (url) => {{ events2.push({{ op: 'create', url }}); return {{ id: 30, url }}; }};
const r2 = await b2.openOrNavigate('https://www.mercadolivre.com.br/', {{ newTab: false }});

console.log(JSON.stringify({{ r1, events1, r2, events2 }}));
"""
        res = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=10)
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout.strip())
        self.assertTrue(data["r1"]["reused"])
        self.assertEqual(data["events1"][0]["op"], "goto")
        self.assertEqual(data["events1"][0]["id"], 20)
        self.assertFalse(data["r2"]["reused"])
        self.assertEqual(data["events2"][0]["op"], "create")

    @unittest.skipUnless(NODE, "Node.js necessário")
    def test_bridge_click_occluded_link_uses_safe_dom_and_href_fallback_without_wrong_cdp_click(self):
        bridge_uri = (ROOT / "tools" / "browser-agent" / "src" / "bridge.mjs").as_uri()
        script = f"""
import {{ BrowserBridge }} from {json.dumps(bridge_uri)};

const b = new BrowserBridge('\\\\.\\\\pipe\\\\fake', {{ sessionId: 's3' }});
const cdpMethods = [];
let currentUrl = 'https://lista.mercadolivre.com.br/mouse-gamer';
b.getUserTabs = async () => [{{ id: 20, url: currentUrl, active: true }}];
b.evalInTab = async (_tabId, expr) => {{
  if (expr === 'window.location.href') return currentUrl;
  if (expr.includes('__sol_findElementByTarget')) {{
    return {{
      success: true,
      target: '<a> Mouse Gamer Dell',
      coords: [420, 310],
      hitVerified: false,
      urlBefore: currentUrl,
      href: 'https://produto.mercadolivre.com.br/MLB-123-mouse-dell',
      resolvedHref: 'https://produto.mercadolivre.com.br/MLB-123-mouse-dell'
    }};
  }}
  return null;
}};
b.executeCdp = async (_tabId, method, params) => {{
  cdpMethods.push(method);
  if (method === 'Page.navigate') currentUrl = params.url;
  return {{}};
}};
b.navigateTab = async (_tabId, url) => {{ cdpMethods.push('Page.navigate'); currentUrl = url; }};
b.send = async () => ({{}});

const res = await b.click(20, 'Mouse Gamer Dell');
console.log(JSON.stringify({{ cdpMethods, res }}));
"""
        res = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=10)
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout.strip())
        # Como hitVerified=false (coberto por overlay), NÃO deve disparar clique CDP cego nas coordenadas erradas
        self.assertNotIn("Input.dispatchMouseEvent", data["cdpMethods"])
        self.assertIn("Page.navigate", data["cdpMethods"])
        self.assertTrue(data["res"]["navigated"])
        self.assertEqual(data["res"]["urlAfter"], "https://produto.mercadolivre.com.br/MLB-123-mouse-dell")

    def test_ws_server_never_deduplicates_browser_inspect_page(self):
        src = (ROOT / "ws_server.py").read_text(encoding="utf-8")
        self.assertIn("_NEVER_DEDUP_INSPECTION_TOOLS", src)
        self.assertIn('"browser_inspect_page"', src)

    def test_open_chrome_chatgpt_extension_projects_card_and_opens_exact_url(self):
        import chatbot_gemini_text
        expected_url = "https://chromewebstore.google.com/detail/chatgpt/hehggadaopoacecdllhhajmbjkdcmajg"
        self.assertIn("open_chrome_chatgpt_extension", elo_tools.TOOL_REGISTRY)
        hud_calls = []
        opened_urls = []
        elo_tools.set_web_search_hud_callback(lambda q, res: hud_calls.append((q, res)))
        try:
            with patch("webbrowser.open", side_effect=lambda u: opened_urls.append(u) or True):
                out = elo_tools.open_chrome_chatgpt_extension()
        finally:
            elo_tools.set_web_search_hud_callback(None)
        self.assertEqual(opened_urls, [expected_url])
        self.assertEqual(len(hud_calls), 1)
        self.assertEqual(hud_calls[0][1][0]["url"], expected_url)
        self.assertIn(expected_url, out)

        # Prompt proativo deve instruir oferecer e projetar a extensão
        prompt = chatbot_gemini_text.load_system_prompt("elo")
        self.assertIn(expected_url, prompt)
        self.assertIn("open_chrome_chatgpt_extension", prompt)

        # Quando o browser-agent falha por falta da extensão, deve orientar com link e ferramenta
        with patch.object(elo_tools, "_run_browser_agent", return_value="Erro no browser-agent: Could not find Codex Chrome extension pipe"):
            err_msg = elo_tools.browser_inspect_page()
        self.assertIn(expected_url, err_msg)
        self.assertIn("open_chrome_chatgpt_extension", err_msg)

    def test_mcp_call_tool_not_blocked_by_10s_dedup_cache(self):
        self.assertNotIn("mcp_call_tool", elo_tools._DEDUP_ACTION_TOOLS)

    def test_quota_sentinel_does_not_double_count_live_audio_cost(self):
        import elo_quota_sentinel
        import tempfile
        with tempfile.TemporaryDirectory(prefix="elo-qs-") as td:
            with patch.dict(os.environ, {"ELO_DATA_DIR": td}):
                elo_quota_sentinel.reset_for_testing()
                elo_quota_sentinel.record_request("gemini-3.8-live", input_tokens=1_000_000, output_tokens=1_000_000)
                summary = elo_quota_sentinel.get_telemetry_summary()
                # Audio-only rate: $0.70 in + $2.00 out = $2.70 (NOT $2.70 + $0.50 = $3.20)
                self.assertAlmostEqual(summary["cost_usd"], 2.70, places=3)


if __name__ == "__main__":
    unittest.main()
