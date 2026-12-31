"""Small Markdown to HTML converter.

Covers what people usually write in campaign notes, not the whole CommonMark spec.
Raw HTML in notes is escaped.
"""
import html
import re

from .pages import slugify

_HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)(?:\s+#+)?\s*$")
_HR = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")
_LIST_ITEM = re.compile(r"^(\s*)([-*+]|\d{1,9}[.)])(?:\s+(.*)|$)")
_TASK = re.compile(r"^\[([ xX])\]\s+")
_FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})\s*([\w+#.-]*)")
_QUOTE = re.compile(r"^\s{0,3}>\s?(.*)$")
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")

_INLINE = re.compile(r"""
    \\(?P<esc>[\\`*_{}\[\]()#+\-.!|~>])
  | (?P<tick>`+)(?P<code>.+?)(?P=tick)
  | \[\[(?P<wiki>[^\[\]\n]+?)\]\]
  | !\[(?P<alt>[^\]]*)\]\((?P<src>[^)\s]+)(?:\s+"[^"]*")?\)
  | \[(?P<label>[^\]]+)\]\((?P<href>[^)\s]+)(?:\s+"(?P<ltitle>[^"]*)")?\)
  | <(?P<auto>https?://[^\s>]+)>
  | (?P<url>https?://[^\s<>()]*[^\s<>().,;:!?'"*_])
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
    """text_hook gets plain text pieces (not code, not link labels, not headings)
    and returns html. The wiki uses it to put auto links in."""

    def __init__(self, text_hook=None, wiki_hook=None):
        self.text_hook = text_hook or escape
        # [[Target|label]] -> wiki_hook(target, label)
        self.wiki_hook = wiki_hook or (lambda target, label: escape(label or target))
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
            m = _FENCE.match(line)
            if m:
                flush()
                i = self._fenced(lines, i, m, out)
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
            if ("|" in line and i + 1 < len(lines)
                    and "-" in lines[i + 1] and _TABLE_SEP.match(lines[i + 1])):
                flush()
                i = self._table(lines, i, out)
                continue
            if _QUOTE.match(line):
                flush()
                i = self._quote(lines, i, out)
                continue
            if _LIST_ITEM.match(line):
                flush()
                i = self._list(lines, i, out)
                continue
            para.append(line)
            i += 1
        flush()
        return out

    def _fenced(self, lines, i, m, out):
        fence = m.group(1)
        lang = m.group(2)
        body = []
        i += 1
        while i < len(lines) and not lines[i].strip().startswith(fence):
            body.append(lines[i])
            i += 1
        cls = f' class="lang-{attr(lang)}"' if lang else ""
        out.append(f"<pre><code{cls}>{escape(chr(10).join(body))}</code></pre>")
        return i + 1

    def _table(self, lines, i, out):
        head = split_row(lines[i])
        aligns = []
        for cell in split_row(lines[i + 1]):
            left, right = cell.startswith(":"), cell.endswith(":")
            aligns.append("center" if left and right else "right" if right else "left" if left else "")
        i += 2
        rows = []
        while i < len(lines) and "|" in lines[i] and lines[i].strip():
            rows.append(split_row(lines[i]))
            i += 1

        def cells(row, tag):
            parts = []
            for n in range(len(head)):
                text = row[n] if n < len(row) else ""
                align = aligns[n] if n < len(aligns) else ""
                style = f' style="text-align:{align}"' if align else ""
                parts.append(f"<{tag}{style}>{self.inline(text)}</{tag}>")
            return "<tr>" + "".join(parts) + "</tr>"

        html_rows = [cells(head, "th")]
        body = [cells(r, "td") for r in rows]
        table = "<table>\n<thead>" + html_rows[0] + "</thead>\n"
        if body:
            table += "<tbody>\n" + "\n".join(body) + "\n</tbody>\n"
        out.append(table + "</table>")
        return i

    def _quote(self, lines, i, out):
        body = []
        while i < len(lines):
            m = _QUOTE.match(lines[i])
            if m:
                body.append(m.group(1))
            elif lines[i].strip() and body and body[-1].strip() and not self._starts_block(lines[i]):
                body.append(lines[i])
            else:
                break
            i += 1
        out.append("<blockquote>\n" + "\n".join(self._blocks(body)) + "\n</blockquote>")
        return i

    def _list(self, lines, i, out):
        first = _LIST_ITEM.match(lines[i])
        base = _indent(first.group(1))
        ordered = first.group(2)[0].isdigit()
        items = []  # (lines, content indent)
        loose = False

        def same_level(m):
            return bool(m and _indent(m.group(1)) == base
                        and m.group(2)[0].isdigit() == ordered)

        while i < len(lines):
            line = lines[i]
            m = _LIST_ITEM.match(line)
            if same_level(m):
                width = base + len(m.group(2)) + 1
                items.append(([m.group(3) or ""], width))
                i += 1
                continue
            if not line.strip():
                j = i + 1
                while j < len(lines) and not lines[j].strip():
                    j += 1
                if j >= len(lines):
                    break
                if same_level(_LIST_ITEM.match(lines[j])):
                    loose = True
                elif _indent(lines[j]) > base:
                    items[-1][0].extend([""] * (j - i))
                else:
                    break
                i = j
                continue
            ind = _indent(line)
            if ind > base:
                items[-1][0].append(line.expandtabs(4)[min(ind, items[-1][1]):])
                i += 1
                continue
            if not m and items[-1][0][-1].strip() and not self._starts_block(line):
                # lazy continuation of the item text
                items[-1][0].append(line.strip())
                i += 1
                continue
            break

        tag = "ol" if ordered else "ul"
        start = ""
        if ordered:
            num = int(first.group(2)[:-1])
            if num != 1:
                start = f' start="{num}"'
        parts = [f"<{tag}{start}>"]
        for body, _ in items:
            task = _TASK.match(body[0])
            if task:
                body = [body[0][task.end():]] + body[1:]
            blocks = self._blocks(body)
            if not loose and "" not in body:
                blocks = [_unwrap_p(b) for b in blocks]
            inner = "\n".join(blocks)
            if task:
                checked = " checked" if task.group(1) != " " else ""
                inner = f'<input type="checkbox" disabled{checked}> ' + inner
                parts.append(f'<li class="task">{inner}</li>')
            else:
                parts.append(f"<li>{inner}</li>")
        parts.append(f"</{tag}>")
        out.append("\n".join(parts))
        return i

    def _starts_block(self, line):
        return bool(_HEADING.match(line) or _HR.match(line) or _LIST_ITEM.match(line)
                    or _FENCE.match(line) or _QUOTE.match(line))

    def _heading(self, level, text):
        base = slugify(text)
        hid = base
        n = 2
        while hid in self._ids:
            hid = f"{base}-{n}"
            n += 1
        self._ids.add(hid)
        self.headings.append({"level": level, "id": hid, "text": re.sub(r"[*_`~]", "", text)})
        return f'<h{level} id="{hid}">{self.inline(text, links=False)}</h{level}>'

    # inline

    def inline(self, text, links=True):
        hook = self.text_hook if links else escape
        out = []
        pos = 0
        for m in _INLINE.finditer(text):
            if m.start() > pos:
                out.append(hook(text[pos:m.start()]))
            out.append(self._token(m, links))
            pos = m.end()
        out.append(hook(text[pos:]))
        return "".join(out)

    def _token(self, m, links):
        g = m.groupdict()
        if g["esc"] is not None:
            return escape(g["esc"])
        if g["code"] is not None:
            return "<code>" + escape(g["code"].strip()) + "</code>"
        if g["wiki"] is not None:
            target, _, label = g["wiki"].partition("|")
            return self.wiki_hook(target.strip(), label.strip() or None)
        if g["src"] is not None:
            return f'<img src="{attr(safe_url(g["src"]))}" alt="{attr(g["alt"])}">'
        if g["href"] is not None:
            # no auto links inside a link
            label = self.inline(g["label"], links=False)
            title = f' title="{attr(g["ltitle"])}"' if g["ltitle"] else ""
            return self._link(g["href"], label, title)
        if g["auto"] is not None or g["url"] is not None:
            url = g["auto"] or g["url"]
            return self._link(url, escape(url))
        if g["strong"] is not None:
            return "<strong>" + self.inline(g["strong"], links) + "</strong>"
        if g["em"] is not None or g["em2"] is not None:
            return "<em>" + self.inline(g["em"] or g["em2"], links) + "</em>"
        if g["del"] is not None:
            return "<del>" + self.inline(g["del"], links) + "</del>"
        if g["br"] is not None:
            return "<br>\n"
        return escape(m.group(0))

    def _link(self, href, label, extra=""):
        href = safe_url(href)
        if re.match(r"https?://", href):
            extra += ' target="_blank" rel="noopener"'
        return f'<a href="{attr(href)}"{extra}>{label}</a>'


def safe_url(url):
    # no javascript: and friends, only normal links and relative paths
    m = re.match(r"^([a-zA-Z][\w+.-]*):", url)
    if m and m.group(1).lower() not in ("http", "https", "mailto"):
        return "#"
    return url


def split_row(line):
    """Split a table row by |, but not inside `code`, [[links]] or after a backslash."""
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    cells, buf = [], []
    in_code = False
    i = 0
    while i < len(line):
        ch = line[i]
        if ch == "[" and line.startswith("[[", i) and not in_code:
            # keep [[Page|label]] in one cell
            end = line.find("]]", i)
            if end != -1:
                buf.append(line[i:end + 2])
                i = end + 2
                continue
        if ch == "\\" and i + 1 < len(line) and line[i + 1] == "|":
            buf.append("|")
            i += 2
            continue
        if ch == "`":
            in_code = not in_code
        if ch == "|" and not in_code:
            cells.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
        i += 1
    cells.append("".join(buf).strip())
    return cells


def _indent(text):
    text = text.expandtabs(4)
    return len(text) - len(text.lstrip(" "))


def _unwrap_p(block):
    if block.startswith("<p>") and block.endswith("</p>"):
        return block[3:-4]
    return block


def render(text):
    return Renderer().render(text)
