#!/usr/bin/env node
/**
 * Post-build fix: put appName back at the top level of the packed app.json.
 *
 * Why: zpm 3.4.x builds device.zip/app.json by flattening app.* onto the
 * package root, but never sets a root-level appName -- only i18n.<lang>.appName.
 * The watch reads i18n (fine), the Zepp phone app's app list reads the root
 * field and renders "NULL". Root cause, not a display glitch.
 *
 * Usage: node scripts/fix-appname.mjs [dist/*.zab]
 * Runs automatically from `npm run build` via the postbuild hook.
 */
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

const py = `
import io, json, os, sys, zipfile

def pick(manifest):
    z = manifest.get('zpks') or []
    for e in z:
        if any(p.get('screenResolution') == '480x480' for p in e.get('platforms', [])):
            return e
    return z[0] if z else None

def fix_device(raw):
    zin = zipfile.ZipFile(io.BytesIO(raw))
    d = json.loads(zin.read('app.json'))
    name = (d.get('app') or {}).get('appName') or d.get('appName')
    if not name:
        return raw, None
    if d.get('appName') == name:
        return raw, name
    d['appName'] = name
    if not d.get('i18n'):
        d['i18n'] = {}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zo:
        for n in zin.namelist():
            data = json.dumps(d, ensure_ascii=False, indent=2).encode() if n == 'app.json' else zin.read(n)
            zo.writestr(n, data)
    return buf.getvalue(), name

def process(zab):
    zin = zipfile.ZipFile(zab)
    m = json.loads(zin.read('manifest.json'))
    tgt = pick(m)
    if not tgt:
        return 'no zpk'
    out = io.BytesIO()
    changed = None
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as zo:
        for n in zin.namelist():
            data = zin.read(n)
            if n == tgt['name']:
                zpk = zipfile.ZipFile(io.BytesIO(data))
                nb = io.BytesIO()
                with zipfile.ZipFile(nb, 'w', zipfile.ZIP_DEFLATED) as zz:
                    for e in zpk.namelist():
                        if e == 'device.zip':
                            fixed, changed = fix_device(zpk.read(e))
                            zz.writestr(e, fixed)
                        else:
                            zz.writestr(e, zpk.read(e))
                data = nb.getvalue()
            zo.writestr(n, data)
    if changed:
        with open(zab, 'wb') as f:
            f.write(out.getvalue())
        return 'fixed ' + changed
    return 'already ok'

for p in sys.argv[1:]:
    print(os.path.basename(p), '->', process(p))
`;

const args = process.argv.slice(2);
const dist = path.join(root, 'dist');
const targets = args.length
  ? args
  : fs.existsSync(dist)
    ? fs.readdirSync(dist).filter((f) => f.endsWith('.zab')).map((f) => path.join(dist, f))
    : [];

if (!targets.length) {
  console.log('fix-appname: no .zab found (build first)');
  process.exit(0);
}
console.log(execFileSync('python3', ['-c', py, ...targets], { encoding: 'utf8' }).trim());
