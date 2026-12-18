import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import vm from 'node:vm';

const ts = createRequire(new URL('../../frontend/package.json', import.meta.url))('typescript');

export function loadModule(name, globals = {}) {
  const source = readFileSync(new URL('../../frontend/src/' + name + '.ts', import.meta.url), 'utf8');
  const {outputText} = ts.transpileModule(source, {
    compilerOptions: {module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020},
  });
  const exports = {};
  vm.runInNewContext(outputText, {exports, ...globals});
  return exports;
}
