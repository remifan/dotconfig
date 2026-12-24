"""Run one managed SSH tab. Only network failures trigger automatic retries."""
import argparse
import os
from pathlib import Path
import re
import select
import socket
import subprocess
import sys
import termios
import time
import tty

HERE = Path(__file__).resolve().parent
NETWORK = re.compile(
    rb'broken pipe|connection (?:reset|timed out|refused|closed|aborted)|'
    rb'closed by remote host|timed out|timeout, server|not responding|'
    rb'network is (?:down|unreachable)|no route to host|host is down|'
    rb'could not resolve hostname|temporary failure in name resolution|'
    rb'operation timed out|socket is not connected|network dropped', re.I)
STOP = re.compile(rb'permission denied|authentication fail|too many authentication|'
                  rb'host key verification failed|host identification has changed|'
                  rb'bad permissions|bad configuration|no matching host key', re.I)


def paint_tab(host):
    # Use the same target-to-color algorithm as interactive zsh.
    subprocess.run(['/bin/zsh', '-f', '-c',
                    'source "$1" && _codex_kitty_ssh_tab_preexec "ssh $2"',
                    'workspace', str(HERE / 'ssh-tab-color.sh'), host], check=False)


def connect(host, name, attach_only=False):
    remote = []
    if name:
        remote = ['tmux', 'attach-session', '-t', '=' + name] if attach_only else ['tmux', 'new-session', '-A', '-s', name]
    command = ['/usr/bin/ssh', '-t', '-o', 'ConnectTimeout=12', '-o', 'ServerAliveInterval=15',
               '-o', 'ServerAliveCountMax=3', '--', host, *remote]
    # With a remote PTY, remote output uses stdout. Mirror local SSH diagnostics.
    output = b''
    with subprocess.Popen(command, stderr=subprocess.PIPE) as child:
        while True:
            block = child.stderr.read1(4096)
            if not block:
                break
            sys.stderr.buffer.write(block)
            sys.stderr.buffer.flush()
            output = (output + block)[-8192:]
        return child.wait(), output


def wait_for_retry(delay, detached, prompt):
    base = Path.home() / '.cache/kitty-workspaces'
    path = base / f"{os.environ['KITTY_PID']}-{os.environ['KITTY_WINDOW_ID']}.sock"
    fd = sys.stdin.fileno()
    previous = termios.tcgetattr(fd)
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as channel:
        sources = [fd]
        if not detached:
            # The socket is optional. A cache or path error must not kill the
            # tab, disable the timer or prevent a manual retry with Enter.
            try:
                base.mkdir(mode=0o700, parents=True, exist_ok=True)
                if path.is_socket():
                    path.unlink()
                channel.bind(str(path))
            except OSError as exc:
                print(f'Group retry unavailable ({exc}). Use Enter in this tab.', flush=True)
            else:
                sources.append(channel)
        try:
            tty.setcbreak(fd)
            termios.tcflush(fd, termios.TCIFLUSH)
            print(prompt, flush=True)
            deadline = time.monotonic() + delay if delay else None
            while True:
                timeout = max(0, deadline - time.monotonic()) if deadline else None
                ready, _, _ = select.select(sources, [], [], timeout)
                if not ready or channel in ready:
                    return
                key = os.read(fd, 1)
                if key in (b'\r', b'\n'):
                    return
                if key in (b'q', b'Q', b''):
                    raise SystemExit(0)
                if key in (b'p', b'P') and deadline:
                    deadline = None
                    print('Paused. Enter to reconnect, q to close.', flush=True)
        finally:
            termios.tcsetattr(fd, termios.TCSAFLUSH, previous)
            if channel in sources:
                try:
                    path.unlink(missing_ok=True)
                except OSError as exc:
                    print(f'Could not remove retry socket ({exc}).', flush=True)


def main(host, name='main', attach_only=False):
    if not re.fullmatch(r'[\w][\w.@-]*', host) or (name is not None and not re.fullmatch(r'[\w][\w-]*', name)):
        raise SystemExit('Use an SSH alias and a simple tmux session name.')
    paint_tab(host)
    delay = 2
    while True:
        print(f'Connecting to {host}' + (f'   /   tmux {name}' if name else ''), flush=True)
        started = time.monotonic()
        try:
            status, message = connect(host, name, attach_only)
        finally:
            # Return to the local screen and stop remote input modes before
            # prompting or waiting for a reconnect. Keep the main scrollback.
            print('\033[?1049l\033[?1003l\033[?1002l\033[?1000l'
                  '\033[?1005l\033[?1006l\033[?1015l\033[?1016l\033[?1004l'
                  '\033[>4;0m\033[<u\033[?25h', end='', flush=True)
        if time.monotonic() - started > 90:
            delay = 2
        retry = status == 255 and NETWORK.search(message) and not STOP.search(message)
        if retry:
            prompt = f'\n{host} disconnected. Retrying in {delay}s. Enter now, p pause, q close.'
        else:
            reason = 'Detached' if status == 0 else f'SSH or tmux stopped (exit {status})'
            prompt = f'\n{reason}. Enter to connect again, q to close.'
        wait_for_retry(delay if retry else None, status == 0, prompt)
        delay = min(60, delay * 2) if retry else 2


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--attach-only', action='store_true', help='Attach to an existing tmux session without creating it.')
    mode.add_argument('--ssh-only', action='store_true', help='Open a remote shell without tmux.')
    parser.add_argument('host')
    parser.add_argument('name', nargs='?')
    args = parser.parse_args()
    if args.ssh_only and args.name:
        parser.error('--ssh-only does not take a tmux session name')
    try:
        main(args.host, None if args.ssh_only else (args.name or 'main'), args.attach_only)
    except KeyboardInterrupt:
        pass
