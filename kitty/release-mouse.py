"""Release a stuck mouse in the focused Kitty pane without erasing any text."""
from kittens.tui.handler import result_handler


def main(args):
    pass


@result_handler(no_ui=True)
def handle_result(args, answer, target_window_id, boss):
    window = boss.window_id_map.get(target_window_id)
    if window is None:
        return
    # Mouse tracking, mouse coordinate protocols and focus events. Do not send
    # any input to the foreground job, reset the screen, or switch its buffer.
    for mode in (1003, 1002, 1000, 1005, 1006, 1015, 1016, 1004):
        window.screen.reset_mode(mode, True)
