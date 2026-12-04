#!/usr/bin/env python3
"""Fail if any dist/*.zab lacks a top-level appName in device.zip/app.json.

Regression check for the Zepp store NULL-name bug: the watch reads
i18n.<lang>.appName (fine), the phone app list reads the root field.
Run after `zeus build && node scripts/fix-appname.mjs`.

Usage: python3 scripts/check-appname.py [dist_dir]
"""
import glob
import io
import json
import os
import sys
import zipfile

dist = sys.argv[1] if len(sys.argv) > 1 else 'dist'
zabs = sorted(glob.glob(os.path.join(dist, '*.zab')))
if not zabs:
    print(f'no .zab in {dist}/ — build first')
    sys.exit(1)


def pick(manifest):
    zpks = manifest.get('zpks') or []
    for e in zpks:
        if any(p.get('screenResolution') == '480x480' for p in e.get('platforms', [])):
            return e
    return zpks[0] if zpks else None


bad = []
for zab in zabs:
    with zipfile.ZipFile(zab) as z:
        manifest = json.loads(z.read('manifest.json'))
        tgt = pick(manifest)
        if not tgt:
            bad.append((zab, 'no zpk'))
            continue
        with zipfile.ZipFile(io.BytesIO(z.read(tgt['name']))) as zpk:
            with zipfile.ZipFile(io.BytesIO(zpk.read('device.zip'))) as dev:
                d = json.loads(dev.read('app.json'))
    name = d.get('appName')
    i18n = d.get('i18n') or {}
    fallback = (d.get('app') or {}).get('appName')
    status = 'OK' if isinstance(name, str) and name.strip() else 'MISSING'
    print(f'{status} {os.path.basename(zab)} -> appName={name!r} '
          f'(app.appName={fallback!r}, i18n langs={list(i18n)})')
    if status != 'OK':
        bad.append((zab, 'appName is null/empty'))

if bad:
    print('\nFAIL — run: node scripts/fix-appname.mjs', file=sys.stderr)
    sys.exit(1)
print('\nAll packages have a top-level appName.')
