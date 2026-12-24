"""Show a passive guide while Kitty waits for the key following Cmd+D."""
from pathlib import Path

from kitty.fast_data_types import GLFW_MOD_SUPER, add_timer, current_focused_os_window_id
from kitty.launch import launch, parse_launch_args

guide = str(Path(__file__).with_name('shortcuts.zsh'))
pending = None


def on_tab_bar_dirty(boss, window, data):
    # Kitty refreshes the active tab bar on entering/leaving a keyboard mode,
    # including when the tab bar itself is hidden. Leave native key handling alone.
    global pending
    stack = getattr(boss.mappings, 'keyboard_mode_stack', ())
    if not stack or stack[-1] is pending:
        return
    mode = stack[-1]
    keys = getattr(mode, 'sequence_keys', None)
    if not keys or len(keys) != 1 or keys[0].key != ord('d') or keys[0].mods != GLFW_MOD_SUPER:
        return
    pending = mode
    origin = current_focused_os_window_id()

    def still_waiting():
        modes = boss.mappings.keyboard_mode_stack
        return (modes and modes[-1] is mode and boss.active_window is window
                and current_focused_os_window_id() == origin)

    def show(timer):
        global pending
        if not still_waiting():
            if pending is mode:
                pending = None
            return
        opts, cmd = parse_launch_args([
            '--type=os-panel', '--keep-focus', '--os-panel', 'edge=center-sized',
            '--os-panel', 'columns=74', '--os-panel', 'lines=19',
            '--os-panel', 'layer=top', '--os-panel', 'focus-policy=not-allowed',
            '--color=background=#101923', '--color=foreground=#dce6f3',
            '--window-title=Kitty shortcuts', '--var=kitty_prefix_hint=1',
            '/bin/zsh', '-f', guide, '--prefix'])
        panel = launch(boss, opts, cmd)
        if panel is None:
            return

        def check(timer):
            global pending
            if boss.window_id_map.get(panel.id) is panel:
                if still_waiting():
                    add_timer(check, .06, False)
                    return
                boss.close_windows_no_confirm([panel])
            if pending is mode:
                pending = None

        add_timer(check, .06, False)

    add_timer(show, .4, False)
