"""Destinations and nonblocking discovery for Kitty Quick Open."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
import time

HOME = Path.home()
CACHE = HOME / '.cache/kitty-workspaces/quick-open'
RUNNER = '.config/kitty/ssh-workspace.py'
HOST = re.compile(r'[\w][\w.@-]*')
NAME = re.compile(r'[\w][\w-]*')
FILE = re.compile(r'[\w][\w.-]*')


def atomic_write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        scratch = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
            os.replace(scratch, path)
        finally:
            scratch.unlink(missing_ok=True)


def local_path(path):
    return path.startswith('/') and path.isprintable() and '$' not in path


@dataclass
class Tab:
    title: str
    session: str = ''
    host: str = ''
    name: str = ''
    attach: bool = True
    cwd: str = ''
    selected: bool = False
    pending: bool = False
    disabled: str = ''
    window: int = 0
    ssh_pid: int = 0
    plain: bool = False
    saved_only: bool = False

    @property
    def key(self):
        if self.cwd:
            return ('dir', self.cwd)
        if self.plain:
            return ('ssh', self.host)
        return ('tmux', self.host, self.name)

    def detail(self):
        if self.disabled:
            return self.disabled
        if self.cwd:
            return 'Local   ' + short_path(self.cwd)
        if self.plain:
            return 'SSH   ' + self.host
        mode = '' if self.attach else '   (attach or create)'
        return f'{self.host or "SSH"} / {self.name or "choose tmux or SSH"}{mode}'

    def command(self):
        if self.cwd:
            if not local_path(self.cwd):
                raise ValueError('Invalid directory')
            return []
        if not HOST.fullmatch(self.host):
            raise ValueError('Enter an SSH alias')
        cmd = ['/usr/bin/python3', RUNNER]
        if self.plain:
            return cmd + ['--ssh-only', self.host]
        if not NAME.fullmatch(self.name):
            raise ValueError('Enter a simple tmux name')
        return cmd + (['--attach-only'] if self.attach else []) + [self.host, self.name]

    def block(self):
        command = self.command()
        if self.cwd:
            return 'new_tab\nlaunch --cwd=' + shlex.quote(self.cwd)
        title = self.title if HOST.fullmatch(self.title) else self.name or self.host
        return 'new_tab ' + title + '\nlaunch --cwd=$HOME ' + ' '.join(command)


def short_path(path):
    return '~' + path[len(str(HOME)):] if path == str(HOME) or path.startswith(str(HOME)+'/') else path


def directory(path):
    return Tab(Path(path).name or '/', cwd=path)


def remote(host, name='', attach=True):
    return Tab(name or host, host=host, name=name, plain=not name, attach=attach)


def from_runner(args):
    if len(args) == 2 and args[0] == '--ssh-only' and HOST.fullmatch(args[1]):
        return remote(args[1])
    attach = args[:1] == ['--attach-only']
    if attach:
        args = args[1:]
    if len(args) == 2 and HOST.fullmatch(args[0]) and NAME.fullmatch(args[1]):
        return remote(*args, attach=attach)


def saved_tabs(lines):
    """Only read the simple launcher entries we emit. Never execute file contents."""
    title = ''
    for line in lines:
        if line.startswith('new_tab'):
            title = line[7:].strip()
        if not line.startswith('launch --cwd='):
            continue
        try:
            args = shlex.split(line)
        except ValueError:
            continue
        row = None
        if args[:4] == ['launch', '--cwd=$HOME', '/usr/bin/python3', RUNNER]:
            row = from_runner(args[4:])
        elif len(args) == 2 and local_path(args[1][6:]):
            row = directory(args[1][6:])
        if row:
            if title:
                row.title = title
            row.saved_only = row.selected = True
            yield row


def cached(key):
    try:
        data = json.loads((CACHE / key).read_text())
        if isinstance(data, list):
            return data
    except (ValueError, OSError):
        pass
    return []


def store(key, data):
    try:
        CACHE.mkdir(mode=0o700, parents=True, exist_ok=True)
        atomic_write(CACHE/key, json.dumps(data).encode())
    except OSError:
        pass


def recent():
    entries = {}
    for item in cached('recent.json'):
        if (isinstance(item, list) and len(item) in (2, 3)
                and all(isinstance(x, str) for x in item)):
            kind, value = item[:2]
            row = None
            if kind == 'dir' and local_path(value) and Path(value).is_dir():
                row = directory(value)
            elif HOST.fullmatch(value):
                if kind == 'ssh':
                    row = remote(value)
                elif kind == 'tmux' and len(item) == 3 and NAME.fullmatch(item[2]):
                    row = remote(value, item[2])
            if row:
                entries[row.key] = row
    return entries


def remember(rows):
    keys = dict.fromkeys([r.key for r in reversed(rows)] + list(recent()))
    store('recent.json', list(keys)[:40])


def aliases():
    try:
        for text in (HOME/'.ssh/config').read_text().splitlines():
            fields = text.partition('#')[0].split()
            if fields and fields[0].lower() == 'host':
                yield from (x for x in fields[1:] if HOST.fullmatch(x))
    except (OSError, UnicodeError):
        pass


def score(query, s):
    s = s.casefold()
    if query == s:
        return 0
    if s.startswith(query):
        return 1
    if query in s:
        return 2
    letters = iter(s)
    if all(c in letters for c in query):
        return 3
    return 9


class SessionList:
    """Fetch only this host's tmux names, with a cached first display."""
    def __init__(self, host):
        self.host = host
        self.dirs = []
        self.sessions = []
        self.jobs = {}
        self.fresh = False
        self.status = 'Use host + session, ssh host or a path'
        if self.host:
            self.refresh(self.host)

    def start(self, key, argv):
        # A temporary fd avoids blocking reads and pipes filling up during search.
        out = tempfile.TemporaryFile()
        try:
            child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=out,
                                     stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError:
            out.close()
            return False
        self.jobs[key] = child, out, time.monotonic()+6
        return True

    def stop(self, key):
        child, out, _ = self.jobs.pop(key)
        if child.poll() is None:
            child.kill()
        child.wait()
        out.close()

    def close(self):
        for key in list(self.jobs):
            self.stop(key)

    def refresh(self, host):
        if not HOST.fullmatch(host):
            raise ValueError('Invalid SSH alias')
        if 'tmux' in self.jobs:
            self.stop('tmux')
        self.host = host
        self.fresh = False
        self.sessions = [s for s in cached('tmux-'+host+'.json') if isinstance(s, str) and NAME.fullmatch(s)]
        self.status = 'Refreshing' + (' · cached' if self.sessions else '')
        if not self.start('tmux', ['/usr/bin/ssh', '-nT', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=4',
                                  '-o', 'StrictHostKeyChecking=yes', '-o', 'ForwardAgent=no',
                                  '-o', 'ClearAllForwardings=yes', '--', host,
                                  "tmux list-sessions -F '#{session_name}'"]):
            self.status = 'SSH unavailable'

    def poll(self):
        changed = False
        for key, (child, out, until) in list(self.jobs.items()):
            status = child.poll()
            if status is None and time.monotonic() < until:
                continue
            changed = True
            out.seek(0)
            data = out.read(262144).decode(errors='replace').splitlines() if status == 0 else []
            self.stop(key)
            if key == 'dirs':
                self.dirs = [directory(x) for x in data[:250] if local_path(x)]
            elif status == 0:
                self.fresh = True
                self.sessions = [s for s in data if NAME.fullmatch(s)]
                store('tmux-'+self.host+'.json', self.sessions)
                self.status = f'{len(self.sessions)} sessions'
            else:
                self.status = 'Offline · cached' if self.sessions else 'Discovery unavailable'
        return changed

    def matches(self, query):
        # The empty string is a real, selectable SSH-only destination.
        names = sorted(set(self.sessions), key=lambda n: (n.casefold(), n))
        if not query:
            return [''] + names
        ranked = sorted((score(query.casefold(), name), name) for name in names)
        result = [name for rank, name in ranked if rank < 9]
        if not self.fresh and not self.jobs and NAME.fullmatch(query) and query not in result:
            # Retain manual entry if discovery is unavailable. Never create a session.
            result.append(query)
        return result


class Catalog(SessionList):
    def __init__(self, rows, index, target, others=()):
        self.live = {}
        for t in [rows[index], *rows, *others]:
            if t.window and not t.disabled and (t.name or t.plain or t.cwd):
                self.live.setdefault(t.key, t)
        hosts = {t.host for t in rows if t.host and (not target or t.session == target)}
        self.host = rows[index].host or (next(iter(hosts)) if len(hosts) == 1 else '')
        self.history = recent()
        self.hosts = sorted(set(aliases()) | {t.host for t in [*rows,*others,*self.history.values()] if t.host})
        super().__init__(self.host)
        exe = shutil.which('zoxide') or '/opt/homebrew/bin/zoxide'
        if os.path.isfile(exe):
            self.start('dirs', [exe, 'query', '-l'])

    def search(self, text):
        raw = text.strip()
        words = raw.split()
        # Recognize only complete, familiar commands. Everything else stays
        # search text unless the user explicitly chooses a one-shot command.
        match = re.fullmatch(r'(?:ssh\s+(?:-tt?\s+)?([\w][\w.@-]*)\s+)?tmux\s+(?:a|attach|attach-session)\s+-t\s+=?([\w][\w-]*)', raw)
        if match:
            host = match[1] or self.host
            return [remote(host, match[2])] if host else []
        if raw == 'local':
            return [directory(str(HOME))]
        if raw.startswith(('/', '~/', './', '../')) or raw in ('~', '.'):
            path = os.path.abspath(os.path.expanduser(raw))
            if local_path(path) and os.path.isdir(path):
                return [directory(path)]
            return [t for t in self.dirs if t.cwd.startswith(path)]
        if words[:1] == ['ssh']:
            if len(words) == 1:
                return [remote(h) for h in self.hosts]
            return [remote(words[1])] if len(words)==2 and HOST.fullmatch(words[1]) else []
        if words[:1] == ['new']:
            if len(words)==3 and HOST.fullmatch(words[1]) and NAME.fullmatch(words[2]):
                return [remote(words[1], words[2], attach=False)]
            return []
        host = self.host
        if len(words) > 1:
            if len(words)!=2 or not HOST.fullmatch(words[0]) or not NAME.fullmatch(words[1]):
                return []
            host, raw = words
            if host != self.host:
                # Don't silently interpret e.g. "git status" as a new SSH host.
                return [remote(host, raw)] if host in self.hosts or '@' in host or '.' in host else []
        q = raw.casefold()
        pool = {}
        def add(row):
            pool.setdefault(row.key, row)
        for row in self.history.values():
            if row.name and (row.host != host or (self.fresh and row.name not in self.sessions)):
                continue
            if not row.name and len(words)>1:
                continue
            add(row)
        if host:
            for s in self.sessions:
                add(remote(host, s))
        for row in self.live.values():
            if row.name and (not host or row.host == host):
                add(row)
        if len(words)<2:
            for h in self.hosts:
                add(remote(h))
            for t in self.dirs:
                add(t)
            add(directory(str(HOME)))
        ranked = []
        for row in pool.values():
            label = row.name or row.host or row.title
            rank = score(q, label)
            if row.cwd and q and '/' in q:
                # Avoid fuzzy hits spread across unrelated ancestor directories.
                rank = min(rank, score(q, short_path(row.cwd))+1)
            if rank < 9:
                ranked.append(((rank, 0 if row.name else 1 if row.plain else 2), row))
        result = [r for _,r in sorted(ranked, key=lambda pair: pair[0])]
        if len(words)==2 and not result:
            result.insert(0, remote(host, raw))
        if not result and host and not self.fresh and 'tmux' not in self.jobs and NAME.fullmatch(raw):
            result = [remote(host, raw)]
        return result


if __name__ == '__main__':
    # A command launched by Quick Open can be consumed once, by this tab only.
    import socket
    import sys
    with socket.socket(socket.AF_UNIX) as client:
        try:
            client.settimeout(5)
            client.connect(sys.argv[1])
            command = client.makefile('rb').read(4096).decode()
        except OSError:
            raise SystemExit('One-time command expired.')
    if command:
        os.execv('/bin/zsh', ['zsh', '-lic', command])
