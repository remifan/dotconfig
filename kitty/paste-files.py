"""Paste the image or files on the macOS clipboard as file paths, over SSH too.

They are saved in a new folder in /tmp on the host the focused pane is connected
to, and their paths are pasted. Programs there (also inside tmux) can then open
the files. Each paste also deletes the folders of a week ago or older.

Kitty runs handle_result(). It starts this file twice more: "send" copies the
files in the background, and "show" draws the progress if that takes a while.
They share a local folder with two files: "progress" and, at the end, "result".
"""
import json
import os
import select
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import tty
from collections import deque
from contextlib import suppress

from kittens.tui.handler import result_handler
from kitty.constants import kitty_exe
from kitty.fast_data_types import add_timer, truncate_point_for_length, wcswidth
from kitty.tabs import SpecialWindow

# Prints a list of [name, path]. The names have no spaces or other special
# characters. Images that are not files yet are written to the folder argv[0].
CLIPBOARD = r"""
ObjC.import('AppKit');
function run(argv) {
    const files = [];
    for (const item of $.NSPasteboard.generalPasteboard.pasteboardItems.js || []) {
        const copied = item.stringForType('public.file-url');
        let name = 'image.png', path, data = $();
        if (copied.isNil()) {
            data = item.dataForType('public.png');
            if (data.isNil()) data = convert(item.dataForType('public.tiff'), 'png');
            if (data.isNil()) continue;
        } else {
            // (Finder gives the number of a file; this looks up its path.)
            const url = $.NSURL.URLWithString(copied).filePathURL;
            if (url.isNil()) continue;
            path = url.path.js;
            name = url.path.lastPathComponent.js.normalize('NFC')
                .replace(/[^\p{L}\p{M}\p{N}._-]+/gu, '_').replace(/^-+/, '') || 'file';
            // Few programs open these. (A photo would be ten times larger as PNG.)
            const type = /\.hei[cf]$/i.test(name) ? 'jpg' : /\.(tiff?|bmp)$/i.test(name) ? 'png' : '';
            if (type) data = convert($.NSData.dataWithContentsOfFile(path), type);
            if (!data.isNil()) name = name.replace(/\w+$/, type);
        }
        const same = n => files.some(([other]) => other.toLowerCase() === n.toLowerCase());
        for (let i = 2, first = name; same(name); i++) name = `${i}-${first}`;
        if (!data.isNil()) {
            path = `${argv[0]}/${name}`;
            if (!data.writeToFileAtomically(path, false)) throw new Error('cannot save ' + name);
        }
        files.push([name, path]);
    }
    return JSON.stringify(files);
}
function convert(data, type) {
    const image = data.isNil() ? data : $.NSBitmapImageRep.imageRepWithData(data);
    return image.isNil() ? image
        : image.representationUsingTypeProperties(type === 'png' ? 4 : 3, $({NSImageCompressionFactor: 0.9}));
}
"""

# Runs on the pane's host, where $1 is the new folder: unpack the files, then
# delete the folders of 7 days ago ("+6") or older. Every login shell can pass it
# on, as it is one line without single quotes. (/tmp/: on macOS it is a link.)
UNPACK = (
    'umask 077 && mkdir "$1" && { tar -xf - -C "$1" || { rm -rf "$1"; false; }; } && '
    '{ find /tmp/ -maxdepth 1 -type d -user "$(id -u)" -name "paste-????????-??????-????" '
    '-mtime +6 -exec rm -rf {} +; true; } 2>/dev/null')


def save(folder, name, data):
    path = os.path.join(folder, name)
    with open(path + '.new', 'w') as file:
        json.dump(data, file)
    os.replace(path + '.new', path)


def load(folder, name):
    try:
        with open(os.path.join(folder, name)) as file:
            return json.load(file)
    except OSError:
        return None


def send(folder, new, *shell):
    """Copy the clipboard's files to the folder `new` on the pane's host. Returns their paths."""
    child = None
    progress = {'pid': os.getpid(), 'title': 'Reading the clipboard', 'sent': 0, 'total': 0}
    save(folder, 'progress', progress)

    def cancel(*_):
        if child and shell[0] == 'ssh':  # (A local tar just reaches the end of its input.)
            child.terminate()
        save(folder, 'result', {})
        os._exit(1)

    signal.signal(signal.SIGTERM, cancel)
    images = os.path.join(folder, 'images')
    os.mkdir(images)
    clipboard = subprocess.run(['osascript', '-l', 'JavaScript', '-e', CLIPBOARD, images], capture_output=True)
    if clipboard.returncode:
        raise OSError(clipboard.stderr.decode(errors='replace').strip())
    files = [(name, path) for name, path in json.loads(clipboard.stdout) if os.path.isfile(path)]
    if not files:
        raise ValueError('There is no image or file on the clipboard.')
    more = f' and {len(files) - 1} more' if len(files) > 1 else ''
    host = f' to {shell[-1]}' if '--' in shell else ''
    progress.update(title=f'Sending {files[0][0]}{more}{host}', total=sum(os.path.getsize(path) for _, path in files))
    save(folder, 'progress', progress)

    class Pipe:
        saved = 0

        def write(self, data):
            child.stdin.write(data)
            progress['sent'] += len(data)
            if time.monotonic() - self.saved > .1:
                self.saved = time.monotonic()
                save(folder, 'progress', progress)

    with tempfile.TemporaryFile() as errors:
        child = subprocess.Popen([*shell, f"exec /bin/sh -c '{UNPACK}' sh {new}"],
                                 stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=errors)
        try:
            with child:
                # (Every tar reads the long and non-English names of this format.)
                with tarfile.open(fileobj=Pipe(), mode='w|', format=tarfile.GNU_FORMAT, encoding='utf-8') as tar:
                    for name, path in files:
                        with open(path, 'rb') as file:
                            about, status = tarfile.TarInfo(name), os.fstat(file.fileno())
                            about.size, about.mtime, about.mode = status.st_size, int(status.st_mtime), 0o600
                            tar.addfile(about, file)
                save(folder, 'progress', progress)
        except BrokenPipeError:
            pass  # It ended early. Its message says why.
        if child.returncode:
            errors.seek(0)
            raise OSError(errors.read().decode(errors='replace').strip() or f'It ended with code {child.returncode}.')
    return ' '.join(f'{new}/{name}' for name, _ in files)


def draw(state, speed):
    sent, total = min(state['sent'], state['total']), state['total']
    share = sent / total if total else 0
    details = [f'{sent / 1e6:.1f} of {total / 1e6:.1f} MB'] if total else []
    if total and sent == total:
        details.append('finishing')
    elif speed:
        left = (total - sent) / speed
        details += [f'{speed / 1e6:.1f} MB/s', f'{left:.0f} s left' if left < 100 else f'{left / 60:.0f} min left']
    columns, lines = os.get_terminal_size()
    width = max(10, min(60, columns - 12))
    full = int(width * share)
    screen = '\033[?2026h\033[?25l\033[2J'  # (Kitty shows it all at once, without flicker.)

    def center(row, text, style=0, length=None):
        nonlocal screen
        if length is None:
            text = text[:truncate_point_for_length(text, columns)]
            length = wcswidth(text)
        column = max(1, (columns - length) // 2 + 1)
        screen += f'\033[{max(1, lines // 2 - 2) + row};{column}H\033[{style}m{text}\033[0m'

    center(0, state['title'], 1)
    center(2, f'\033[94m{"━" * full}\033[90m{"━" * (width - full)}\033[0m {share:4.0%}', length=width + 5)
    center(3, '  ·  '.join(details))
    center(5, 'Esc  cancel', 2)
    sys.stdout.write(screen + '\033[?2026l')
    sys.stdout.flush()


def show(folder):
    """Draw the progress until the folder is deleted. Esc, or closing the window, cancels."""
    def cancel(*_):
        state = load(folder, 'progress')
        if state and load(folder, 'result') is None:
            with suppress(ProcessLookupError):
                os.kill(state['pid'], signal.SIGTERM)
        sys.exit()

    signal.signal(signal.SIGHUP, cancel)
    tty.setraw(0)
    recent = deque(maxlen=50)  # 5 seconds
    while state := load(folder, 'progress'):
        recent.append((time.monotonic(), state['sent']))
        seconds, sent = (new - old for old, new in zip(recent[0], recent[-1]))
        draw(state, sent / seconds if seconds > 1 else 0)
        if select.select([0], [], [], .1)[0] and os.read(0, 64) in (b'\033', b'\003', b''):
            cancel()


def ssh_command(line):
    """The same connection as this ssh command line, without its remote command."""
    # The first value of an option wins.
    command = ['ssh', '-T', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=12', '-o', 'ServerAliveInterval=5',
               '-o', 'ClearAllForwardings=yes', '-o', 'RemoteCommand=none']
    host = None
    words = iter(line[1:])
    for word in words:
        if word == '--':
            continue
        if not word.startswith('-'):
            if host:
                break
            host = word
            continue
        for end, flag in enumerate(word[1:], 2):
            if flag in 'BbcDEeFIiJLlmOoPpQRSWw':  # takes a value
                value = word[end:] or next(words, '')
                if flag == 'W':  # the connection through a jump host
                    return None
                if flag in 'FiJlop':
                    command += ['-' + flag, value]
                break
            if flag in '46':
                command.append('-' + flag)
    return [*command, '--', host] if host else None


def find_shell(window):
    """The command that runs a line of shell on the pane's host, and its folder."""
    for process in window.child.foreground_processes:
        line = process['cmdline'] or ['']
        program = os.path.basename(line[0])
        if program == 'mosh-client':
            raise ValueError('This works over ssh, not over mosh.')
        command = program == 'ssh' and ssh_command(line)
        if command:
            return command, process['cwd']
    return ['/bin/sh', '-c'], None


def main(args):
    pass


@result_handler(no_ui=True)
def handle_result(args, answer, target_window_id, boss):
    window = boss.window_id_map.get(target_window_id)
    if window is None or getattr(window, 'pasting_files', False):
        return

    def fail(message):
        if tab := window.tabref():
            error = boss.create_special_window_for_show_error('Could not paste the files', message, window.id)
            tab.new_special_window(error, copy_colors_from=window)

    try:
        shell, cwd = find_shell(window)
    except ValueError as error:
        fail(str(error))
        return
    this_file = main.__code__.co_filename  # (Kitty sets no __file__ here.)
    folder = tempfile.mkdtemp(prefix='kitty-paste-')
    window.pasting_files = True
    overlay = None

    def slow(timer):
        nonlocal overlay
        tab = window.tabref()
        if tab and load(folder, 'progress') and load(folder, 'result') is None:
            overlay = tab.new_special_window(
                SpecialWindow([kitty_exe(), '+launch', this_file, 'show', folder], override_title='Pasting files',
                              overlay_for=window.id), copy_colors_from=window)
            overlay.pasting_files = True  # Ignore the shortcut there too.

    def done(status, error):
        window.pasting_files = False
        result = load(folder, 'result')
        shutil.rmtree(folder, ignore_errors=True)
        if overlay:
            boss.mark_window_for_close(overlay.id)
        if result is None:
            fail(str(error or 'It stopped unexpectedly.'))
        elif 'error' in result:
            fail(result['error'])
        elif 'paths' in result:  # (Neither if it was cancelled.)
            # Claude Code attaches every image if spaces separate the paths. The
            # last space keeps the next paste apart.
            window.paste_text(result['paths'] + ' ')

    new = time.strftime('/tmp/paste-%Y%m%d-%H%M%S-') + os.urandom(2).hex()
    boss.run_background_process([kitty_exe(), '+launch', this_file, 'send', folder, new, *shell],
                                cwd=cwd, notify_on_death=done)
    add_timer(slow, 1, False)


if __name__ == '__main__':
    action, folder, *rest = sys.argv[1:]
    if action == 'show':
        show(folder)
    else:
        try:
            result = {'paths': send(folder, *rest)}
        except Exception as error:
            result = {'error': str(error)}
        save(folder, 'result', result)
