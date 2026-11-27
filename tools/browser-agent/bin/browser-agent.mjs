#!/usr/bin/env node
import fs from 'node:fs';
import path from 'node:path';
import { findPipePath, BrowserBridge } from '../src/bridge.mjs';
import { loadSession, saveSession } from '../src/session.mjs';

function parseArgs(args) {
  const flags = {};
  const positional = [];

  for (let i = 0; i < args.length; i++) {
    const arg = args[i];
    if (arg.startsWith('--')) {
      const key = arg.slice(2);
      if (i + 1 < args.length && !args[i + 1].startsWith('--')) {
        flags[key] = args[i + 1];
        i++;
      } else {
        flags[key] = true;
      }
    } else {
      positional.push(arg);
    }
  }

  return { command: positional[0], args: positional.slice(1), flags };
}

function printHelp() {
  console.log(`
browser-agent - Control Dani's Google Chrome via the official Codex Chrome extension

Usage:
  browser-agent status                          Check connection and view open tabs
  browser-agent tabs                            List open tabs
  browser-agent use <tabId>                     Set the active tab for subsequent commands
  browser-agent open <url>                      Open a new tab in Chrome with the given URL
  browser-agent goto <url> [--tab <id>]         Navigate active or specified tab to URL
  browser-agent snap [--tab <id>] [--max <n>]   Extract interactive elements with [ref=eX]
  browser-agent click <ref|css> [--tab <id>]    Click an element by ref (e.g. e1) or selector
  browser-agent type <ref|css> <text> [--submit] Type text into an element
  browser-agent scroll <up|down|top|bottom>     Scroll viewport
  browser-agent screenshot [file]               Save tab screenshot as PNG
  browser-agent eval "<code>" [--tab <id>]      Evaluate JavaScript in page
  browser-agent close [tabId]                   Close active or specified tab

Examples:
  browser-agent open https://news.ycombinator.com
  browser-agent snap
  browser-agent click e12
  browser-agent type e3 "Artificial Intelligence" --submit
  browser-agent screenshot page.png
`);
}

async function main() {
  const rawArgs = process.argv.slice(2);
  if (rawArgs.length === 0 || rawArgs.includes('-h') || rawArgs.includes('--help')) {
    printHelp();
    return;
  }

  const { command, args, flags } = parseArgs(rawArgs);
  const session = loadSession();

  let pipePath;
  try {
    pipePath = await findPipePath();
  } catch (err) {
    console.error(`\x1b[31mError:\x1b[0m ${err.message}`);
    process.exit(1);
  }

  const bridge = new BrowserBridge(pipePath, session);

  try {
    await bridge.connect();

    switch (command) {
      case 'status': {
        const info = await bridge.getInfo();
        console.log(`\x1b[32m✔ Connected to ${info.name} (${info.family}) v${info.version}\x1b[0m`);
        console.log(`Pipe: ${pipePath}`);
        console.log(`Session ID: ${session.sessionId}`);
        console.log(`Active Tab ID: ${session.activeTabId || '(none selected)'}`);

        const tabs = await bridge.getUserTabs();
        console.log(`\nOpen Chrome Tabs (${tabs.length}):`);
        for (const t of tabs) {
          const isSelected = t.id === session.activeTabId;
          const marker = isSelected ? '\x1b[36m➔\x1b[0m' : ' ';
          console.log(` ${marker} [ID: ${t.id}] ${t.active ? '(Current in Chrome)' : ''} ${t.title || 'Untitled'}\n     ${t.url}`);
        }
        break;
      }

      case 'tabs': {
        const tabs = await bridge.getUserTabs();
        console.log(`\nOpen Chrome Tabs (${tabs.length}):`);
        for (const t of tabs) {
          const isSelected = t.id === session.activeTabId;
          const marker = isSelected ? '\x1b[36m➔\x1b[0m' : ' ';
          console.log(` ${marker} [ID: ${t.id}] ${t.title || 'Untitled'}\n     ${t.url}`);
        }
        break;
      }

      case 'use': {
        const targetId = args[0];
        if (!targetId) {
          console.error('Usage: browser-agent use <tabId>');
          process.exit(1);
        }
        const numId = Number(targetId);
        await bridge.ensureTabReady(numId);
        session.activeTabId = numId;
        saveSession(session);
        console.log(`\x1b[32m✔ Active tab set to [ID: ${numId}]\x1b[0m`);
        break;
      }

      case 'open': {
        const url = args[0];
        if (!url) {
          console.error('Usage: browser-agent open <url> [--reuse|--new-tab]');
          process.exit(1);
        }
        const reuse = Boolean(flags.reuse) && !Boolean(flags['new-tab']);
        const tab = reuse
          ? await bridge.openOrNavigate(url, { newTab: false })
          : await bridge.createTab(url);
        if (tab && tab.id) {
          session.activeTabId = tab.id;
          session.activeTabUpdatedAt = new Date().toISOString();
          saveSession(session);
        }
        const modeTxt = tab?.reused ? 'Reused tab' : 'Opened tab';
        console.log(`\x1b[32m✔ ${modeTxt} [ID: ${tab.id}]\x1b[0m URL: ${url}`);
        break;
      }

      case 'goto': {
        const url = args[0];
        if (!url) {
          console.error('Usage: browser-agent goto <url>');
          process.exit(1);
        }
        const tabId = await bridge.resolveActiveTab(flags.tab);
        console.log(`Navigating tab [ID: ${tabId}] to ${url}...`);
        await bridge.navigateTab(tabId, url);
        console.log(`\x1b[32m✔ Navigated to ${url}\x1b[0m`);
        break;
      }

      case 'snap': {
        const tabId = await bridge.resolveActiveTab(flags.tab);
        const max = flags.max ? Number(flags.max) : 120;
        const res = await bridge.snap(tabId, max);

        console.log(`\n\x1b[1mTitle:\x1b[0m ${res.title}`);
        console.log(`\x1b[1mURL:\x1b[0m   ${res.url}`);
        console.log(`\x1b[1mTab ID:\x1b[0m ${tabId} | Interactive Elements: ${res.visibleCount}/${res.totalInteractive}\n`);

        for (const el of res.elements) {
          const typeStr = el.type ? ` [${el.type}]` : '';
          const label = el.text ? ` "${el.text}"` : '';
          console.log(`  [ref=${el.ref}] <${el.tag}> ${el.role}${typeStr}${label}`);
        }

        if (flags.screenshot) {
          const shotFile = typeof flags.screenshot === 'string' ? flags.screenshot : 'snapshot.png';
          const buf = await bridge.captureScreenshot(tabId);
          fs.writeFileSync(shotFile, buf);
          console.log(`\n\x1b[32m✔ Screenshot saved to ${shotFile}\x1b[0m`);
        }
        break;
      }

      case 'move': {
        const x = Number(args[0]);
        const y = Number(args[1]);
        if (isNaN(x) || isNaN(y)) {
          console.error('Usage: browser-agent move <x> <y>');
          process.exit(1);
        }
        const tabId = await bridge.resolveActiveTab(flags.tab);
        const res = await bridge.moveMouse(tabId, x, y);
        console.log(`\x1b[32m✔ Mouse moved to:\x1b[0m (${res.x}, ${res.y})`);
        break;
      }

      case 'click': {
        const refOrSelector = args.join(' ').trim();
        if (!refOrSelector) {
          console.error('Usage: browser-agent click <ref|selector|text>');
          process.exit(1);
        }
        const tabId = await bridge.resolveActiveTab(flags.tab);
        const res = await bridge.click(tabId, refOrSelector);
        if (res.navigated && res.urlAfter) {
          const tabNote = res.openedNewTab ? ' (nova aba focada)' : '';
          console.log(`\x1b[32m✔ Clicked:\x1b[0m ${res.target} -> Navegou para: ${res.urlAfter}${tabNote}`);
        } else if (res.resolvedHref && res.urlAfter === res.urlBefore) {
          console.log(`\x1b[33m⚠ Clicked:\x1b[0m ${res.target} (ATENÇÃO: a URL permaneceu ${res.urlAfter} — NÃO afirme que a página abriu sem verificar com browser_inspect_page)`);
        } else {
          console.log(`\x1b[32m✔ Clicked:\x1b[0m ${res.target} (sem troca de URL; página atual: ${res.urlAfter || 'mesma página'})`);
        }
        break;
      }

      case 'type': {
        const refOrSelector = args[0];
        const text = args.slice(1).join(' ');
        if (!refOrSelector || text === undefined) {
          console.error('Usage: browser-agent type <ref|selector> <text> [--submit] [--clear]');
          process.exit(1);
        }
        const tabId = await bridge.resolveActiveTab(flags.tab);
        const submit = Boolean(flags.submit);
        const clear = Boolean(flags.clear);
        const res = await bridge.type(tabId, refOrSelector, text, { submit, clear });
        console.log(`\x1b[32m✔ Typed:\x1b[0m "${res.value}"${res.submitted ? ' (submitted)' : ''}`);
        break;
      }

      case 'scroll': {
        const dir = args[0] || 'down';
        const amount = args[1] ? Number(args[1]) : 500;
        const tabId = await bridge.resolveActiveTab(flags.tab);
        await bridge.scroll(tabId, dir, amount);
        console.log(`\x1b[32m✔ Scrolled ${dir} (${amount}px)\x1b[0m`);
        break;
      }

      case 'screenshot': {
        const targetPath = args[0] || 'screenshot.png';
        const tabId = await bridge.resolveActiveTab(flags.tab);
        const buf = await bridge.captureScreenshot(tabId);
        fs.writeFileSync(targetPath, buf);
        console.log(`\x1b[32m✔ Screenshot saved to: ${path.resolve(targetPath)}\x1b[0m (${buf.length} bytes)`);
        break;
      }

      case 'eval': {
        const expression = args.join(' ');
        if (!expression) {
          console.error('Usage: browser-agent eval "<code>"');
          process.exit(1);
        }
        const tabId = await bridge.resolveActiveTab(flags.tab);
        const result = await bridge.evalInTab(tabId, expression);
        console.log(result);
        break;
      }

      case 'close': {
        const targetId = args[0] ? Number(args[0]) : session.activeTabId;
        if (!targetId) {
          console.error('Usage: browser-agent close [tabId]');
          process.exit(1);
        }
        await bridge.closeTab(targetId);
        console.log(`\x1b[32m✔ Closed tab [ID: ${targetId}]\x1b[0m`);
        break;
      }

      default:
        console.error(`Unknown command: ${command}`);
        printHelp();
        process.exit(1);
    }
  } catch (err) {
    console.error(`\x1b[31mError:\x1b[0m ${err.message}`);
    process.exit(1);
  } finally {
    bridge.disconnect();
  }
}

main().catch(console.error);
