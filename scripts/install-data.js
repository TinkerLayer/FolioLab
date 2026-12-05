'use strict';
// One command on every system for the optional reference data: finds Python the way the hub does (LAB_PYTHON,
// per-user install, py launcher, PATH) and runs tools/install_data.py with the same arguments.
//   npm run data                  install everything that needs no key (asks once for the terms)
//   npm run data -- --yes         accept the terms without the question
//   npm run data -- --dry-run     show what would be done
const path = require('path');
const { spawnSync } = require('child_process');
const { findPython } = require('../server/modules');

const py = findPython();
if (!py) {
  console.error('Python 3.10 or newer was not found. Install it (python.org; Windows: winget install Python.Python.3.12; ' +
    'macOS: brew install python; Debian/Ubuntu: apt install python3) or set LAB_PYTHON to its path, then run this again.');
  process.exit(1);
}
const r = spawnSync(py.cmd, [...py.pre, path.join(__dirname, '..', 'tools', 'install_data.py'), ...process.argv.slice(2)], {
  stdio: 'inherit',
  windowsHide: true,
});
process.exit(r.status == null ? 1 : r.status);
