#!/usr/bin/env node
// check-versions.mjs - compare a project's TypeScript/Node toolchain against the version floor.
//
// Usage: node check-versions.mjs [projectDir] [--json]
//   projectDir defaults to the current working directory.
//   --json     prints machine-readable output instead of a table.
//
// Zero dependencies. Requires Node >= 24.
// Exit code: 1 if any tool is BELOW its floor, 2 on usage error, else 0.
//
// Statuses:
//   OK        installed (or, if not installed, the lowest version the declared range allows) >= floor
//   BELOW     that version < floor
//   MISSING   declared in package.json but not installed (run the package manager's install)
//   NOT USED  neither declared nor installed
//   ABOVE     major is higher than `maxMajor` (only @types/node: its major should track the Node runtime major)

import { execFile } from 'node:child_process';
import { readFile, readdir, stat } from 'node:fs/promises';
import path from 'node:path';

/** Version floor. */
const FLOORS = {
  typescript: { min: '7.0.2' },
  vitest: { min: '5.0.5' },
  '@vitest/coverage-v8': { min: '5.0.5' },
  vite: { min: '8.3.5' },
  tsdown: { min: '0.23.4' },
  oxlint: { min: '1.90.0' },
  'oxlint-tsgolint': { min: '7.0.2005' },
  '@types/node': { min: '24.0.0', maxMajor: 24 },
  node: { min: '24.11.0', runtime: true },
  pnpm: { min: '12.0.0', runtime: true },
};

const DEP_FIELDS = ['dependencies', 'devDependencies', 'optionalDependencies', 'peerDependencies'];
const PNPM_TIMEOUT_MS = 5000;

// ---------- semver helpers (x.y.z, prerelease ignored except as tie-breaker) ----------

/** @returns {[number, number, number, boolean] | null} major, minor, patch, hasPrerelease */
function parseVersion(text) {
  const m = /^v?(\d+)(?:\.(\d+|x|\*))?(?:\.(\d+|x|\*))?(-[0-9A-Za-z.-]+)?/.exec(String(text).trim());
  if (!m) return null;
  const num = (s) => (s === undefined || s === 'x' || s === '*' ? 0 : Number(s));
  return [num(m[1]), num(m[2]), num(m[3]), Boolean(m[4])];
}

function compare(a, b) {
  const pa = parseVersion(a);
  const pb = parseVersion(b);
  if (!pa || !pb) return Number.NaN;
  for (let i = 0; i < 3; i++) {
    if (pa[i] !== pb[i]) return pa[i] < pb[i] ? -1 : 1;
  }
  if (pa[3] !== pb[3]) return pa[3] ? -1 : 1;
  return 0;
}

const fmt = (p) => `${p[0]}.${p[1]}.${p[2]}`;

/**
 * Lowest version a range allows, or null if unknown (`*`, `latest`, git/file/workspace specs).
 * Handles `^`, `~`, `>=`, `=`, bare versions, `x` wildcards, hyphen ranges, `||`, `npm:alias@range`.
 */
function rangeMinimum(range) {
  let r = String(range).trim();
  if (r.startsWith('npm:')) r = r.slice(r.lastIndexOf('@') + 1);
  if (r.startsWith('workspace:')) r = r.slice('workspace:'.length);
  if (r === '' || r === '*' || r === 'latest' || /^(file|link|git|github|https?):/.test(r)) return null;
  let best = null;
  for (const alt of r.split('||')) {
    const comparators = alt.trim().split(/\s+/).filter(Boolean);
    let low = null;
    for (const c of comparators) {
      if (c === '-') continue;
      const m = /^(\^|~|>=|>|=|<=|<)?(.*)$/.exec(c);
      const op = m[1] ?? '';
      if (op === '<' || op === '<=') { low ??= '0.0.0'; continue; }
      const p = parseVersion(m[2]);
      if (!p) continue;
      let v = fmt(p);
      if (op === '>') v = `${p[0]}.${p[1]}.${p[2] + 1}`;
      if (low === null || compare(v, low) > 0) low = v;
    }
    if (low !== null && (best === null || compare(low, best) < 0)) best = low;
  }
  return best;
}

// ---------- file helpers ----------

async function readJson(file) {
  try {
    return JSON.parse(await readFile(file, 'utf8'));
  } catch {
    return null;
  }
}

async function isDir(p) {
  try {
    return (await stat(p)).isDirectory();
  } catch {
    return false;
  }
}

function unquote(s) {
  const t = s.trim();
  if ((t.startsWith("'") && t.endsWith("'")) || (t.startsWith('"') && t.endsWith('"'))) return t.slice(1, -1);
  return t;
}

function stripComment(line) {
  // Remove ` # comment` outside quotes (good enough for catalog/packages entries).
  let quote = null;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (quote) { if (ch === quote) quote = null; continue; }
    if (ch === '"' || ch === "'") quote = ch;
    else if (ch === '#' && (i === 0 || /\s/.test(line[i - 1]))) return line.slice(0, i);
  }
  return line;
}

/**
 * Minimal line-based reader for pnpm-workspace.yaml: `packages`, `catalog` and `catalogs`.
 * @returns {{ packages: string[], catalog: Record<string,string>, catalogs: Record<string, Record<string,string>> }}
 */
function parseWorkspaceYaml(text) {
  const out = { packages: [], catalog: {}, catalogs: {} };
  let section = null;
  let catalogName = null;
  let catalogIndent = -1;
  for (const raw of text.split(/\r?\n/)) {
    const line = stripComment(raw).replace(/\s+$/, '');
    if (line.trim() === '') continue;
    const indent = line.length - line.trimStart().length;
    const body = line.trim();
    if (indent === 0) {
      catalogName = null;
      if (/^packages\s*:/.test(body)) section = 'packages';
      else if (/^catalog\s*:\s*$/.test(body)) section = 'catalog';
      else if (/^catalogs\s*:\s*$/.test(body)) section = 'catalogs';
      else section = null;
      const inline = /^packages\s*:\s*\[(.*)\]\s*$/.exec(body);
      if (inline) out.packages.push(...inline[1].split(',').map(unquote).filter(Boolean));
      continue;
    }
    if (section === 'packages' && body.startsWith('-')) {
      out.packages.push(unquote(body.slice(1)));
    } else if (section === 'catalog') {
      const kv = splitKeyValue(body);
      if (kv) out.catalog[kv[0]] = kv[1];
    } else if (section === 'catalogs') {
      if (catalogName === null || indent <= catalogIndent) {
        const nameMatch = /^(['"]?[^'":]+['"]?)\s*:\s*$/.exec(body);
        if (nameMatch) {
          catalogName = unquote(nameMatch[1]);
          catalogIndent = indent;
          out.catalogs[catalogName] ??= {};
          continue;
        }
      }
      if (catalogName !== null && indent > catalogIndent) {
        const kv = splitKeyValue(body);
        if (kv) out.catalogs[catalogName][kv[0]] = kv[1];
      }
    }
  }
  return out;
}

function splitKeyValue(body) {
  // Keys may be quoted and contain `@` and `/`, e.g. '@types/node': ^24.0.0
  const m = /^('[^']*'|"[^"]*"|[^:\s][^:]*?)\s*:\s*(.+)$/.exec(body);
  if (!m) return null;
  return [unquote(m[1]), unquote(m[2])];
}

/** Expand simple workspace globs: literal dirs, `dir/*`, `dir/**` (one level below dir only). */
async function expandWorkspaceGlobs(root, patterns) {
  const dirs = new Set();
  for (const pattern of patterns) {
    if (pattern.startsWith('!')) continue;
    const clean = pattern.replace(/\/+$/, '');
    const star = clean.indexOf('*');
    if (star === -1) {
      if (await isDir(path.join(root, clean))) dirs.add(path.join(root, clean));
      continue;
    }
    const base = path.join(root, clean.slice(0, star).replace(/\/+$/, ''));
    let entries = [];
    try {
      entries = await readdir(base, { withFileTypes: true });
    } catch {
      continue;
    }
    for (const e of entries) {
      if (e.isDirectory() && e.name !== 'node_modules' && !e.name.startsWith('.')) dirs.add(path.join(base, e.name));
    }
  }
  return [...dirs];
}

function declaredIn(pkgJson, name, ws) {
  if (!pkgJson) return null;
  for (const field of DEP_FIELDS) {
    const spec = pkgJson[field]?.[name];
    if (typeof spec !== 'string') continue;
    if (spec.startsWith('catalog:')) {
      const catName = spec.slice('catalog:'.length).trim();
      const resolved = catName === '' || catName === 'default' ? ws.catalog[name] : ws.catalogs[catName]?.[name];
      return { spec, range: resolved ?? null };
    }
    return { spec, range: spec };
  }
  return null;
}

async function installedVersion(dir, name) {
  const j = await readJson(path.join(dir, 'node_modules', ...name.split('/'), 'package.json'));
  return typeof j?.version === 'string' ? j.version : null;
}

function runPnpmVersion(cwd) {
  return new Promise((resolve) => {
    execFile(
      'pnpm',
      ['--version'],
      { cwd, timeout: PNPM_TIMEOUT_MS, shell: process.platform === 'win32', windowsHide: true },
      (err, stdout) => resolve(err ? null : String(stdout).trim().split(/\s+/).pop() || null),
    );
  });
}

function declaredPnpm(pkg) {
  if (!pkg) return null;
  const pms = pkg.devEngines?.packageManager;
  for (const pm of Array.isArray(pms) ? pms : pms ? [pms] : []) {
    if (pm?.name === 'pnpm' && typeof pm.version === 'string') return pm.version;
  }
  if (typeof pkg.packageManager === 'string' && pkg.packageManager.startsWith('pnpm@')) {
    return pkg.packageManager.slice(5).split('+')[0];
  }
  return typeof pkg.engines?.pnpm === 'string' ? pkg.engines.pnpm : null;
}

function declaredNode(pkg) {
  if (!pkg) return null;
  const rts = pkg.devEngines?.runtime;
  for (const rt of Array.isArray(rts) ? rts : rts ? [rts] : []) {
    if (rt?.name === 'node' && typeof rt.version === 'string') return rt.version;
  }
  return typeof pkg.engines?.node === 'string' ? pkg.engines.node : null;
}

// ---------- main ----------

function lowest(versions) {
  return versions.reduce((a, b) => (a === null || compare(b, a) < 0 ? b : a), null);
}

function statusFor(tool, floor, declaredRange, installed) {
  const notes = [];
  const declMin = declaredRange ? rangeMinimum(declaredRange) : null;
  let effective = installed;
  let status;
  if (installed === null && declaredRange === null) return { status: 'NOT USED', notes };
  if (installed === null) {
    if (declMin !== null && compare(declMin, floor.min) < 0) {
      status = 'BELOW';
      effective = declMin;
    } else {
      status = 'MISSING';
    }
    notes.push('not installed');
  } else {
    status = compare(installed, floor.min) < 0 ? 'BELOW' : 'OK';
  }
  if (status === 'OK' && declMin !== null && compare(declMin, floor.min) < 0) {
    notes.push(`declared range allows ${declMin} < floor; raise it to ^${floor.min}`);
  }
  if ((status === 'OK' || status === 'MISSING') && floor.maxMajor !== undefined) {
    const p = parseVersion(effective ?? declMin ?? '');
    if (p && p[0] > floor.maxMajor) {
      status = 'ABOVE';
      notes.push(`major ${p[0]} > runtime major ${floor.maxMajor}: types expose APIs the runtime lacks`);
    }
  }
  return { status, notes, effective };
}

async function main() {
  const args = process.argv.slice(2);
  const json = args.includes('--json');
  const positional = args.filter((a) => !a.startsWith('--'));
  if (args.some((a) => a.startsWith('--') && a !== '--json') || positional.length > 1) {
    process.stderr.write('Usage: node check-versions.mjs [projectDir] [--json]\n');
    process.exitCode = 2;
    return;
  }
  const root = path.resolve(positional[0] ?? process.cwd());
  const rootPkg = await readJson(path.join(root, 'package.json'));
  if (!rootPkg) {
    process.stderr.write(`No readable package.json in ${root}\n`);
    process.exitCode = 2;
    return;
  }
  let ws = { packages: [], catalog: {}, catalogs: {} };
  try {
    ws = parseWorkspaceYaml(await readFile(path.join(root, 'pnpm-workspace.yaml'), 'utf8'));
  } catch {
    // not a pnpm workspace: catalogs unavailable
  }
  const memberDirs = await expandWorkspaceGlobs(root, ws.packages);
  const members = [];
  for (const dir of memberDirs) {
    const pkg = await readJson(path.join(dir, 'package.json'));
    if (pkg) members.push({ dir, pkg });
  }

  const rows = [];
  for (const [tool, floor] of Object.entries(FLOORS)) {
    let declared = null;
    let installed = null;
    let where = null;
    if (tool === 'node') {
      declared = declaredNode(rootPkg);
      installed = process.version.replace(/^v/, '');
    } else if (tool === 'pnpm') {
      declared = declaredPnpm(rootPkg);
      installed = await runPnpmVersion(root);
      if (installed === null && declared === null) {
        rows.push({ tool, declared: null, installed: null, floor: floor.min, status: 'NOT USED', notes: ['pnpm not found on PATH'] });
        continue;
      }
      if (installed === null) {
        rows.push({ tool, declared, installed: null, floor: floor.min, status: 'MISSING', notes: ['pnpm not found on PATH (skipped)'] });
        continue;
      }
    } else {
      const fromRoot = declaredIn(rootPkg, tool, ws);
      const declaredRanges = [];
      if (fromRoot) declaredRanges.push(fromRoot);
      const installs = [];
      const rootInstalled = await installedVersion(root, tool);
      if (rootInstalled) installs.push(rootInstalled);
      for (const m of members) {
        const d = declaredIn(m.pkg, tool, ws);
        if (d) declaredRanges.push(d);
        const v = await installedVersion(m.dir, tool);
        if (v) installs.push(v);
      }
      // Report the declaration with the lowest minimum (most permissive) and the lowest installed copy.
      let chosen = null;
      for (const d of declaredRanges) {
        const min = d.range ? rangeMinimum(d.range) : null;
        const cur = chosen?.range ? rangeMinimum(chosen.range) : null;
        if (chosen === null || (min !== null && (cur === null || compare(min, cur) < 0))) chosen = d;
      }
      declared = chosen ? chosen.range ?? chosen.spec : null;
      installed = lowest(installs);
      const distinct = [...new Set(installs)];
      where = distinct.length > 1 ? `${distinct.length} installed versions: ${distinct.join(', ')}` : null;
      if (chosen && chosen.range === null) where = `unresolved ${chosen.spec}`;
    }
    const declaredRange = declared && /\d/.test(declared) ? declared : null;
    const { status, notes } = statusFor(tool, floor, declaredRange, installed);
    if (where) notes.unshift(where);
    rows.push({ tool, declared, installed, floor: floor.min, status, notes });
  }

  const below = rows.some((r) => r.status === 'BELOW');
  if (json) {
    process.stdout.write(`${JSON.stringify({ projectDir: root, ok: !below, tools: rows }, null, 2)}\n`);
  } else {
    const header = ['tool', 'declared', 'installed', 'floor', 'status'];
    const table = rows.map((r) => [r.tool, r.declared ?? '-', r.installed ?? '-', r.floor, r.status]);
    const widths = header.map((h, i) => Math.max(h.length, ...table.map((row) => row[i].length)));
    const line = (cells) => cells.map((c, i) => c.padEnd(widths[i])).join(' | ').trimEnd();
    const out = [line(header), widths.map((w) => '-'.repeat(w)).join('-|-')];
    for (const [i, row] of table.entries()) {
      out.push(line(row));
      for (const n of rows[i].notes) out.push(`  note: ${n}`);
    }
    out.push('', below ? 'Result: BELOW floor - upgrade the tools marked BELOW.' : 'Result: meets the version floor.');
    process.stdout.write(`${out.join('\n')}\n`);
  }
  if (below) process.exitCode = 1;
}

await main();
