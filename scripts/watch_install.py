#!/usr/bin/env python3
"""Install the current build to the watch via `zeus bridge`, without expect.

expect isn't installed on this box; pty + select gets us the same thing.
Follows scripts/watch-install.sh's protocol and exit codes:
  0 ok, 3 no bridge, 4 timeout, 5 bridge dropped, 6 build/install failed

Usage: watch_install.py [target]
"""
import os
import pty
import re
import select
import subprocess
import sys
import time

TARGET = sys.argv[1] if len(sys.argv) > 1 else 'Amazfit Balance 2'
PROMPT = re.compile(r'bridge\$\s')
ANSI = re.compile(r'\x1b\[[0-9;]*[A-Za-z]')


def strip_ansi(s):
    return ANSI.sub('', s)

def main():
    env = dict(os.environ)
    env['PATH'] = os.path.expanduser('~/.npm-global/bin') + ':' + env.get('PATH', '')

    pid, fd = pty.fork()
    if pid == 0:  # child
        os.execvpe('zeus', ['zeus', 'bridge'], env)

    buf = ''
    last_match = ''

    def read_until(pattern, timeout, label):
        """Return True on match, False on timeout, None if the pty closed."""
        nonlocal buf, last_match
        end = time.time() + timeout
        while time.time() < end:
            r, _, _ = select.select([fd], [], [], 0.5)
            if fd not in r:
                continue
            try:
                chunk = os.read(fd, 4096).decode('utf-8', 'replace')
            except OSError:
                chunk = ''
            if not chunk:
                return None
            buf += chunk
            sys.stdout.write(chunk)
            sys.stdout.flush()
            # Match against the ANSI-stripped tail: vorpal redraws the prompt
            # with cursor-move codes between every keystroke.
            clean = strip_ansi(buf)[-600:]
            if pattern.search(clean):
                last_match = clean
                buf = ''
                return True
        print(f'\n[{label} timeout]', file=sys.stderr)
        return False

    if read_until(PROMPT, 60, 'prompt') is not True:
        return 4

    time.sleep(1.5)
    buf = ''
    os.write(fd, b'connect\r')

    r = read_until(
        re.compile(r'No connectable online App or Simulator|successfully connected|Which online target'),
        60,
        'connect',
    )
    if r is None:
        print('\nBRIDGE_EOF', file=sys.stderr)
        return 5
    if r is False:
        print('\nTIMEOUT_CONNECT', file=sys.stderr)
        return 4
    # ANSI cursor-rewrite codes are interleaved with the text; match on the
    # cleaned tail rather than the raw capture.
    clean = last_match
    if 'No connectable' in clean:
        os.write(fd, b'exit\r')
        print('\nNO_BRIDGE: 手機 Zepp app 的開發者模式 Bridge 沒開')
        return 3
    if 'Which online target' in clean:
        os.write(fd, b'\r')
        r2 = read_until(re.compile(r'successfully connected|No connectable'), 45, 'pick')
        if not r2 or r2 is False:
            print('\nTARGET_PICK_FAIL', file=sys.stderr)
            return 4

    os.write(fd, f'install --target "{TARGET}"\r'.encode())
    r = read_until(re.compile(r'Install .*result: success|Install .*result: fail|getting package failed'), 120, 'install')
    if r is None:
        print('\nINSTALL_EOF', file=sys.stderr)
        return 5
    if r is False:
        print('\nTIMEOUT_INSTALL', file=sys.stderr)
        return 4
    text = last_match
    if 'success' in text:
        os.write(fd, b'exit\r')
        time.sleep(0.5)
        print(f'\nPUSHED: {TARGET}')
        return 0
    os.write(fd, b'exit\r')
    print(f'\nINSTALL_FAIL: {text}')
    return 6

if __name__ == '__main__':
    sys.exit(main())
