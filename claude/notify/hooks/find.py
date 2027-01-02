#!/usr/bin/env python3
"""What the popup of find.sh shows: fzf in the upper half, and below it, live, the screen of the agent selected there.

    find.py <find.sh> <folder for its files>

fzf can show a screen, too, but draws all of it again for each change, which is slow over SSH. So it runs in a terminal
of its own here, which is only as high as the upper half. What it draws is passed on, and below, only the lines that
have changed are drawn. The list is live, too: if an agent finishes, or needs you, fzf loads it again.
"""
import fcntl
import os
import pty
import re
import select
import signal
import socket
import struct
import subprocess
import sys
import termios
import time
import tty

sys.dont_write_bytecode = True
from monitor import blank, cells, clip, colour, length, output, parse, tmux  # noqa: E402

RULE = "#3a6ea5"
MOUSE = re.compile(rb"\033\[<(\d+);(\d+);(\d+)[Mm]|\033\[1;2([AB])")
CLEARS = re.compile(rb"\033\[[0-3]?J|\033\[\?1049h")


def write(where, data):
    while data:
        data = data[os.write(where, data):]


class Popup:
    def __init__(self, script, folder):
        self.script, self.folder = script, folder
        self.pane, self.up, self.screen, self.lines, self.drawn = "", 0, None, [], []
        self.changed, self.held, self.keys, self.loading, self.request = False, b"", b"", 0, None
        self.lister, self.listed = None, b""
        os.mkfifo(folder + "/news")
        self.news = os.open(folder + "/news", os.O_RDWR | os.O_NONBLOCK)
        with open(folder + "/first", "rb") as file:
            self.shown = self.save(file.read())
        self.child, self.fzf = pty.fork()
        if not self.child:
            self.start()
        self.resize()

    def save(self, listed):
        """The first line is the one at the top, about those that wait. Then comes the list."""
        for name, text in zip(("waiting", "list"), listed.split(b"\n", 1)):
            with open("%s/%s" % (self.folder, name), "wb") as file:
                file.write(text)
        return listed

    def start(self):
        os.dup2(os.open(self.folder + "/list", os.O_RDONLY), 0)
        os.dup2(os.open(self.folder + "/choice", os.O_WRONLY | os.O_CREAT, 0o600), 1)
        following = "transform('%s' next '%s' %%d {1} {*1})" % (self.script, self.folder)
        news = "execute-silent(echo %%s 1<>'%s/news')" % self.folder  # (This way, it never waits for a reader.)
        with open(self.folder + "/waiting") as file:
            header = file.read()
        os.execvp("fzf", [
            "fzf", "--ansi", "--delimiter=\t", "--with-nth=2..", "--nth=1,3..", "--tabstop=1", "--tiebreak=index", "--no-multi",
            "--layout=reverse", "--info=inline-right", "--prompt=Go to: ", "--header=" + header, "--no-scrollbar",
            "--highlight-line", "--with-shell=sh -c", "--listen=%s/fzf.sock" % self.folder, "--id-nth=1",
            "--bind=left-click:accept", "--bind=tab:" + following % 1, "--bind=shift-tab:" + following % -1,
            "--bind=focus:" + news % "{1}", "--bind=zero:" + news % "none", "--bind=load:untrack-current+" + news % "loaded",
            "--color=fg+:#ffffff,bg+:#1f3347,gutter:#0b121c,hl:#3fcfff,hl+:#3fcfff,pointer:#3fcfff,prompt:#3fcfff,border:#3a6ea5"])

    def resize(self):
        self.width, height = os.get_terminal_size(0)
        self.rows = height // 2  # (with the rule above it)
        self.top = height - self.rows
        fcntl.ioctl(self.fzf, termios.TIOCSWINSZ, struct.pack("HHHH", self.top, self.width, 0, 0))
        self.drawn, self.changed = [], True

    def typed(self, data):
        """Keys go to fzf, except those that scroll the lower half."""
        end = 0
        rest = b""
        for key in MOUSE.finditer(data):
            button, _, y, arrow = key.groups()
            rest += data[end:key.start()]
            end = key.end()
            if arrow:
                self.scroll(1 if arrow == b"A" else -1)
            elif int(y) <= self.top:
                rest += key.group()
            elif button in (b"64", b"65"):
                self.scroll(1 if button == b"64" else -1)
        self.keys += rest + data[end:]

    def scroll(self, lines):
        self.up = max(0, min(self.up + lines, len(self.lines) - self.rows + 1))
        self.changed = True

    def read(self):
        """The screen of the agent that is selected, without the empty lines at the end."""
        screen = tmux("capture-pane", "-ep", "-t", self.pane) if self.pane.startswith("%") else ""
        if screen != self.screen:
            self.screen, self.lines = screen, parse(screen)
            while self.lines and blank(self.lines[-1]):
                self.lines.pop()
            self.scroll(0)

    def draw(self):
        self.changed = False
        end = len(self.lines) - self.up
        lines = self.lines[max(0, end - self.rows + 1):end]
        lines = [cells("─" * self.width, colour(RULE))] + lines + [[]] * (self.rows - 1 - len(lines))
        out = []
        for i, line in enumerate(lines):
            line = clip(line, self.width)
            text = output(line) + "\033[0m" + ("\033[K" if length(line) < self.width else "")
            if self.drawn[i:i + 1] != [text]:
                self.drawn[i:i + 1] = [text]
                out.append("\033[%d;1H%s" % (self.top + 1 + i, text))
        if out:
            write(1, ("\0337\033[?25l" + "".join(out) + "\0338\033[?25h").encode())

    def load(self, listed):
        """Let fzf load the new list. The line that is selected stays selected."""
        stay = "track-current+" if self.pane.startswith("%") else ""
        do = "transform-header(cat '{0}/waiting')+{1}reload-sync(cat '{0}/list')".format(self.folder, stay)
        try:
            self.request = socket.socket(socket.AF_UNIX)
            self.request.connect(self.folder + "/fzf.sock")
            self.shown = self.save(listed)
            self.request.sendall(("POST / HTTP/1.1\r\nHost: fzf\r\nContent-Length: %d\r\n\r\n%s" % (len(do), do)).encode())
        except OSError:
            return  # (It has only just started: the next time.)
        # Until that is done, it ignores keys, and draws several times: hold back both.
        self.loading = time.time() + 0.3

    def run(self):
        resized, wake = os.pipe()
        os.set_blocking(wake, False)
        signal.signal(signal.SIGWINCH, lambda *_: None)
        signal.set_wakeup_fd(wake)
        look = ask = quiet = 0
        while True:
            now = time.time()
            if now >= look:
                self.read()
                look = now + 0.1
            if now >= ask and not self.lister:
                self.lister = subprocess.Popen([self.script, "list"], stdout=subprocess.PIPE)
                ask = now + 0.5
            if self.loading and now > self.loading:
                self.loading = 0
            if self.keys and not self.loading:
                write(self.fzf, self.keys)
                self.keys = b""
            if self.changed and not self.held and not self.loading:
                self.draw()
            sources = [0, self.fzf, self.news, resized] + ([self.lister.stdout] if self.lister else [])
            # Pass on what fzf draws once it says no more for a moment, so that it's all in one piece.
            until = quiet if self.held and not self.loading else look
            ready = select.select(sources, [], [], max(0, until - time.time()))[0]
            if self.fzf in ready:
                try:
                    data = os.read(self.fzf, 1 << 16)
                except OSError:
                    data = b""
                if not data:
                    write(1, self.held)
                    return
                self.held += data
                quiet = time.time() + 0.004
                if CLEARS.search(data):
                    self.drawn, self.changed = [], True
            if self.news in ready:
                for word in os.read(self.news, 4096).decode().split():
                    if word == "loaded":
                        self.loading, quiet = 0, time.time() + 0.004
                    elif word != self.pane:  # ("none" if nothing is found)
                        self.pane, self.up, look = word, 0, 0
            if resized in ready:
                os.read(resized, 1024)
                self.resize()
            if 0 in ready:
                data = os.read(0, 4096)
                while re.search(rb"\033\[<[\d;]*$", data) and select.select([0], [], [], 0.02)[0]:
                    data += os.read(0, 4096)
                if not data:
                    return
                self.typed(data)
            if self.lister and self.lister.stdout in ready:
                data = os.read(self.lister.stdout.fileno(), 1 << 16)
                self.listed += data
                if not data:
                    self.lister.communicate()
                    if self.listed and self.listed != self.shown and not self.loading:
                        self.load(self.listed)
                    self.lister, self.listed = None, b""
            if self.held and not self.loading and time.time() >= quiet:
                write(1, self.held)
                self.held = b""


if __name__ == "__main__":
    before = termios.tcgetattr(0)
    tty.setraw(0)
    try:
        Popup(*sys.argv[1:]).run()
    finally:
        termios.tcsetattr(0, termios.TCSADRAIN, before)
