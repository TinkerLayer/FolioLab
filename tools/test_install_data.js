'use strict';
// The one-stop command for the optional reference data: the Node wrapper finds Python and runs tools/install_data.py;
// a dry run lists every keyless part with its terms and touches nothing. No network.
// Usage: node tools/test_install_data.js
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const ROOT = path.join(__dirname, '..');
const { findPython } = require('../server/modules');
if (!findPython()) {
  console.log('install data: skipped (no Python 3.10+ found)');
  process.exit(0);
}
const cache = path.join(ROOT, 'tools', 'fetch_cache');
const before = fs.existsSync(cache) ? fs.readdirSync(cache).sort().join(',') : null;
const env = { ...process.env };
delete env.MP_API_KEY;                                   // the key part must not be planned without a key

const r = spawnSync(process.execPath, [path.join(ROOT, 'scripts', 'install-data.js'), '--dry-run', '--no-pip'], { encoding: 'utf8', env });
assert.equal(r.status, 0, r.stderr || r.stdout);
for (const part of ['pka', 'srd46', 'asd', 'burcat', 'openspecy']) assert.ok(r.stdout.includes(part), `lists ${part}`);
assert.ok(/mp\s+\[skipped\]|mp\s+\[installed\]/.test(r.stdout), 'Materials Project only with a key');
assert.ok(/dry run|Everything is installed/.test(r.stdout), 'dry run writes nothing');
assert.ok(/CC BY-NC|Everything is installed/.test(r.stdout), 'the terms are printed before anything is fetched');
const after = fs.existsSync(cache) ? fs.readdirSync(cache).sort().join(',') : null;
assert.equal(after, before, 'the dry run did not download');

const l = spawnSync(process.execPath, [path.join(ROOT, 'scripts', 'install-data.js'), '--list'], { encoding: 'utf8', env });
assert.equal(l.status, 0, l.stderr || l.stdout);
assert.ok(l.stdout.includes('terms:') && l.stdout.includes('cite:'), '--list shows terms and citations');

// without a terminal and without --yes nothing is installed (exit 2), so a script cannot accept the terms by accident
const n = spawnSync(process.execPath, [path.join(ROOT, 'scripts', 'install-data.js'), '--no-pip'], { encoding: 'utf8', env, input: '' });
assert.ok(n.status === 2 || /Everything is installed/.test(n.stdout), 'asks for --yes when it cannot ask');
console.log('install data: ok');
