import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {JSDOM} from '../../frontend/node_modules/jsdom/lib/api.js';

test('buyer sees ULTRON and JINX as the suggested agent identities',()=>{
  const dom=new JSDOM(readFileSync(new URL('../../frontend/index.html',import.meta.url),'utf8'));
  try{assert.equal(dom.window.document.getElementById('setting-agent-name').placeholder,'Ex: ULTRON, JINX...')}
  finally{dom.window.close()}
});
