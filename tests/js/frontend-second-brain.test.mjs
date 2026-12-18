import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const root = new URL("../../frontend/", import.meta.url);
const [html, script] = await Promise.all([
  readFile(new URL("index.html", root), "utf8"),
  readFile(new URL("src/second-brain.js", root), "utf8"),
]);
const panel = html.match(/<div id="tab-panel-second-brain"[\s\S]*?(?=<div id="tab-panel-remote-access")/)?.[0] || "";

test("Second Brain UI offers browser authorization to Notion without GitHub tokens", () => {
  assert.match(panel, /Segundo cérebro no Notion/);
  assert.match(panel, /Conectar ao Notion/);
  assert.match(panel, /Importar memórias/);
  assert.doesNotMatch(panel, /GitHub|github|segundo-brain-token|second-brain-repo/);
  assert.match(script, /\/api\/second-brain\/connect/);
  assert.match(script, /\/api\/second-brain\/status/);
  assert.match(script, /\/api\/second-brain\/disconnect/);
  assert.doesNotMatch(script, /github|GitHub|PERSONAL_ACCESS_TOKEN/);
});

test("legacy browser-stored GitHub credentials are removed from this feature", () => {
  assert.match(script, /indexedDB\.deleteDatabase\("ultron-second-brain"\)/);
  assert.doesNotMatch(script, /SECOND_BRAIN_GITHUB_TOKEN|token-refined|github_pat_/i);
});
