"""Finds page names in plain text and turns them into links."""
import re

from .markdown import attr, escape

# shorter names give too many false links ("Ox", "Al")
MIN_NAME_LEN = 3


def normalize(name):
    return " ".join(name.split()).lower()


def page_href(page_id, heading=""):
    return f"#/{page_id}" + (f":{heading}" if heading else "")


def page_link(page, label_html, heading=""):
    return f'<a class="wiki" href="{attr(page_href(page.id, heading))}">{label_html}</a>'


class Linker:
    def __init__(self, pages, link_all=False):
        self.link_all = link_all
        self.by_name = {}
        self.warnings = []
        for page in pages:
            for name in [page.title, *page.aliases]:
                key = normalize(name)
                if len(key) < MIN_NAME_LEN:
                    continue
                other = self.by_name.get(key)
                if other is None:
                    self.by_name[key] = page
                elif other is not page:
                    self.warnings.append(
                        f'"{name}" is a name of {other.id} and {page.id}, links go to {other.id}')

        # longest names first, so "Old Bram" wins over "Bram"
        names = sorted(self.by_name, key=len, reverse=True)
        if names:
            body = "|".join(re.escape(n).replace(r"\ ", r"\s+") for n in names)
            self.regex = re.compile(rf"(?<!\w)(?:{body})(?!\w)", re.IGNORECASE)
        else:
            self.regex = None

    def for_page(self, page):
        return PageLinks(self, page)


class PageLinks:
    """Link state for one page: what was linked already and what it mentions."""

    def __init__(self, linker, page):
        self.linker = linker
        self.page = page
        self.linked = set()
        self.mentions = set()

    def text(self, raw):
        regex = self.linker.regex
        if regex is None:
            return escape(raw)
        out = []
        pos = 0
        for m in regex.finditer(raw):
            target = self.linker.by_name[normalize(m.group(0))]
            if target is self.page:
                continue
            self.mentions.add(target.id)
            if target.id in self.linked and not self.linker.link_all:
                continue
            self.linked.add(target.id)
            out.append(escape(raw[pos:m.start()]))
            out.append(page_link(target, escape(m.group(0))))
            pos = m.end()
        out.append(escape(raw[pos:]))
        return "".join(out)
