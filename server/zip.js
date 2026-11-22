'use strict';
// Minimal ZIP reader/writer (deflate + store, no zip64) so the app needs no npm runtime deps.
const zlib = require('zlib');

const CRC_TABLE = (() => {
  const t = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    t[n] = c >>> 0;
  }
  return t;
})();

function crc32(buf) {
  if (typeof zlib.crc32 === 'function') return zlib.crc32(buf) >>> 0;
  let c = 0xffffffff;
  for (let i = 0; i < buf.length; i++) c = CRC_TABLE[(c ^ buf[i]) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

function dosDateTime(d) {
  const date = d instanceof Date ? d : new Date();
  const year = Math.max(1980, date.getFullYear());
  return {
    time: (date.getHours() << 11) | (date.getMinutes() << 5) | Math.floor(date.getSeconds() / 2),
    date: ((year - 1980) << 9) | ((date.getMonth() + 1) << 5) | date.getDate(),
  };
}

/** entries: [{ name: 'dir/file.tex', data: Buffer, mtime?: Date }] */
function createZip(entries) {
  const locals = [];
  const centrals = [];
  let offset = 0;
  for (const e of entries) {
    const name = Buffer.from(e.name, 'utf8');
    const data = e.data;
    const crc = crc32(data);
    let comp = zlib.deflateRawSync(data, { level: 6 });
    let method = 8;
    if (comp.length >= data.length) {
      comp = data;
      method = 0;
    }
    const { time, date } = dosDateTime(e.mtime);
    const lh = Buffer.alloc(30);
    lh.writeUInt32LE(0x04034b50, 0);
    lh.writeUInt16LE(20, 4);
    lh.writeUInt16LE(0x0800, 6); // UTF-8 names
    lh.writeUInt16LE(method, 8);
    lh.writeUInt16LE(time, 10);
    lh.writeUInt16LE(date, 12);
    lh.writeUInt32LE(crc, 14);
    lh.writeUInt32LE(comp.length, 18);
    lh.writeUInt32LE(data.length, 22);
    lh.writeUInt16LE(name.length, 26);
    lh.writeUInt16LE(0, 28);
    locals.push(lh, name, comp);

    const ch = Buffer.alloc(46);
    ch.writeUInt32LE(0x02014b50, 0);
    ch.writeUInt16LE(20, 4);
    ch.writeUInt16LE(20, 6);
    ch.writeUInt16LE(0x0800, 8);
    ch.writeUInt16LE(method, 10);
    ch.writeUInt16LE(time, 12);
    ch.writeUInt16LE(date, 14);
    ch.writeUInt32LE(crc, 16);
    ch.writeUInt32LE(comp.length, 20);
    ch.writeUInt32LE(data.length, 24);
    ch.writeUInt16LE(name.length, 28);
    ch.writeUInt32LE(offset, 42);
    centrals.push(ch, name);
    offset += lh.length + name.length + comp.length;
  }
  const cdSize = centrals.reduce((s, b) => s + b.length, 0);
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(entries.length, 8);
  end.writeUInt16LE(entries.length, 10);
  end.writeUInt32LE(cdSize, 12);
  end.writeUInt32LE(offset, 16);
  return Buffer.concat([...locals, ...centrals, end]);
}

// Limits against decompression bombs and hostile archives (a 200 MB run of zeros deflates to ~200 KB).
const ZIP_LIMITS = { maxEntries: 20000, maxEntryBytes: 256 * 1024 * 1024, maxTotalBytes: 1024 * 1024 * 1024 };
const mb = (n) => Math.round(n / 1048576);

/**
 * Returns [{ name, data, isDir }]. Entries that cannot be read (encrypted, unknown compression, ZIP64, wrong CRC)
 * are left out and listed in the array's `skipped` property as {name, reason}. An archive that exceeds a limit
 * (entry count, size of one entry, total size) throws.
 */
function readZip(buf, limits = {}) {
  const lim = { ...ZIP_LIMITS, ...limits };
  let eocd = -1;
  for (let i = buf.length - 22; i >= Math.max(0, buf.length - 65557); i--) {
    if (buf.readUInt32LE(i) === 0x06054b50) {
      eocd = i;
      break;
    }
  }
  if (eocd < 0) throw new Error('Not a valid ZIP file');
  const count = buf.readUInt16LE(eocd + 10);
  if (count > lim.maxEntries) throw new Error(`ZIP file has too many entries (${count}; the limit is ${lim.maxEntries})`);
  let p = buf.readUInt32LE(eocd + 16);
  const out = [];
  const skipped = [];
  let total = 0;
  for (let n = 0; n < count; n++) {
    if (p < 0 || p + 46 > buf.length || buf.readUInt32LE(p) !== 0x02014b50) throw new Error('Corrupt ZIP central directory');
    const flags = buf.readUInt16LE(p + 8);
    const method = buf.readUInt16LE(p + 10);
    const crc = buf.readUInt32LE(p + 16);
    const compSize = buf.readUInt32LE(p + 20);
    const size = buf.readUInt32LE(p + 24);
    const nameLen = buf.readUInt16LE(p + 28);
    const extraLen = buf.readUInt16LE(p + 30);
    const commentLen = buf.readUInt16LE(p + 32);
    const localOff = buf.readUInt32LE(p + 42);
    const name = buf.slice(p + 46, p + 46 + nameLen).toString(flags & 0x0800 ? 'utf8' : 'latin1');
    p += 46 + nameLen + extraLen + commentLen;
    const clean = name.replace(/\\/g, '/');
    const isDir = name.endsWith('/');
    if (isDir) {
      out.push({ name: clean, data: Buffer.alloc(0), isDir });
      continue;
    }
    if (flags & 1) { skipped.push({ name: clean, reason: 'encrypted' }); continue; }
    if (compSize === 0xffffffff || size === 0xffffffff || localOff === 0xffffffff) { skipped.push({ name: clean, reason: 'ZIP64 is not supported' }); continue; }
    if (method !== 0 && method !== 8) { skipped.push({ name: clean, reason: `unsupported compression (method ${method})` }); continue; }
    if (size > lim.maxEntryBytes) throw new Error(`"${clean}" is too large to import (${mb(size)} MB; the limit is ${mb(lim.maxEntryBytes)} MB)`);
    if (localOff + 30 > buf.length) throw new Error('Corrupt ZIP file');
    const lNameLen = buf.readUInt16LE(localOff + 26);
    const lExtraLen = buf.readUInt16LE(localOff + 28);
    const start = localOff + 30 + lNameLen + lExtraLen;
    const raw = buf.slice(start, start + compSize);
    let data;
    try {
      data = method === 0 ? raw : zlib.inflateRawSync(raw, { maxOutputLength: Math.max(1, Math.min(lim.maxEntryBytes, size + 1)) });
    } catch (e) {
      if (e && e.code === 'ERR_BUFFER_TOO_LARGE') throw new Error(`"${clean}" expands to more than its stated size; the ZIP file looks damaged or hostile`);
      skipped.push({ name: clean, reason: 'damaged data' });
      continue;
    }
    total += data.length;
    if (total > lim.maxTotalBytes) throw new Error(`The ZIP file expands to more than ${mb(lim.maxTotalBytes)} MB; it was not imported`);
    if (crc32(data) !== crc) { skipped.push({ name: clean, reason: 'checksum mismatch (file damaged)' }); continue; }
    out.push({ name: clean, data, isDir });
  }
  out.skipped = skipped;
  return out;
}

module.exports = { createZip, readZip, crc32, ZIP_LIMITS };
