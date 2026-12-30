"""Small Markdown to HTML converter.

Covers what people usually write in campaign notes, not the whole CommonMark spec.
Raw HTML in notes is escaped.
"""
import html
import re

from .pages import slugify

_HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)(?:\s+#+)?\s*$")
_HR = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")

_INLINE = re.compile(r"""
    \\(?P<esc>[\\`*_{}\[\]()#+\-.!|~>])
  | (?P<tick>`+)(?P<code>.+?)(?P=tick)
  | (?P<sm>\*\*|__)(?=\S)(?P<strong>.+?)(?<=\S)(?P=sm)
  | \*(?=\S)(?P<em>.+?)(?<=\S)\*
  | (?<!\w)_(?=\S)(?P<em2>.+?)(?<=\S)_(?!\w)
  | ~~(?=\S)(?P<del>.+?)(?<=\S)~~
  | (?P<br>[ ]{2,}\n|\\\n)
""", re.X | re.S)


def escape(text):
    return html.escape(text, quote=False)


def attr(text):
    return html.escape(text, quote=True)


class Renderer:
    def __init__(self):
        self.headings = []
        self._ids = set()

    def render(self, text):
        self.headings = []
        self._ids = set()
        return "\n".join(self._blocks(text.split("\n")))

    # blocks

    def _blocks(self, lines):
        out = []
        para = []

        def flush():
            if para:
                out.append("<p>" + self.inline("\n".join(para).strip()) + "</p>")
                para.clear()

        i = 0
        while i < len(lines):
            line = lines[i]
            if not line.strip():
                flush()
                i += 1
                continue
            m = _HEADING.match(line)
            if m:
                flush()
                out.append(self._heading(len(m.group(1)), m.group(2)))
                i += 1
                continue
            if _HR.match(line):
                flush()
                out.append("<hr>")
                i += 1
                continue
            para.append(line)
            i += 1
        flush()
        return out

    def _heading(self, level, text):
        base = slugify(text)
        hid = base
        n = 2
        while hid in self._ids:
            hid = f"{base}-{n}"
            n += 1
        self._ids.add(hid)
        self.headings.append({"level": level, "id": hid, "text": text})
        return f'<h{level} id="{hid}">{self.inline(text)}</h{level}>'

    # inline

    def inline(self, text):
        out = []
        pos = 0
        for m in _INLINE.finditer(text):
            if m.start() > pos:
                out.append(escape(text[pos:m.start()]))
            out.append(self._token(m))
            pos = m.end()
        out.append(escape(text[pos:]))
        return "".join(out)

    def _token(self, m):
        g = m.groupdict()
        if g["esc"] is not None:
            return escape(g["esc"])
        if g["code"] is not None:
            return "<code>" + escape(g["code"].strip()) + "</code>"
        if g["strong"] is not None:
            return "<strong>" + self.inline(g["strong"]) + "</strong>"
        if g["em"] is not None or g["em2"] is not None:
            return "<em>" + self.inline(g["em"] or g["em2"]) + "</em>"
        if g["del"] is not None:
            return "<del>" + self.inline(g["del"]) + "</del>"
        if g["br"] is not None:
            return "<br>\n"
        return escape(m.group(0))


def render(text):
    return Renderer().render(text)
