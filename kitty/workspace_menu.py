"""Presentation for the Kitty workspace manager. All coordinates are terminal cells."""
import curses
import unicodedata

# ANSI slots defined in workspace-colors.conf for this overlay only.
PANEL, CORAL, MINT, KEY, SELECT, RULE, BLUE, SOFT = range(8)
TEXT = -1


def cells(char):
    if unicodedata.combining(char):
        return 0
    return 2 if unicodedata.east_asian_width(char) in ('W', 'F') else 1


def width(text):
    return sum(map(cells, text))


def clip(text, limit):
    text = ''.join(c if c.isprintable() else ' ' for c in text)
    if limit < 1:
        return ''
    if width(text) <= limit:
        return text
    used = 0
    for i, char in enumerate(text):
        used += cells(char)
        if used >= limit:
            return text[:i] + '…'
    return text


class Menu:
    def __init__(self, screen):
        self.screen = screen
        self.pairs = {}

    def style(self, fg, bg):
        if (fg, bg) not in self.pairs:
            pair = 2 + len(self.pairs)
            curses.init_pair(pair, fg, bg)
            self.pairs[fg, bg] = curses.color_pair(pair)
        return self.pairs[fg, bg]

    def put(self, y, x, text, fg=TEXT, bg=PANEL, *, bold=False, limit=None):
        space = self.w - x if limit is None else min(limit, self.w - x)
        if space <= 0 or not 0 <= y < self.h:
            return
        style = self.style(fg, bg) | (curses.A_BOLD if bold else 0)
        try:
            self.screen.addstr(self.top+y, self.left+x, clip(text, space), style)
        except curses.error:
            # A resize can invalidate the previous dimensions before KEY_RESIZE.
            pass

    def frame(self, title, caption, keys, rows=1, danger=False, minimum=0):
        self.screen.erase()
        height, columns = self.screen.getmaxyx()
        self.w = min(max(74, minimum+6), columns - (4 if columns >= 60 else 2))
        self.pad = 3 if self.w >= 54 else 2
        self.inner = self.w - 2*self.pad
        self.left = (columns-self.w)//2
        # Group each shortcut with its action even in a narrow pane.
        actions, x, line = [], 0, 0
        for key, label in keys:
            size = len(key) + len(label) + 3
            if x+size > self.inner:
                x, line = 0, line+1
            if key == 'Esc':
                x = self.inner-size
            actions.append((line, x, key, label))
            x += size + (3 if self.inner >= 72 else 2)
        gap = 1 if height >= 11+line else 0
        self.first = 2+gap
        fixed = self.first+4+2*gap+line
        count = min(rows, max(1, height-fixed))
        self.h = fixed+count
        self.top = max(0, (height-self.h)//2)
        self.detail = self.first+count+gap
        for y in range(1, self.h-1):
            self.put(y, 0, '│'+' '*(self.w-2)+'│', RULE)
        self.put(0, 0, '╭'+'─'*(self.w-2)+'╮', RULE)
        self.put(self.h-1, 0, '╰'+'─'*(self.w-2)+'╯', RULE)
        self.put(1, self.pad, '!' if danger else '▦', CORAL if danger else BLUE, bold=True)
        self.put(1, self.pad+3, title, CORAL if danger else TEXT, bold=True)
        if caption and width(caption)+width(title)+5 <= self.inner:
            self.put(1, self.w-self.pad-width(caption), caption, SOFT)
        divider = self.detail + 1 + gap
        self.put(divider, self.pad, '─'*self.inner, RULE)
        for line_no, x, key, label in actions:
            y = divider + 1 + line_no
            tint = CORAL if label == 'Trash' else BLUE
            self.put(y, self.pad+x, ' '+key+' ', tint, KEY, bold=True)
            self.put(y, self.pad+x+len(key)+3, label, SOFT)
        return count

    def draw(self, paths, pos, live, describe, message):
        if not paths:
            self.frame('Workspaces', '', [('Esc', 'Close')])
            self.put(self.first, self.pad, message or 'No saved workspaces', MINT if message else TEXT)
            self.put(self.detail, self.pad, 'Cmd+D then P to save your tabs', SOFT)
            return
        keys = [('Enter', 'Focus' if paths[pos].stem in live else 'Open')]
        if len(paths) > 1:
            keys.append(('↑↓', 'Move'))
        keys += [('R', 'Rename'), ('D', 'Trash'), ('Esc', 'Close')]
        count = self.frame('Workspaces', f'{len(paths)} saved', keys, len(paths))
        start = max(0, min(pos-count//2, len(paths)-count))
        if len(paths) > count:
            self.put(1, self.w-self.pad-12, f'{pos+1} / {len(paths)}'.rjust(12), SOFT)
        show_state = self.inner >= 45
        state_w = 9 if show_state and live.intersection(p.stem for p in paths) else 0
        name_w = min(self.inner//2, max(13, self.inner//3))
        for i in range(start, start+count):
            path = paths[i]
            try:
                tabs, hosts, names = describe(path)
            except OSError:
                tabs, hosts, names = '—', 'Unavailable', []
            y = self.first + i-start
            chosen, active = i == pos, path.stem in live
            bg = SELECT if chosen else PANEL
            if chosen:
                self.put(y, self.pad-1, '▌'+' '*(self.inner+1), BLUE, bg)
                preview = names
            if active and not show_state:
                self.put(y, self.pad, '●', MINT, bg)
            self.put(y, self.pad+2, path.stem, TEXT, bg, bold=chosen, limit=name_w-3)
            host_text = 'ssh  ' + hosts if hosts and hosts != 'Unavailable' and self.inner >= 54 else hosts
            self.put(y, self.pad+name_w, host_text or '—', BLUE if chosen else SOFT, bg,
                     limit=self.inner-name_w-state_w-9)
            self.put(y, self.w-self.pad-state_w-8, tabs.rjust(7), TEXT if chosen else SOFT, bg, limit=7)
            if show_state and active:
                self.put(y, self.w-self.pad-7, '● Open', MINT, bg)
        if message:
            self.put(self.detail, self.pad, message, BLUE, limit=self.inner)
        elif not preview or width(paths[pos].stem) > name_w-3:
            self.put(self.detail, self.pad, paths[pos].name, SOFT, limit=self.inner)
        else:
            self.put(self.detail, self.pad, 'Tabs', SOFT)
            x = self.pad+6
            for i, name in enumerate(preview):
                remaining = self.w-self.pad-x
                reserve = len(str(len(preview)-i-1))+2 if i+1 < len(preview) else 0
                if width(name)+2 > remaining-reserve and i:
                    self.put(self.detail, x, f'+{len(preview)-i}', SOFT)
                    break
                label = clip(name, remaining-reserve-2)
                self.put(self.detail, x, ' '+label+' ', TEXT, KEY)
                x += width(label)+3

    def rename(self, path, valid):
        value = path.stem
        error = ''
        while True:
            if self.too_small():
                return None
            self.frame('Rename workspace', '', [('Enter','Rename'), ('Ctrl+U','Clear'), ('Esc','Back')])
            shown = value
            while shown and width(shown) > self.inner-5:
                shown = shown[1:]
            self.put(self.first, self.pad, ('  '+shown+'▏').ljust(self.inner), TEXT, SELECT, limit=self.inner)
            self.put(self.detail, self.pad, error or 'Enter the name without the extension.', CORAL if error else SOFT, limit=self.inner)
            key = self.screen.get_wch()
            error = ''
            if key in ('\x1b','\x03'):
                return None
            if key in ('\n','\r',curses.KEY_ENTER):
                if valid.fullmatch(value):
                    return value
                error = 'Use a name without spaces.'
            elif key in ('\x7f','\b',curses.KEY_BACKSPACE):
                value = value[:-1]
            elif key == '\x15':
                value = ''
            elif isinstance(key, str) and key.isprintable() and len(value)<100:
                value += key

    def too_small(self, needed=0):
        h, w = self.screen.getmaxyx()
        if h >= 9 and w >= 40 and w-10 >= needed:
            return False
        self.screen.erase()
        self.screen.addnstr(0, 0, 'Enlarge window or press Esc', max(0, w-1))
        return True

    def confirm_trash(self, path):
        while True:
            small = self.too_small(width(path.name))
            if not small:
                self.frame('Move to Trash?', '', [('Y','Trash'), ('Esc','Cancel')],
                           danger=True, minimum=width(path.name))
                self.put(self.first, self.pad, path.name, TEXT, bold=True)
                self.put(self.detail, self.pad, 'Tabs and tmux sessions stay open.', SOFT)
            key = self.screen.get_wch()
            if key != curses.KEY_RESIZE:
                return not small and key in ('y','Y')
