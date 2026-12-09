'use strict';
// Starts every analysis module through the running hub and checks that each one answers (its health URL).
// Usage: node scripts/module-check.js [--only=id,id]   (server must be running; FOLIO_PORT, default 4330)
// Exit code 0: every module started and answered; 1: at least one did not; 2: the hub could not be reached.
// 127.0.0.1, not localhost: the hub listens on IPv4 only, and where localhost resolves to ::1 first (Ubuntu,
// Node 18) a fetch to localhost is refused.
const BASE = `http://${process.env.FOLIO_HOST || '127.0.0.1'}:${process.env.FOLIO_PORT || 4330}`;
const H = { 'X-Folio': '1', 'Content-Type': 'application/json' };

async function api(method, url) {
  const r = await fetch(BASE + url, { method, headers: H });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || `HTTP ${r.status}`);
  return data;
}

(async () => {
  const only = process.argv.find((a) => a.startsWith('--only='));
  let mods = await api('GET', '/api/modules');
  if (only) mods = mods.filter((m) => only.slice(7).split(',').includes(m.id));
  let failed = 0;
  for (const m of mods) {
    const t0 = Date.now();
    let line;
    try {
      const info = await api('POST', `/api/modules/${m.id}/start`);
      if (info.state !== 'running' || !info.url) throw new Error(`state ${info.state}${info.error ? `: ${info.error}` : ''}`);
      const r = await fetch(BASE + info.url, { headers: H });
      if (!r.ok) throw new Error(`page ${info.url}: HTTP ${r.status}`);
      line = `ok      ${m.id.padEnd(18)} ${((Date.now() - t0) / 1000).toFixed(1)}s`;
    } catch (e) {
      failed++;
      line = `FAILED  ${m.id.padEnd(18)} ${e.message}`;
    }
    console.log(line);
    await api('POST', `/api/modules/${m.id}/stop`).catch(() => {});
  }
  console.log(failed ? `${failed} of ${mods.length} module(s) failed` : `All ${mods.length} modules started.`);
  process.exit(failed ? 1 : 0);
})().catch((e) => {
  console.error(`Hub not reachable at ${BASE}: ${e.message}`);
  process.exit(2);
});
