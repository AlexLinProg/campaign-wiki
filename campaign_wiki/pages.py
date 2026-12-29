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
    words = name.replace("-", " ").replace("_", " ").split()
    return " ".join(w[:1].upper() + w[1:] for w in words)


def _split_list(value):
    value = value.strip()
    if value.startswith("[") and value.endswith("]"):
        value = value[1:-1]
    items = [v.strip().strip("\"'") for v in value.split(",")]
    return [v for v in items if v]


def parse_front_matter(text):
    """Simple "key: value" header between two --- lines. Not full yaml."""
    meta = {}
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return meta, text
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            body = "\n".join(lines[i + 1:])
            return meta, body
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip().lower()] = value.strip()
    # no closing line, so it was not a header
    return {}, text


def first_heading(text):
    m = re.search(r"^#\s+(.+?)\s*#*\s*$", text, re.M)
    return m.group(1) if m else None


def load_page(path, root):
    rel = path.relative_to(root)
    parts = rel.with_suffix("").parts
    section = parts[0] if len(parts) > 1 else ""
    page_id = "/".join(slugify(p) for p in parts)
    text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    meta, body = parse_front_matter(text)
    title = meta.get("title") or first_heading(body) or title_from_name(path.stem)
    return Page(
        id=page_id,
        section=section,
        title=title.strip("\"'"),
        source=body,
        path=path,
        aliases=_split_list(meta.get("aliases", "")),
        tags=[t.lstrip("#") for t in _split_list(meta.get("tags", ""))],
    )


def load_campaign(root):
    root = Path(root)
    pages = []
    for path in sorted(root.rglob("*.md")):
        if any(p.startswith(".") for p in path.relative_to(root).parts):
            continue
        pages.append(load_page(path, root))
    return pages
