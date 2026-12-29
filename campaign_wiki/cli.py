import argparse
import sys
from pathlib import Path

from .pages import load_campaign


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="campaign_wiki",
        description="Build one HTML wiki from a folder of Markdown notes.",
    )
    parser.add_argument("folder", help="campaign folder with .md files")
    args = parser.parse_args(argv)

    root = Path(args.folder)
    if not root.is_dir():
        print(f"error: {root} is not a folder", file=sys.stderr)
        return 1

    for page in load_campaign(root):
        print(f"{page.id:40} {page.title}")
    return 0
