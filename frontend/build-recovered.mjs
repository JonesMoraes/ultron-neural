import { access, cp, rm } from 'node:fs/promises';

const recovered = new URL('./recovered/', import.meta.url);
const output = new URL('./dist/', import.meta.url);
const panels = ['ultron-dependencies.js', 'ultron-localizacao.js', 'ultron-updates.js'];
await access(new URL('index.html', recovered));
for (const name of panels) await access(new URL('./public/' + name, import.meta.url));
await rm(output, { recursive: true, force: true });
await cp(recovered, output, { recursive: true });

for (const name of panels) await cp(new URL('./public/' + name, import.meta.url), new URL(name, output));
