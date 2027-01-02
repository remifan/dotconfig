#!/usr/bin/env python3
"""A wall of all coding agents in tmux: each tile shows the end of a screen, live.

    monitor.py <tty of the terminal you are in>

It only reads the screens, so an agent that waits keeps its mark until you go there. It
runs in a session of its own, which tmux removes once no terminal shows it. If another
kitty tab shows it already, go there. (It uses formats from .tmux.conf.)
"""
import functools
import math
import os
import re
import select
import shlex
import signal
import subprocess
import sys
import termios
import tty
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
VIEWS = "all", "waiting", "marked"
STATES = {"asks": "needs you", "broken": "failed", "done": "finished"}
BRIGHT = "#3fcfff"
BUSY = re.compile(r"\besc (to )?interrupt\b")
COLOURS = re.compile(r"\033\[[\d;:]*m")


def tmux(*args):
    done = subprocess.run(("tmux",) + args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return done.stdout.decode("utf-8", "replace")


def jump(terminal, pane):
    tmux("run-shell", "-b", shlex.join([HERE + "/jump.sh", terminal, pane]))


def show(terminal):
    pane = tmux("list-panes", "-a", "-f", "#{@monitor}", "-F", "#{pane_id}").split()
    if pane:
        jump(terminal, pane[0])
        return
    width, height = tmux("display-message", "-p", "-c", terminal, "#{client_width} #{client_height}").split()
    new = ["-n", "monitor", "-c", os.path.expanduser("~"), "-x", width, "-y", height, "-F", "#{session_id} #{pane_id}",
           shlex.join([sys.executable, os.path.abspath(__file__)])]
    # (The name may be taken.)
    made = tmux("new-session", "-dP", "-s", "monitor", *new) or tmux("new-session", "-dP", *new)
    session, pane = made.split()
    # When it ends, tmux goes back to the last session, instead of closing the terminal.
    tmux("set-option", "-p", "-t", pane, "@monitor", "1", ";", "set-option", "-t", session, "detach-on-destroy", "off", ";",
         "switch-client", "-c", terminal, "-t", session, ";", "set-option", "-t", session, "destroy-unattached", "on")


# Text on a screen is a list of cells: (sign, width, colours), with colours as in "\033[...m".

@functools.lru_cache(None)
def width_of(sign):
    if unicodedata.category(sign) in ("Mn", "Me", "Cf"):
        return 0
    return 2 if unicodedata.east_asian_width(sign) in "WF" else 1


def cells(text, colours=""):
    if text.isascii():
        return [(sign, 1, colours) for sign in text]
    line = []
    for sign in text:
        width = width_of(sign)
        if width or not line:
            line.append((sign, width, colours))
        else:  # (It belongs to the one before, which U+FE0F makes a wide emoji.)
            before = line.pop()
            line.append((before[0] + sign, 2 if sign == "\ufe0f" else before[1], before[2]))
    return line


def length(line):
    return sum(cell[1] for cell in line)


def clip(line, width):
    if length(line) <= width:
        return line
    while line and length(line) > width - 1:
        line = line[:-1]
    return line + cells("…", line[-1][2] if line else "") if width > 0 else []


def output(line):
    out, last = [], None
    for sign, _, colours in line:
        if colours != last:
            out.append("\033[0;%sm" % colours if colours else "\033[0m")
            last = colours
        out.append(sign)
    return "".join(out)


OFF = {22: (1, 2), 23: (3,), 24: (4,), 25: (5,), 27: (7,), 28: (8,), 29: (9,), 39: (38,), 49: (48,), 55: (53,), 59: (58,)}


def change(now, codes):
    """Apply the codes of "\033[<codes>m" to now: a dict from each kind of colour to its code."""
    codes = codes.split(";")
    while codes:
        code = codes.pop(0)
        kind = int(code.split(":")[0] or 0)
        if kind == 0:
            now.clear()
        elif kind in OFF:
            for other in OFF[kind]:
                now.pop(other, None)
        elif kind in (38, 48, 58):
            if ":" not in code:  # ("38;5;<number>" or "38;2;<red>;<green>;<blue>")
                more = 4 if codes[:1] == ["2"] else 2
                code, codes = ";".join([code] + codes[:more]), codes[more:]
            now[kind] = code
        elif 30 <= kind <= 37 or 90 <= kind <= 97:
            now[38] = code
        elif 40 <= kind <= 47 or 100 <= kind <= 107:
            now[48] = code
        else:
            now[4 if kind == 21 else kind] = code


PART = re.compile(r"\033\[([\d;:]*)m|\033\].*?(?:\033\\|\a)|\033.|([\x0e\x0f\n])|([^\033\x0e\x0f\n]+)", re.S)
FRAMES = str.maketrans("jklmnqtuvwx", "┘┐┌└┼─├┤┴┬│")


def parse(screen):
    """The lines of a screen, as printed by capture-pane -e. (Colours go on into the next line.)"""
    now, colours, frames, lines = {}, "", False, [[]]
    for part in PART.finditer(screen):
        codes, control, text = part.groups()
        if text:
            lines[-1] += cells(text.translate(FRAMES) if frames else text, colours)
        elif codes is not None:
            change(now, codes)
            colours = ";".join(now.values())
        elif control == "\n":
            lines.append([])
        elif control:
            frames = control == "\x0e"
    return lines


def blank(line):
    return all(sign == " " for sign, _, _ in line)


def words(line):
    """Does it say anything? Not: empty lines, rules (also with a name in them), an empty prompt."""
    text = "".join(sign for sign, _, _ in line).lstrip()
    return text[:1] != "─" and any(sign.isalnum() for sign in text)


def wrap(line, width):
    if length(line) <= width:
        return [line]
    if width < 10:
        return [clip(line, width)]
    # First shorten rules and gaps. (A big gap at the start: it was on the right.)
    start = next((i for i, cell in enumerate(line) if cell[0] != " "), 0)
    if start > width // 3:
        line, start = line[start - 2:], 2
    short = line[:start]
    for i in range(start, len(line)):
        if i < start + 2 or line[i][0][0].isalnum() or not line[i][0] == line[i - 1][0] == line[i - 2][0]:
            short.append(line[i])
    line, rows = short, []
    bullet = len(line) > start + 1 and not line[start][0].isalnum() and line[start + 1][0] == " "
    indent = cells(" " * (start + 2 * bullet))
    while length(line) > width:
        end = used = 0
        while used + line[end][1] <= width:
            used += line[end][1]
            end += 1
        end = max(end, len(indent) + 1)  # (Each row must take something.)
        # Between words, if there is a gap in the second half.
        gap = next((i for i in range(end, max(end // 2, len(indent)), -1) if line[i][0] == " "), 0)
        rows.append(line[:gap or end])
        line = line[gap + 1 if gap else end:]
        while line and line[0][0] == " ":
            line = line[1:]
        line = indent + line
    return rows if blank(line) else rows + [line]


def end_of(lines, width, height):
    """What a tile shows: the last lines, wrapped. If not all fit, only those with words."""
    while lines and blank(lines[-1]):
        lines = lines[:-1]
    if len(lines) > height or sum(len(wrap(line, width)) for line in lines) > height:
        lines = [line for line in lines if words(line)]
    rows = []
    for line in reversed(lines):
        if len(rows) >= height:
            break
        rows = wrap(line, width) + rows
    return rows[-height:] if height > 0 else []


def shares(total, count):
    """Split a length into parts that differ by at most 1."""
    return [total // count + (i < total % count) for i in range(count)]


def layout(count, width, height):
    """How many columns, and how many rows at a time: tiles 3.5 times as wide as high look best."""
    def rank(columns):
        w, h = (width - columns + 1) // columns, height // math.ceil(count / columns)
        return h >= 6, columns == 1 or w >= 60, -abs(math.log(max(w, 1) / max(h, 1) / 3.5))

    columns = max((c for c in range(1, count + 1) if c == 1 or (width - c + 1) // c >= 40), key=rank)
    return columns, max(1, min(math.ceil(count / columns), height // 6))


def colour(hexa, back=False):
    return "%d;2;%d;%d;%d" % ((48 if back else 38,) + tuple(int(hexa[i:i + 2], 16) for i in (1, 3, 5)))


def colours_of(style, fallback):
    """The two colours of a style of tmux: "fg=#e0c98a,bg=#4a3f22"."""
    found = dict(re.findall(r"\b([fb]g)=(#[0-9a-fA-F]{6})", style))
    return found.get("fg", fallback[0]), found.get("bg", fallback[1])


class Wall:
    def __init__(self):
        self.pane = os.environ["TMUX_PANE"]
        *styles, self.keys, self.view, self.filter, self.chosen = tmux(
            "display-message", "-p", "-t", self.pane, "#{@asks-style}\t#{@broken-style}\t#{@done-style}\t#{@list-keys}"
            "\t#{@monitor-view}\t#{@monitor-filter}\t#{E:@previous}").rstrip("\n").split("\t")
        self.styles = dict(zip(STATES, (colours_of(style, ("#cccccc", "#3a3a3a")) for style in styles)))
        self.keys = self.keys.strip()
        if self.view not in VIEWS:
            self.view = "all"
        self.agents, self.screens, self.busy, self.ends, self.drawn = [], {}, {}, {}, {}
        self.index, self.tiles, self.size, self.pressed, self.typing, self.buttons = 0, [], None, None, False, []

    def read(self):
        """Ask tmux for the agents and their screens."""
        listed = tmux("list-panes", "-a", "-f", "#{m/r:#{@agents},#{pane_current_command}}", "-F",
                      "#{pane_id}\t#{@agent-state}\t#{@monitor-mark}\t#{pane_current_command}\t#{session_name}:#{window_index}"
                      "#{?#{e|>:#{window_panes},1},.#{pane_index},}\t#{E:@agent-name}")
        self.agents = [line.split("\t", 5) for line in listed.splitlines() if line.count("\t") >= 5]
        if self.agents:
            command = []
            for pane, *_ in self.agents:
                command += ["capture-pane", "-ep", "-t", pane, ";", "display-message", "-p", "\x1e", ";"]
            # (If one was closed just now, the ones after it come the next time.)
            for (pane, *_), screen in zip(self.agents, tmux(*command[:-1]).split("\x1e\n")[:-1]):
                if screen != self.screens.get(pane):
                    self.screens[pane] = screen
                    last = [line for line in COLOURS.sub("", screen).split("\n") if line.strip()][-8:]
                    self.busy[pane] = any(BUSY.search(line) for line in last)
        self.arrange()

    def label(self, agent):
        return STATES.get(agent[1]) or ("working" if self.busy.get(agent[0]) else "")

    def fits(self, agent):
        """Is it in this view, and does it match the filter: all words, but none with a "!" before it?"""
        if self.view != "all" and not agent[1 if self.view == "waiting" else 2]:
            return False
        text = " ".join([self.label(agent) or "idle"] + agent[3:]).lower()
        return all((word[1:] not in text) if word[0] == "!" else word in text
                   for word in self.filter.lower().split() if word != "!")

    def arrange(self):
        """Which agents are shown, and where: (number, x, y, width, height)."""
        self.shown = [agent for agent in self.agents if self.fits(agent)]
        panes = [agent[0] for agent in self.shown]
        if self.chosen in panes:
            self.index = panes.index(self.chosen)
        elif self.typing:
            self.index = 0
        self.index = max(0, min(self.index, len(panes) - 1))
        self.chosen = panes[self.index] if panes else self.chosen
        width, height = os.get_terminal_size()
        if (width, height) != self.size:
            self.size, self.drawn = (width, height), {}
        self.tiles, self.page, self.pages, self.per_page, self.columns, count = [], 0, 1, 1, 1, len(panes)
        if not count:
            return
        self.columns, rows = layout(count, width, height - 1)
        self.per_page = self.columns * rows
        self.page, self.pages = self.index // self.per_page, math.ceil(count / self.per_page)
        first, y = self.page * self.per_page, 1
        for row, h in enumerate(shares(height - 1, rows)):
            numbers = range(first + row * self.columns, min(first + (row + 1) * self.columns, count))
            x = 1
            # (A shorter last row leaves the rest empty, so that all tiles are alike.)
            for i, w in zip(numbers, shares(width - self.columns + 1, self.columns)):
                self.tiles.append((i, x, y, w, h))
                x += w + 1
            y += h

    def end(self, pane, width, height):
        """The end of a screen, made again only if something has changed."""
        key, screen = (width, height), self.screens.get(pane, "")
        known = self.ends.get(pane)
        if not known or known[0] != key or known[1] != screen:
            known = self.ends[pane] = key, screen, end_of(parse(screen), width, height)
        return known[2]

    def tile(self, number, width, height):
        """Its lines, each with the sign for the right edge. If the agent is busy, it has a frame."""
        pane, state, mark, command, where, name = self.shown[number]
        busy, label = self.busy.get(pane), self.label(self.shown[number])
        rows = self.end(pane, width - 3, height - 1 - bool(busy))
        chosen = pane == self.chosen
        front, back = self.styles.get(state, ("#b9cbdd", "#1c2733"))
        edge = front if state in STATES else "#33475a"
        text = front if state in STATES else BRIGHT
        right = cells(" %s " % label if label else "", ";".join((colour(text), colour(back, True))))
        if chosen:
            front, back, edge = "#ffffff", "#3a6ea5", "#5b9bd5"
        bar = colour(back, True)
        title = ";".join((colour(front), bar))
        key = self.keys[number] if number < len(self.keys) else " "
        left = cells(" %s " % key, ";".join(("2", title))) + cells("• " if mark else "", ";".join((colour("#ffffff" if chosen else BRIGHT), bar)))
        right = cells(" %s " % command, "2;" + title) + right
        left = clip(left + cells(where, "1;" + title) + cells("  " + name, title), width - length(right))
        yield left + cells(" " * (width - length(left) - length(right)), bar) + right, []
        side, frame = "│" if busy else "▎", colour(BRIGHT if busy else edge)
        for i in range(height - 1 - bool(busy)):
            yield cells(side + " ", frame) + (rows[i] if i < len(rows) else []), cells("│" if busy else "", frame)
        if busy:
            yield cells("└" + "─" * (width - 2), frame), cells("┘", frame)

    def foot(self):
        """The last line. A click on a part of it does the same as its key."""
        count, all_ = len(self.shown), len(self.agents)
        waiting = sum(agent[1] in STATES for agent in self.agents)
        agents = "%s%d agent%s" % ("%d of " % count if count != all_ else "", all_, "s" * (all_ != 1))
        if self.typing:
            parts = [(" /" + self.filter, "", 1), (" ", "", 7), ("  %s   " % agents, "", 0), ("Enter: keep it", "\r", 0), ("   ", "", 0),
                     ("Esc: show all", "\033", 0), ("   (all words must match, !word: must not)", "", 0)]
        else:
            parts = [(" %s, %d waiting   " % (agents, waiting), "", 0), ("v:", "v", 0)]
            for view in VIEWS:
                parts += [(" ", "", 0), (view, view, view == self.view)]
            parts += [("   ", "", 0), ("/" + self.filter if self.filter else "/: filter", "/", bool(self.filter))]
            if self.filter:
                parts += [(" (", "", 0), ("/: change", "/", 0), (", ", "", 0), ("Esc: show all", "\033", 0), (")", "", 0)]
            parts += [("   ", "", 0), ("Space: mark", " ", 0), ("   ", "", 0), ("Enter or click: go", "", 0), ("   ", "", 0), ("q: back", "q", 0)]
        if self.pages > 1:
            parts = [(" %d/%d (PgDn) " % (self.page + 1, self.pages), "6~" if self.page + 1 < self.pages else "5~", 1)] + parts
        # If the line is too long, these can go (with the gap after them).
        for hint in "Enter or click: go", "Space: mark":
            texts = [part[0] for part in parts]
            if hint in texts and length(cells("".join(texts))) > self.size[0]:
                del parts[texts.index(hint):texts.index(hint) + 2]
        line, self.buttons = [], []
        for text, key, style in parts:
            start = length(line) + 1
            line += cells(text, {0: colour("#7d8fa1"), 1: "1;" + colour(BRIGHT), 7: "7;" + colour(BRIGHT)}[int(style)])
            if key:
                self.buttons.append((start, length(line), key))
        return clip(line, self.size[0])

    def draw(self):
        width, height = self.size
        wanted = {}
        for number, x, y, w, h in self.tiles:
            for i, (line, edge) in enumerate(self.tile(number, w, h)):
                wanted[y + i, x] = w, output(line) + ("\033[%dG" % (x + w - 1) + output(edge) if edge else "")
        if not self.tiles:
            text = {"all": "No agent is running", "waiting": "No agent is waiting for you",
                    "marked": "No agent is marked: go to the view of all (v), and mark some with Space"}[self.view]
            if self.filter.strip() and self.agents:
                text = "No agent matches"
            wanted[height // 2, 1] = width, output(cells(" " * ((width - len(text)) // 2) + text, colour("#7d8fa1")))
        wanted[height, 1] = width, output(self.foot())
        # Clear it all if the tiles are in other places, or else write only what has changed.
        places = {place: w for place, (w, _) in wanted.items()}
        out = []
        if places != self.drawn.get("places"):
            self.drawn = {"places": places}
            out.append("\033[0m\033[2J")
        for (y, x), (w, text) in wanted.items():
            if self.drawn.get((y, x)) != text:
                self.drawn[y, x] = text
                out.append("\033[%d;%dH\033[0m\033[%dX%s" % (y, x, w, text))
        if out:
            os.write(1, ("\033[?2026h" + "".join(out) + "\033[0m\033[?2026l").encode())

    def choose(self, number):
        if self.shown:
            self.index = max(0, min(number, len(self.shown) - 1))
            self.chosen = self.shown[self.index][0]

    def go(self):
        if self.shown:
            clients = tmux("list-clients", "-t", self.pane, "-F", "#{client_activity} #{client_tty}").split("\n")
            jump(max(clients).split()[-1], self.chosen)

    def mark(self):
        if self.shown:
            tmux("set-option", "-p" if not self.shown[self.index][2] else "-pu", "-t", self.chosen, "@monitor-mark",
                 *["1"] * (not self.shown[self.index][2]))

    def keep(self, view, text):
        """Set the view and the filter, also for the next time. (tmux takes a ; at the end for its own.)"""
        self.view, self.filter = view, text
        tmux("set-option", "-g", "@monitor-view", view, ";",
             "set-option", "-g", "@monitor-filter", text[:-1] + "\\;" if text.endswith(";") else text)

    def mouse(self, button, x, y, down):
        """Like key: False at the end."""
        if y == self.size[1]:
            key = next((key for start, end, key in self.buttons if start <= x <= end), "")
            return not key or button != 0 or down or self.key(key)
        over = next((i for i, left, top, w, h in self.tiles if left <= x < left + w and top <= y < top + h), None)
        if button in (64, 65):
            self.turn(1 if button == 65 else -1)
        elif button == 0 and down:
            self.pressed = over
        elif button == 0 and over is not None and over == self.pressed:
            self.choose(over)
            self.go()
        elif button == 2 and down and over is not None:
            self.choose(over)
            self.mark()
        return True

    def turn(self, pages):
        if 0 <= self.page + pages < self.pages:
            self.choose(self.index + pages * self.per_page)

    def key(self, key):
        moves = {"^A": -self.columns, "^B": self.columns, "^C": 1, "^D": -1,
                 "k": -self.columns, "j": self.columns, "l": 1, "h": -1}
        if not key:
            return True
        if key == "\x03":
            return False
        if key == "\033" and (self.typing or self.filter):
            self.typing = False
            self.keep(self.view, "")
        elif self.typing and key in ("\r", "\n"):
            self.typing = False
        elif self.typing and key in ("\x7f", "\b", "\x15", "\x17"):  # Backspace, Ctrl-U, Ctrl-W
            self.typing = bool(self.filter)
            self.keep(self.view, {"\x15": "", "\x17": re.sub(r"\S*\s*$", "", self.filter)}.get(key, self.filter[:-1]))
        elif self.typing and len(key) == 1:
            self.keep(self.view, self.filter + key if key.isprintable() else self.filter)
        elif key in ("q", "\033"):
            return False
        elif key == "/":
            self.typing = True
        elif key in VIEWS:
            self.keep(key, self.filter)
        elif key in ("\r", "\n"):
            self.go()
        elif key == " ":
            self.mark()
        elif key == "v":
            self.keep(VIEWS[(VIEWS.index(self.view) + 1) % len(VIEWS)], self.filter)
        elif key in ("5~", "6~"):
            self.turn(1 if key == "6~" else -1)
        elif key in moves:
            to, last = self.index + moves[key], len(self.shown) - 1
            # (Down from above a shorter row: to its last tile.)
            if 0 <= to and to // self.columns <= last // self.columns:
                self.choose(to)
        elif key in self.keys and self.keys.index(key) < len(self.shown):
            self.choose(self.keys.index(key))
            self.go()
        return True


KEY = re.compile(r"\033\[<(\d+);(\d+);(\d+)([Mm])|\033[\[O]([A-D])|\033\[([56]~)|\033\[[\d;?<]*[@-~]|(.)", re.S)


def run():
    wall = Wall()
    resized, wake = os.pipe()
    os.set_blocking(wake, False)
    signal.signal(signal.SIGWINCH, lambda *_: None)
    signal.set_wakeup_fd(wake)
    before = termios.tcgetattr(0)
    tty.setraw(0)
    os.write(1, b"\033[?1049h\033[?25l\033[?1000h\033[?1006h")
    try:
        while True:
            wall.read()
            wall.draw()
            ready = select.select([0, resized], [], [], 1)[0]
            if resized in ready:
                os.read(resized, 1024)
            if 0 not in ready:
                continue
            typed = os.read(0, 4096)
            while typed and select.select([0], [], [], 0.02)[0]:  # (the rest of a sequence)
                typed += os.read(0, 4096)
            if not typed:
                return
            for button, x, y, end, arrow, page, key in KEY.findall(typed.decode("utf-8", "replace")):
                if button:
                    go_on = wall.mouse(int(button), int(x), int(y), end == "M")
                else:
                    go_on = wall.key("^" + arrow if arrow else page or key)
                if not go_on:
                    return
    finally:
        os.write(1, b"\033[?1000l\033[?1006l\033[?25h\033[?1049l")
        termios.tcsetattr(0, termios.TCSADRAIN, before)


if __name__ == "__main__":
    show(sys.argv[1]) if len(sys.argv) > 1 else run()
