"""Local Kitty actions for managed SSH workspaces."""
import os
import socket
from pathlib import Path
from kittens.tui.handler import result_handler


def main(args):
    pass


@result_handler(no_ui=True)
def handle_result(args, answer, target_window_id, boss):
    if args[1] == 'retry':
        # Only waiting clients have a socket. Never type into a terminal or signal ssh.
        base = Path.home() / '.cache/kitty-workspaces'
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as channel:
            channel.setblocking(False)
            for window in boss.all_windows:
                path = base / f'{os.getpid()}-{window.id}.sock'
                try:
                    channel.sendto(b'retry', str(path))
                except OSError:
                    # A live tab has no socket. One inaccessible socket should
                    # not prevent retries in the rest of the workspace.
                    continue
        return
    if args[1] == 'close':
        session = boss.active_session
        if not session:
            boss.show_error('No active workspace', 'Focus a tab opened from a saved session first.')
            return
        members = tuple(w for w in boss.all_windows if w.created_in_session_name == session)
        if not members:
            return

        def close(yes):
            if yes:
                boss.close_windows_no_confirm([w for w in members if w.created_in_session_name == session
                                               and boss.window_id_map.get(w.id) is w])

        boss.confirm(f'Close {session} ({len(members)} panes)? Remote tmux sessions stay on their hosts.',
                     close, window=boss.active_window, confirm_on_accept=False, title='Close workspace?')
