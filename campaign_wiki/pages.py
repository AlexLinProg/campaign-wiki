import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Page:
    id: str          # "npc/old-bram"
    section: str     # "npc"
    title: str
    source: str      # markdown body
    path: Path
    aliases: list = field(default_factory=list)
    tags: list = field(default_factory=list)


def slugify(text):
    text = text.strip().lower()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "-", text)
    return text.strip("-") or "page"


def title_from_name(name):
    return name.replace("-", " ").replace("_", " ").strip().capitalize()


def load_page(path, root):
    rel = path.relative_to(root)
    parts = rel.with_suffix("").parts
    section = parts[0] if len(parts) > 1 else ""
    page_id = "/".join(slugify(p) for p in parts)
    text = path.read_text(encoding="utf-8")
    return Page(
        id=page_id,
        section=section,
        title=title_from_name(path.stem),
        source=text,
        path=path,
    )


def load_campaign(root):
    root = Path(root)
    pages = []
    for path in sorted(root.rglob("*.md")):
        if any(p.startswith(".") for p in path.relative_to(root).parts):
            continue
        pages.append(load_page(path, root))
    return pages
