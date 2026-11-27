#!/usr/bin/env node
/**
 * SOL & BIONIC - Browser Agent MCP Server
 * Standard Model Context Protocol (MCP) server over stdio.
 * Provides high-performance Chrome browser automation for Bionic, LM Studio, and local LLMs.
 */

import readline from 'node:readline';
import path from 'node:path';
import fs from 'node:fs';
import { findPipePath, BrowserBridge, launchChromeSafe } from './src/bridge.mjs';
import { loadSession } from './src/session.mjs';

const SERVER_NAME = 'bionic-browser-agent-mcp';
const SERVER_VERSION = '1.0.0';

let bridge = null;

async function getBridge() {
  if (bridge && bridge.client && !bridge.client.destroyed) {
    return bridge;
  }
  const pipe = await findPipePath();
  const session = loadSession();
  bridge = new BrowserBridge(pipe, session);
  await bridge.connect();
  return bridge;
}

const TOOLS = [
  {
    name: 'browser_status',
    description: 'Check connection to Google Chrome and view the currently active tab and open tabs.',
    inputSchema: {
      type: 'object',
      properties: {}
    }
  },
  {
    name: 'browser_tabs',
    description: 'List all open tabs in Chrome with their Tab IDs, titles, and URLs.',
    inputSchema: {
      type: 'object',
      properties: {}
    }
  },
  {
    name: 'browser_open',
    description: 'Open a new tab in Chrome with the specified URL.',
    inputSchema: {
      type: 'object',
      required: ['url'],
      properties: {
        url: {
          type: 'string',
          description: 'The URL to open in Chrome (e.g. "https://google.com")'
        }
      }
    }
  },
  {
    name: 'browser_goto',
    description: 'Navigate the active Chrome tab (or specified tabId) to a URL.',
    inputSchema: {
      type: 'object',
      required: ['url'],
      properties: {
        url: {
          type: 'string',
          description: 'The URL to navigate to'
        },
        tabId: {
          type: 'number',
          description: 'Optional tab ID to navigate. If omitted, uses active tab.'
        }
      }
    }
  },
  {
    name: 'browser_snap',
    description: 'Inspect the current page and get a list of all visible interactive elements (buttons, inputs, links) marked with references like [ref=e1], [ref=e2]. Always run this before clicking or typing.',
    inputSchema: {
      type: 'object',
      properties: {
        maxElements: {
          type: 'number',
          description: 'Maximum elements to return (default 80)'
        },
        tabId: {
          type: 'number',
          description: 'Optional tab ID'
        }
      }
    }
  },
  {
    name: 'browser_click',
    description: 'Click an element on the active page using its ref (e.g. "e1", "e2") from browser_snap, a CSS selector, OR the exact visible text of the link/button (e.g. "Comprar", "Entrar").',
    inputSchema: {
      type: 'object',
      required: ['ref'],
      properties: {
        ref: {
          type: 'string',
          description: 'The element reference (e.g. "e1"), CSS selector, or visible link/button text to click'
        },
        tabId: {
          type: 'number',
          description: 'Optional tab ID'
        }
      }
    }
  },
  {
    name: 'browser_type',
    description: 'Type text into an input field or textarea using its ref (e.g. "e1") or CSS selector.',
    inputSchema: {
      type: 'object',
      required: ['ref', 'text'],
      properties: {
        ref: {
          type: 'string',
          description: 'The element reference (e.g. "e1") or CSS selector to type into'
        },
        text: {
          type: 'string',
          description: 'The text to type'
        },
        submit: {
          type: 'boolean',
          description: 'If true, presses Enter after typing to submit the form'
        },
        clear: {
          type: 'boolean',
          description: 'If true, clears existing text before typing'
        },
        tabId: {
          type: 'number',
          description: 'Optional tab ID'
        }
      }
    }
  },
  {
    name: 'browser_scroll',
    description: 'Scroll the webpage up, down, to the top, or to the bottom.',
    inputSchema: {
      type: 'object',
      required: ['direction'],
      properties: {
        direction: {
          type: 'string',
          enum: ['down', 'up', 'top', 'bottom'],
          description: 'Scroll direction'
        },
        amount: {
          type: 'number',
          description: 'Pixels to scroll (default 500)'
        },
        tabId: {
          type: 'number',
          description: 'Optional tab ID'
        }
      }
    }
  },
  {
    name: 'browser_mouse_move',
    description: 'Move the smooth digital mouse pointer to specific (x, y) coordinates on the active Chrome tab.',
    inputSchema: {
      type: 'object',
      required: ['x', 'y'],
      properties: {
        x: {
          type: 'number',
          description: 'The horizontal coordinate in pixels'
        },
        y: {
          type: 'number',
          description: 'The vertical coordinate in pixels'
        },
        tabId: {
          type: 'number',
          description: 'Optional tab ID'
        }
      }
    }
  },
  {
    name: 'browser_screenshot',
    description: 'Take a screenshot of the active Chrome tab and save it as a PNG image file.',
    inputSchema: {
      type: 'object',
      properties: {
        filePath: {
          type: 'string',
          description: 'Optional output file path. Defaults to a timestamped file in temp.'
        },
        tabId: {
          type: 'number',
          description: 'Optional tab ID'
        }
      }
    }
  },
  {
    name: 'browser_close',
    description: 'Close a Chrome tab.',
    inputSchema: {
      type: 'object',
      properties: {
        tabId: {
          type: 'number',
          description: 'Optional tab ID to close. If omitted, closes the active tab.'
        }
      }
    }
  }
];

async function handleToolCall(name, args) {
  const b = await getBridge();

  switch (name) {
    case 'browser_status': {
      const info = await b.getInfo();
      const tabs = await b.getUserTabs();
      const activeTabId = b.session.activeTabId;

      let msg = `Chrome ${info.name} (${info.family}) v${info.version}\n`;
      msg += `Active Tab ID: ${activeTabId || '(none)'}\n\n`;
      msg += `Open Tabs (${tabs.length}):\n`;
      for (const t of tabs) {
        const isCurrent = t.id === activeTabId ? '➔ ' : '  ';
        msg += `${isCurrent}[ID: ${t.id}] ${t.title || 'Untitled'} (${t.url})\n`;
      }
      return msg;
    }

    case 'browser_tabs': {
      const tabs = await b.getUserTabs();
      return tabs.map(t => `[ID: ${t.id}] ${t.title || 'Untitled'} - ${t.url}`).join('\n');
    }

    case 'browser_open': {
      try {
        const tab = await b.createTab(args.url);
        return `Opened new tab [ID: ${tab.id}] with URL: ${args.url}`;
      } catch {
        launchChromeSafe(args.url);
        return `Opened new tab in Chrome with URL: ${args.url}`;
      }
    }

    case 'browser_goto': {
      const tabId = await b.resolveActiveTab(args.tabId);
      await b.navigateTab(tabId, args.url);
      return `Navigated tab [ID: ${tabId}] to: ${args.url}`;
    }

    case 'browser_snap': {
      const tabId = await b.resolveActiveTab(args.tabId);
      const max = args.maxElements || 80;
      const snap = await b.snap(tabId, max);

      let msg = `Page Title: ${snap.title}\n`;
      msg += `URL: ${snap.url}\n`;
      msg += `Interactive Elements (${snap.visibleCount}/${snap.totalInteractive}):\n\n`;

      for (const el of snap.elements) {
        const typeStr = el.type ? `[${el.type}] ` : '';
        const textStr = el.text ? `"${el.text}"` : '';
        msg += `[ref=${el.ref}] <${el.tag}> ${el.role} ${typeStr}${textStr}\n`;
      }
      return msg;
    }

    case 'browser_click': {
      const tabId = await b.resolveActiveTab(args.tabId);
      const res = await b.click(tabId, args.ref);
      const navNote = res.navigated && res.urlAfter ? ` -> navigated to ${res.urlAfter}` : '';
      return `Clicked element: ${res.target}${navNote}`;
    }

    case 'browser_type': {
      const tabId = await b.resolveActiveTab(args.tabId);
      const res = await b.type(tabId, args.ref, args.text, {
        submit: Boolean(args.submit),
        clear: Boolean(args.clear)
      });
      return `Typed "${res.value}" into ${args.ref}${res.submitted ? ' (submitted)' : ''}`;
    }

    case 'browser_scroll': {
      const tabId = await b.resolveActiveTab(args.tabId);
      const dir = args.direction || 'down';
      const amt = args.amount || 500;
      await b.scroll(tabId, dir, amt);
      return `Scrolled ${dir} (${amt}px)`;
    }

    case 'browser_mouse_move': {
      const tabId = await b.resolveActiveTab(args.tabId);
      const res = await b.moveMouse(tabId, args.x, args.y);
      return `Mouse moved smoothly to (${res.x}, ${res.y}) on tab [ID: ${tabId}]`;
    }

    case 'browser_screenshot': {
      const tabId = await b.resolveActiveTab(args.tabId);
      const defaultPath = path.join(process.env.TEMP || '.', `screenshot_${Date.now()}.png`);
      const targetPath = args.filePath ? path.resolve(args.filePath) : defaultPath;
      const buf = await b.captureScreenshot(tabId);
      fs.writeFileSync(targetPath, buf);
      return `Screenshot captured and saved to: ${targetPath} (${buf.length} bytes)`;
    }

    case 'browser_close': {
      const tabId = args.tabId || b.session.activeTabId;
      if (!tabId) return 'No active tab to close.';
      await b.closeTab(tabId);
      return `Closed tab [ID: ${tabId}]`;
    }

    default:
      throw new Error(`Unknown tool: ${name}`);
  }
}

function sendResponse(id, result) {
  const resp = {
    jsonrpc: '2.0',
    id,
    result
  };
  process.stdout.write(JSON.stringify(resp) + '\n');
}

function sendError(id, code, message) {
  const resp = {
    jsonrpc: '2.0',
    id,
    error: {
      code,
      message
    }
  };
  process.stdout.write(JSON.stringify(resp) + '\n');
}

async function main() {
  const rl = readline.createInterface({
    input: process.stdin,
    output: process.stdout,
    terminal: false
  });

  rl.on('line', async (line) => {
    line = line.trim();
    if (!line) return;

    let req;
    try {
      req = JSON.parse(line);
    } catch (err) {
      sendError(null, -32700, 'Parse error: invalid JSON');
      return;
    }

    const { id, method, params } = req;

    try {
      if (method === 'initialize') {
        sendResponse(id, {
          protocolVersion: '2024-11-05',
          capabilities: {
            tools: {}
          },
          serverInfo: {
            name: SERVER_NAME,
            version: SERVER_VERSION
          }
        });
      } else if (method === 'tools/list') {
        sendResponse(id, {
          tools: TOOLS
        });
      } else if (method === 'tools/call') {
        const { name, arguments: toolArgs } = params || {};
        try {
          const resultText = await handleToolCall(name, toolArgs || {});
          sendResponse(id, {
            content: [
              {
                type: 'text',
                text: typeof resultText === 'string' ? resultText : JSON.stringify(resultText, null, 2)
              }
            ],
            isError: false
          });
        } catch (err) {
          sendResponse(id, {
            content: [
              {
                type: 'text',
                text: `Error executing ${name}: ${err.message}`
              }
            ],
            isError: true
          });
        }
      } else if (method === 'notifications/initialized') {
        // Notification, no response required
      } else if (method === 'ping') {
        sendResponse(id, {});
      } else {
        sendResponse(id, {});
      }
    } catch (err) {
      sendError(id, -32603, `Internal error: ${err.message}`);
    }
  });

  process.on('SIGINT', () => {
    if (bridge) bridge.disconnect();
    process.exit(0);
  });
  process.on('SIGTERM', () => {
    if (bridge) bridge.disconnect();
    process.exit(0);
  });
}

main().catch((err) => {
  console.error('Fatal MCP Server error:', err);
  process.exit(1);
});
