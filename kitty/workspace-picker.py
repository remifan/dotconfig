"""Kitty overlay for assembling SSH/tmux workspaces from this macOS window."""
import curses
import json
import os
from pathlib import Path
import re
import shlex
import socket
import stat
import subprocess
import sys
import tempfile
import time

from quick_open import (Catalog, SessionList, Tab, FILE, HOST, NAME, HOME, atomic_write, from_runner,
                        remember, saved_tabs, short_path)

HERE = Path(__file__).resolve().parent
SESSIONS = HERE / 'sessions'
KITTEN = '/Applications/kitty.app/Contents/MacOS/kitten'


def rc(*args):
    p = subprocess.run([KITTEN, '@', *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       text=True, timeout=8)
    if p.returncode:
        raise ValueError(p.stderr.strip() or 'Kitty did not respond')
    return p.stdout


def describe(t):
    windows = [w for w in t['windows'] if not w['is_self'] and
               not any(str(arg).endswith('/workspace-picker.py') for arg in (w.get('cmdline') or [])[:2])]
    row = Tab(t['title'])
    if len(windows) != 1:
        row.disabled = 'Multiple panes  ·  use Cmd+D then Shift+P'
        return row
    w, = windows
    row.window = w['id']
    row.session = w.get('session_name', '')
    argv = w.get('cmdline') or []
    if len(argv) >= 3 and Path(argv[1]).name == 'ssh-workspace.py':
        managed = from_runner(argv[2:])
        if managed:
            managed.window, managed.session = row.window, row.session
            if t.get('title_overridden'):
                managed.title = row.title
            return managed
    # SSH hides commands entered on the remote shell. Never replay arbitrary
    # foreground commands or infer a command from terminal text or titles.
    for proc in w.get('foreground_processes', []) + [w]:
        args = proc.get('cmdline') or []
        if not args or Path(args[0]).name != 'ssh':
            continue
        row.ssh_pid = proc['pid']
        args = args[1:]
        while args and args[0] in ('-t', '-tt', '-A', '--'):
            args = args[1:]
        if args and HOST.fullmatch(args[0]):
            row.host = args[0]
            m = re.fullmatch(r'tmux (?:a|attach|attach-session) -t =?([\w-]+)', ' '.join(args[1:]))
            if m:
                row.name = m[1]
        # Remember a manually supplied target only for this live SSH client.
        hint = w.get('user_vars', {}).get('saved_tmux', '').split()
        if (len(hint) == 4 and hint[0] == str(row.ssh_pid) and FILE.fullmatch(hint[1])
                and HOST.fullmatch(hint[2]) and (NAME.fullmatch(hint[3]) or hint[3]=='-')):
            row.session, row.host, row.name = hint[1:]
            if row.name == '-':
                row.name, row.plain, row.title = '', True, row.host
        if row.name:
            row.title = row.name
        return row
    if argv and Path(argv[0]).name.lstrip('-') in ('zsh', 'bash', 'sh', 'fish'):
        cwd = w.get('cwd') or str(HOME)
        if cwd.isprintable() and '$' not in cwd and cwd.startswith('/'):
            row.cwd = cwd
            return row
    row.disabled = 'Custom command  ·  use Cmd+D then Shift+P'
    return row


def snapshot():
    tree = json.loads(rc('ls'))
    for osw in tree:
        tabs = osw['tabs']
        for i, tab in enumerate(tabs):
            if any(w['is_self'] for w in tab['windows']):
                rows = [describe(t) for t in tabs]
                sessions = {r.session for r in rows if r.session}
                same_host = {r.session for r in rows if r.session and r.host and r.host == rows[i].host}
                if len(same_host) == 1:
                    sessions = same_host
                target = rows[i].session or (next(iter(sessions)) if len(sessions) == 1 else '')
                if not FILE.fullmatch(target):
                    target = ''
                path = SESSIONS / (target + '.kitty-session')
                saved = path.read_text().splitlines() if target and path.is_file() else []
                closed = {r.key:r for r in saved_tabs(saved)}
                for j, row in enumerate(rows):
                    if row.disabled:
                        continue
                    belongs = row.session == target if target else j == i
                    row.selected = belongs and (not closed or row.key in closed or j==i)
                    if j == i and target and not row.session and not row.cwd:
                        row.selected = True
                for r in rows:
                    if r.selected:
                        closed.pop(r.key, None)
                # Keep saved destinations even if one of their tabs is currently closed.
                rows.extend(closed.values())
                others = [describe(t) for other in tree if other is not osw for t in other['tabs']]
                return rows, i, target, others
    raise ValueError('Run the picker as a Kitty overlay')


def save(path, before, rows):
    text = '\n\n'.join(r.block() for r in rows)
    if not text:
        raise ValueError('Select at least one tab')
    data = (text + '\n\nfocus_tab 0\n').encode()
    SESSIONS.mkdir(mode=0o700, exist_ok=True)
    if path.is_symlink() or (path.read_bytes() if path.exists() else None) != before:
        raise ValueError('File changed or is a symlink. Reopen the picker.')
    if before is not None and before != data:
        atomic_write(path.with_suffix('.kitty-session.bak'), before)
    if before != data:
        atomic_write(path, data)


def line(y, text, style=0):
    h, w = screen.getmaxyx()
    if 0 <= y < h and w > 4:
        text = ''.join(c if c.isprintable() else ' ' for c in text)
        try:
            screen.addnstr(y, 2, text, w-4, style)
        except curses.error:
            pass


def hints(status, items, rows=3):
    """Wrap complete key/label pairs, in priority order, without splitting a key."""
    h, w = screen.getmaxyx()
    y = max(0, h-rows)
    if status:
        line(y-1, status, dim)
    x = 2
    for key, label in items:
        size = len(key) + 1 + len(label)
        if x+size > w-2:
            x, y = 2, y+1
        if y >= h:
            break
        if size <= w-4:
            screen.addstr(y, x, key, accent)
            screen.addstr(y, x+len(key)+1, label)
            x += size + 3


def action_for(t, catalog):
    if t.key in catalog.live:
        return 'Focus'
    if t.cwd:
        return 'Open'
    if t.plain:
        return 'SSH'
    return 'Attach' if t.attach else 'Create'


def quick_hints(query, catalog, results, pos, marks, reviewing, message, waiting):
    current = results[pos] if results else None
    back = ('Esc', 'back' if reviewing else 'cancel')
    if waiting:
        hints('Waiting for the session list…', [back, ('Ctrl+U', 'clear')])
        return
    if query.startswith('!'):
        if reviewing:
            status = 'One-time commands are only available from Cmd+D then N.'
        elif marks:
            status = 'Clear marks to run a local command.'
        else:
            status = 'Local zsh only · never saved'
        items = [] if reviewing or marks or not query[1:].strip() else [('Enter', 'run locally')]
        if marks:
            items.append(('Ctrl+G', 'clear marks'))
        hints(message or status, items + [('Ctrl+U', 'clear'), back])
        return

    if marks:
        status = f'{len(marks)} marked · ' + ', '.join(r.title for r in marks.values())
        verb = 'add marked' if reviewing else 'open marked'
    elif current:
        status = f'{pos+1}/{len(results)}  ·  {current.detail()}'
        verb = 'add to review' if reviewing else {
            'Focus':'focus tab', 'Open':'open folder', 'Attach':'attach', 'SSH':'connect',
            'Create':'create or attach'}[action_for(current, catalog)]
    else:
        status = 'No match · try host session or ssh host'
    if not query and not marks:
        status = 'Session, ssh host, ~/path' + ('' if reviewing else ', !command')
    elif query.strip().split()[:1] == ['new'] and not current and not marks:
        status = 'new HOST SESSION · create or attach'
    elif not current and not marks and query.startswith(('/', '~')):
        status = 'Enter an existing local directory'
    items = []
    if marks or current:
        items.append(('Enter', verb))
        if not reviewing:
            items.append(('Ctrl+S', 'review save'))
    items.append(back)
    if current:
        if len(results)>1:
            items.append(('↑↓', 'move'))
        items.append(('Tab', 'unmark' if current.key in marks else 'mark'))
    if marks:
        items.append(('Ctrl+G', 'clear marks'))
    if query:
        items.append(('Ctrl+U', 'clear'))
    if not query and catalog.host:
        items.append(('Ctrl+R', 'refresh'))
    elif HOST.fullmatch(query.strip()) and (query.strip() in catalog.hosts or not current):
        items.append(('Ctrl+R', 'browse host'))
    hints(message or status, items)


def save_hints(row, chosen, target, message):
    if row.disabled:
        status = row.disabled
    elif row.saved_only:
        status = 'Saved tab · keep checked to reopen next time'
    elif row.pending and not row.window:
        status = 'New tab · opens after saving'
    elif row.host and not row.name and not row.plain:
        status = 'Choose a tmux session or plain SSH during review'
    else:
        status = 'Unchecked tabs stay open'
    items = []
    if not row.disabled:
        items.append(('Space', 'exclude' if row.selected else 'include'))
    if chosen:
        items.append(('Enter', 'review' if target else 'name workspace'))
    items += [('Esc', 'cancel'), ('↑↓', 'move'), ('A', 'all/none'), ('N', 'Quick Open')]
    if not row.disabled:
        items.append(('E', 'edit SSH'))
    items.append(('W', 'save as'))
    hints(message or status, items)


def ask(label, default='', valid=NAME, accept='accept'):
    value = default
    error = ''
    while True:
        h, w = screen.getmaxyx()
        if h < 6 or w < 32:
            screen.erase()
            line(0, 'Enlarge window or Esc')
            if screen.get_wch() in ('\x1b', '\x03'):
                return None
            continue
        screen.move(h-4, 0)
        screen.clrtobot()
        line(h-4, error or label, accent)
        line(h-3, '> ' + value[-max(1,w-9):] + '▏', curses.A_BOLD)
        items = [('Esc','back')]
        if valid.fullmatch(value):
            items.insert(0, ('Enter', accept if value else 'plain SSH'))
        if value:
            items.append(('Ctrl+U','clear'))
        hints('', items, rows=2)
        key = screen.get_wch()
        error = ''
        if key in ('\x1b', '\x03'):
            return None
        if key in ('\r','\n',curses.KEY_ENTER):
            if valid.fullmatch(value):
                return value
            error = 'Use a simple name with no spaces'
        elif key in ('\x7f','\b',curses.KEY_BACKSPACE):
            value = value[:-1]
        elif key == '\x15':
            value = ''
        elif isinstance(key, str) and key.isprintable() and len(value) < 100:
            value += key


def choose_session(host, title, initial=''):
    """Choose how to reopen an SSH tab. None cancels, an empty string means SSH."""
    listing = SessionList(host)
    query, selected, message = '', initial or None, ''
    waiting = None
    sys.stdout.write('\x1b[?2004h')
    sys.stdout.flush()
    try:
        while True:
            listing.poll()
            choices = listing.matches(query)
            loading = 'tmux' in listing.jobs
            if initial and not query and initial not in choices:
                choices.append(initial)
            pos = choices.index(selected) if selected in choices else 0
            current = choices[pos] if choices else None
            h, w = screen.getmaxyx()
            small = h < 10 or w < 40
            screen.erase()
            if small:
                line(0, 'Enlarge window or press Esc')
            else:
                line(0, f'Save SSH tab   /   {host}', accent)
                line(1, f'{listing.status}   ·   {title}', dim)
                line(3, '› ' + (query[-(w-8):]+'▏' if query else 'Type a tmux name…'), curses.A_BOLD)
                count = max(1, h-8)
                start = max(0, min(pos-count//2, len(choices)-count))
                for j in range(start, min(len(choices), start+count)):
                    name = choices[j]
                    label = 'tmux   ' + name if name else 'Plain SSH  ·  no tmux'
                    if name and name not in listing.sessions:
                        label += '  ·  unverified'
                    line(4+j-start, (' › ' if j == pos else '   ') + label + '  ',
                         curses.A_REVERSE if j == pos else 0)
                if current is None:
                    status = 'Looking up sessions…' if loading else 'No match · Ctrl+U shows all choices'
                elif not current:
                    status = f'Reopen with ssh {host}'
                else:
                    status = f'Reopen {host} / {current}'
                items = [('Esc', 'back')]
                if current is not None:
                    items.insert(0, ('Enter', 'choose' if current else 'plain SSH'))
                if len(choices) > 1:
                    items.append(('↑↓', 'move'))
                if current and current != query:
                    items.append(('Tab', 'complete'))
                if query:
                    items.append(('Ctrl+U', 'clear'))
                items.append(('Ctrl+R', 'refresh'))
                hints(message or status, items)
            screen.refresh()
            if waiting and not loading and not small:
                key, waiting = waiting, None
            else:
                screen.timeout(100 if loading else -1)
                try:
                    key = screen.get_wch()
                except curses.error:
                    continue
                finally:
                    screen.timeout(-1)
            message, waiting = '', None
            if key == '\x1b':
                paste = read_paste()
                if paste is None:
                    return None
                if NAME.fullmatch(query + paste) and len(query + paste) <= 100:
                    query, selected = query + paste, None
                else:
                    message = 'Paste only the tmux session name'
                continue
            if key == '\x03':
                return None
            if small:
                continue
            if key in (curses.KEY_UP, curses.KEY_DOWN, '\x10', '\x0e'):
                if choices:
                    step = -1 if key in (curses.KEY_UP, '\x10') else 1
                    selected = choices[(pos+step) % len(choices)]
            elif key in ('\r', '\n', curses.KEY_ENTER, '\t'):
                if loading and current is None:
                    waiting = key
                elif current is None:
                    message = 'No match · Ctrl+U shows all choices'
                elif key != '\t':
                    return current
                elif current:
                    query, selected = current, None
            elif key == '\x12':
                selected = current
                listing.refresh(host)
            elif key == '\x15':
                query, selected = '', None
            elif key in ('\x7f', '\b', curses.KEY_BACKSPACE):
                query, selected = query[:-1], None
            elif isinstance(key, str) and key.isprintable():
                if len(query) < 100:
                    query, selected = query+key, None
    finally:
        sys.stdout.write('\x1b[?2004l')
        sys.stdout.flush()
        listing.close()


def edit(row, default_host, *, detected=False):
    host = row.host if detected else ask('SSH host', row.host or default_host, HOST, 'next')
    if not host:
        return False
    name = choose_session(host, row.title, row.name if host == row.host else '')
    if name is None:
        return False
    if (host, name) != (row.host, row.name):
        row.attach = True
    row.host, row.name, row.title, row.cwd = host, name, name or host, ''
    row.selected = True
    row.plain = not name
    row.saved_only = False
    row.disabled = ''
    return True


def launch_or_focus(rows, target):
    for row in rows:
        if row.window:
            rc('focus-window', '--match=id:'+str(row.window))
            continue
        args = ['launch', '--type=tab', '--cwd='+(row.cwd or str(HOME)),
                '--add-to-session='+(target or '!'),
                '--match=window_id:'+os.environ['KITTY_WINDOW_ID']]
        if not row.cwd:
            args.append('--tab-title='+row.title)
        rc(*args, *row.command())
    remember(rows)


def run_once(command, source):
    # Even a native full-window save can only record the expired socket path.
    cwd = source.cwd or str(HOME)
    with tempfile.TemporaryDirectory(prefix='kitty-once-',dir='/private/tmp') as d:
        with socket.socket(socket.AF_UNIX) as server:
            address = d + '/cmd'
            server.bind(address)
            server.listen(1)
            server.settimeout(5)
            rc('launch', '--type=tab', '--hold', '--cwd='+cwd, '--add-to-session=!',
               '--match=window_id:'+os.environ['KITTY_WINDOW_ID'],
               '/usr/bin/python3', str(HERE/'quick_open.py'), address)
            with server.accept()[0] as client:
                client.sendall(command.encode())


def read_paste():
    # A bracketed paste must never press Enter or invoke a keyboard shortcut.
    screen.timeout(100)
    try:
        if ''.join(screen.get_wch() for _ in range(5)) != '[200~':
            return None
        text = ''
        while not text.endswith('\x1b[201~'):
            ch = screen.get_wch()
            if not isinstance(ch, str) or len(text) > 8192:
                return None
            text += ch
        return text[:-6].rstrip('\r\n')
    except (curses.error, TypeError):
        return None
    finally:
        screen.timeout(-1)


def quick(rows, index, target, others, reviewing=False):
    catalog = Catalog(rows, index, target, others)
    query = ''
    pos = 0
    marks = {}
    waiting = None
    message = ''
    moved = None
    sys.stdout.write('\x1b[?2004h')
    sys.stdout.flush()
    try:
        while True:
            catalog.poll()
            shell = query.startswith('!')
            results = [] if shell else catalog.search(query)
            if moved is not None:
                pos = next((j for j,t in enumerate(results) if t.key == moved), pos)
            pos = min(pos, max(0,len(results)-1))
            h, w = screen.getmaxyx()
            small = h < 10 or w < 40
            screen.erase()
            if small:
                line(0, 'Enlarge window or press Esc')
            else:
                line(0, 'Quick Open   /   ' + (target or 'Kitty'), accent)
                if shell:
                    line(1, 'Local zsh   ·   ' + short_path(rows[index].cwd or str(HOME)), accent)
                else:
                    line(1, ('Host  ' + catalog.host + '   ·   ' if catalog.host else '') + catalog.status, dim)
                line(3, '› ' + query[-(w-8):] + '▏', curses.A_BOLD)
                count = max(1, h-9)
                start = max(0, min(pos-count//2,len(results)-count))
                for j in range(start, min(len(results), start+count)):
                    t = results[j]
                    verb = action_for(t, catalog)
                    label = short_path(t.cwd) if t.cwd else t.host if t.plain else t.name+'  ·  '+t.host
                    mark = '[x]' if t.key in marks else '[ ]'
                    line(4+j-start, f' {mark}  {verb:7} {label}  ', curses.A_REVERSE if j==pos else 0)
                if shell:
                    line(4, 'Example  !git status' if not reviewing else 'Commands cannot be saved')
                elif not results:
                    line(4, 'Looking up sessions…' if 'tmux' in catalog.jobs else 'No results')
                quick_hints(query, catalog, results, pos, marks, reviewing, message, waiting)
            screen.refresh()
            if waiting and 'tmux' not in catalog.jobs:
                key, waiting = waiting, None
            else:
                screen.timeout(100 if catalog.jobs else -1)
                try:
                    key = screen.get_wch()
                except curses.error:
                    continue
                finally:
                    screen.timeout(-1)
            if key == '\x1b':
                paste = read_paste()
                if paste is None:
                    return
                waiting = moved = None
                pos = 0
                if not paste.isprintable() or len(query + paste)>512:
                    message = 'Paste one line, up to 512 characters'
                else:
                    message = ''
                    query += paste
                continue
            if key == '\x03':
                return
            if small:
                continue
            message, waiting = '', None
            if key == '\x07' and marks:
                marks.clear()
                continue
            if shell and key in ('\r', '\n', curses.KEY_ENTER, '\x13', '\t', '\x12'):
                if reviewing or key in ('\x13', '\t', '\x12'):
                    message = 'Use Enter in Quick Open for one-time commands'
                elif marks:
                    message = 'Clear marked tabs before running a command'
                elif query[1:].strip():
                    run_once(query[1:].strip(), rows[index])
                    return
                continue
            if key in (curses.KEY_UP, curses.KEY_DOWN, '\x0e', '\x10', '\t', curses.KEY_BTAB):
                if results:
                    t = results[pos]
                    if key in ('\t',curses.KEY_BTAB):
                        if t.key in marks:
                            del marks[t.key]
                        else:
                            marks[t.key] = t
                    pos = (pos + (-1 if key in (curses.KEY_UP,'\x10',curses.KEY_BTAB) else 1)) % len(results)
                    moved = results[pos].key
            elif key in ('\r','\n',curses.KEY_ENTER,'\x13'):
                if (not marks and moved is None and 'tmux' in catalog.jobs and NAME.fullmatch(query)
                        and query not in ('local','ssh','new') and (not results or results[pos].name!=query)):
                    message = 'Waiting for session list…   Esc cancel'
                    waiting = key
                    continue
                if marks:
                    selected = list(marks.values())
                elif results:
                    selected = [results[pos]]
                else:
                    message = 'No match. Use host session or new host session.'
                    continue
                selected = [catalog.live.get(t.key, t) for t in selected]
                if reviewing or key == '\x13':
                    return selected
                launch_or_focus(selected, target)
                return
            elif key == '\x12':
                host = query.strip() or catalog.host
                if HOST.fullmatch(host):
                    catalog.refresh(host)
                    query, pos, moved = '', 0, None
                else:
                    message = 'Type an SSH alias then Ctrl+R'
            else:
                if key in ('\x7f', '\b', curses.KEY_BACKSPACE):
                    query = query[:-1]
                elif key == '\x15':
                    query = ''
                elif isinstance(key, str) and key.isprintable() and len(query)<512:
                    query += key
                else:
                    continue
                pos, moved = 0, None
    finally:
        sys.stdout.write('\x1b[?2004l')
        sys.stdout.flush()
        catalog.close()


def include(rows, selected):
    for item in selected:
        row = next((t for t in rows if not t.disabled and t.key==item.key), None)
        if row is None:
            row = item
            rows.append(row)
        if row.saved_only:
            row.window = item.window
            row.saved_only = False
        row.selected = row.pending = True
    return rows.index(row)


SESSION_SUFFIX = '.kitty-session'


def workspace_files():
    if not SESSIONS.is_dir():
        return []
    return sorted((p for p in SESSIONS.glob('*'+SESSION_SUFFIX)
                   if p.stem and not p.name.startswith('.') and p.name.isprintable()
                   and not p.is_symlink() and p.is_file()),
                  key=lambda p: p.name.casefold())


def workspace_info(path):
    """Read labels only. Kitty interprets session files only when opened."""
    tabs = 0
    names = []
    hosts = {}
    have_tab = False
    for line_text in path.read_text(errors='replace').splitlines():
        fields = line_text.split(None, 1)
        if not fields:
            continue
        if fields[0] == 'new_os_window':
            have_tab = False
        elif fields[0] == 'new_tab':
            if len(fields) > 1:
                names.append(fields[1].strip())
            tabs += 1
            have_tab = True
        elif fields[0] == 'launch':
            if not have_tab:
                tabs += 1
                have_tab = True
            try:
                args = shlex.split(line_text)
            except ValueError:
                continue
            for i, arg in enumerate(args[1:], 1):
                if Path(arg).name == 'ssh-workspace.py':
                    t = from_runner(args[i+1:])
                    if t:
                        hosts[t.host] = None
                    break
                if Path(arg).name == 'ssh' and i+1 < len(args) and HOST.fullmatch(args[i+1]):
                    hosts[args[i+1]] = None
                    break
    count = f'{tabs} tab' + ('' if tabs == 1 else 's') if tabs else '—'
    return count, ', '.join(hosts), names


def check_workspace(path, previous):
    now = path.lstat()
    if (path.parent != SESSIONS or path.suffix != SESSION_SUFFIX or not stat.S_ISREG(now.st_mode)
            or not os.path.samestat(previous, now) or previous.st_mtime_ns != now.st_mtime_ns):
        raise ValueError('File changed. Select it again.')


def change_file(*args):
    proc = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode:
        raise ValueError(proc.stderr.strip() or 'File operation failed')


def rename_workspace(path, previous, name):
    if not FILE.fullmatch(name) or name.endswith(SESSION_SUFFIX):
        raise ValueError('Enter just the workspace name')
    destination = path.with_name(name + SESSION_SUFFIX)
    check_workspace(path, previous)
    if os.path.lexists(destination):
        raise ValueError('Name already in use. Choose another.')
    change_file('/bin/mv', '-n', str(path), str(destination))
    if path.exists() or not destination.is_file():
        raise ValueError('Could not rename. Check the name.')
    return destination


def trash_workspace(path, previous):
    check_workspace(path, previous)
    # Never fall back to permanent deletion if macOS cannot move the file.
    change_file('/usr/bin/trash', '-s', str(path))
    if path.exists():
        raise ValueError('Could not move the file to Trash')


def manage():
    from workspace_menu import Menu
    menu = Menu(screen)
    live = {w.get('session_name') for osw in json.loads(rc('ls'))
            for t in osw['tabs'] for w in t['windows']}
    pos, message = 0, ''
    while True:
        paths = workspace_files()
        pos = min(pos, max(0, len(paths)-1))
        if menu.too_small():
            if screen.get_wch() in ('\x1b','q','\x03'):
                return
            continue
        menu.draw(paths, pos, live, workspace_info, message)
        if not paths:
            screen.get_wch()
            return
        path = paths[pos]
        active = path.stem in live
        try:
            previous = path.lstat()
            key = screen.get_wch()
            message = ''
            if key in ('\x1b','q','\x03'):
                return
            if key in ('j','k',curses.KEY_UP,curses.KEY_DOWN):
                pos = (pos + (1 if key in ('j', curses.KEY_DOWN) else -1)) % len(paths)
            elif key in ('\n','\r',curses.KEY_ENTER):
                check_workspace(path, previous)
                rc('action', '--self', 'goto_session', shlex.quote(str(path)))
                return
            elif key in ('r','R'):
                name = menu.rename(path, FILE)
                if name and name != path.stem:
                    if name in live:
                        raise ValueError('Name already active in Kitty')
                    dest = rename_workspace(path, previous, name)
                    pos = workspace_files().index(dest)
                    message = f'Renamed to {name}'
                    if active:
                        message += ' · open tabs keep the old name'
            elif key in ('d','D') and menu.confirm_trash(path):
                trash_workspace(path, previous)
                message = f'Moved {path.stem} to Trash'
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            message = str(exc)


def picker():
    if sys.argv[1:2] == ['manage']:
        return manage()
    rows, i, target, others = snapshot()
    if sys.argv[1:2] == ['new']:
        selected = quick(rows, i, target, others)
        if not selected:
            return
        i = include(rows, selected)
    message = ''
    while True:
        screen.erase()
        h, w = screen.getmaxyx()
        if h < 10 or w < 42:
            line(0, 'Enlarge window or press Esc')
            if screen.get_wch() in ('\x1b', 'q', '\x03'):
                return
            continue
        chosen = [r for r in rows if r.selected]
        hosts = {r.host for r in chosen if r.host}
        default_host = rows[i].host or (next(iter(hosts)) if len(hosts) == 1 else '')
        line(1, 'Save tabs   /   ' + (target or 'New workspace'), accent)
        line(2, f'{len(chosen)} of {len(rows)} selected     Only checked tabs will be saved.', dim)
        count = max(1, h-9)
        start = max(0, min(i-count//2, len(rows)-count))
        for j in range(start, min(len(rows), start+count)):
            row = rows[j]
            mark = '–' if row.disabled else 'x' if row.selected else ' '
            prefix = 'Saved · ' if row.saved_only else '+ ' if row.pending and not row.window else ''
            title = prefix + row.title
            style = curses.A_REVERSE | curses.A_BOLD if j == i else dim if row.disabled else 0
            line(4+j-start, f' [{mark}]  {title[:18]:18}  {row.detail()}  ', style)
        save_hints(rows[i], chosen, target, message)
        screen.refresh()
        key = screen.get_wch()
        message = ''
        if key in ('\x1b','q','\x03'):
            return
        if key in ('j', curses.KEY_DOWN, 'k', curses.KEY_UP):
            i = (i + (1 if key in ('j', curses.KEY_DOWN) else -1)) % len(rows)
        elif key == ' ' and not rows[i].disabled:
            rows[i].selected = not rows[i].selected
        elif key in ('a','A'):
            select = any(not r.selected and not r.disabled for r in rows)
            for row in rows:
                row.selected = select and not row.disabled
        elif key in ('w','W'):
            target = ask('Workspace name', target, FILE) or target
        elif key in ('n','N'):
            selected = quick(rows, i, target, others, reviewing=True)
            if selected:
                i = include(rows, selected)
        elif key in ('e','E') and not rows[i].disabled:
            edit(rows[i], default_host)
        elif key in ('\n','\r',curses.KEY_ENTER):
            if not chosen:
                message = 'Select at least one tab with Space'
                continue
            if not FILE.fullmatch(target):
                target = ask('Workspace name', valid=FILE) or ''
                if not target:
                    continue
            unresolved = next((r for r in chosen if not r.cwd and not r.plain and not r.name), None)
            if unresolved:
                i = rows.index(unresolved)
                if edit(unresolved, default_host, detected=bool(unresolved.host)):
                    # A closed saved destination may now match the manually opened tab.
                    rows[:] = [r for r in rows if not (r.saved_only and r.key == unresolved.key)]
                    i = rows.index(unresolved)
                continue
            path = SESSIONS / (target + '.kitty-session')
            before = path.read_bytes() if path.exists() else None
            verb = 'Replace' if before is not None else 'Create'
            screen.move(h-4, 0)
            screen.clrtobot()
            line(h-4, f'{verb} {target} with {len(chosen)} checked tab(s)?', accent)
            hints('Previous file kept as .bak' if before is not None else 'Existing tabs stay open',
                  [('Enter', 'replace' if before is not None else 'save'), ('Esc', 'back')], rows=2)
            if screen.get_wch() not in ('\n','\r',curses.KEY_ENTER):
                continue
            save(path, before, chosen)
            for row in chosen:
                if row.ssh_pid and row.host:
                    try:
                        rc('set-user-vars', '--match=id:'+str(row.window),
                           f'saved_tmux={row.ssh_pid} {target} {row.host} {row.name or "-"}')
                    except (ValueError, subprocess.SubprocessError):
                        pass  # The tab may have closed while the picker was open.
            try:
                pending = [r for r in chosen if r.pending]
                if pending:
                    launch_or_focus(pending, target)
            except (ValueError, subprocess.SubprocessError) as exc:
                raise ValueError(f'Saved {target}, but launch failed: {exc}') from exc
            screen.erase()
            line(2, f'Saved {target}   ·   {len(chosen)} tabs', accent)
            screen.refresh()
            time.sleep(.65)
            return


def main(win):
    global screen, accent, dim
    screen = win
    curses.raw()  # Receive Ctrl+S instead of pausing terminal output.
    curses.curs_set(0)
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_CYAN, -1)
    accent = curses.color_pair(1) | curses.A_BOLD
    dim = curses.A_DIM
    try:
        picker()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        screen.erase()
        line(1, 'Workspace picker', accent)
        line(3, str(exc))
        line(5, 'Press any key to close')
        screen.get_wch()


if __name__ == '__main__':
    os.environ.setdefault('ESCDELAY', '40')
    if sys.argv[1:2] == ['manage']:
        # The macOS curses repeat-character capability corrupts UTF-8 rules.
        os.environ['TERM'] = 'xterm-256color'
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        pass
