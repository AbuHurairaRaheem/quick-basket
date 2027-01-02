"""Feature 4: heading-aware help-center knowledge base."""

from __future__ import annotations

import re
from pathlib import Path

from langchain_core.documents import Document


_TITLE = re.compile(r"^#\s+(.+?)\s*$", re.MULTILINE)
_HEADING = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)


def load_help_pages(folder: str | Path = "data/help") -> list[Document]:
    """Read only Markdown help pages, in stable filename order (K1)."""
    root = Path(folder)
    if not root.is_dir():
        raise ValueError("Help folder does not exist")
    pages = []
    for path in sorted(root.glob("*.md")):
        text = path.read_text(encoding="utf-8-sig")
        title = _TITLE.search(text)
        if title is None:
            raise ValueError(f"Help page has no title: {path.name}")
        pages.append(Document(page_content=text, metadata={
            "file": path.name,
            "title": title.group(1).strip(),
        }))
    return pages


def split_pages(pages: list[Document], max_chars: int = 800) -> list[Document]:
    """Keep headings and split long sections into overlapping character windows (K2)."""
    if not 1 <= max_chars <= 800:
        raise ValueError("Chunk length must be between 1 and 800")
    overlap = min(50, max_chars // 4)
    chunks = []
    for page in pages:
        title = page.metadata["title"]
        file = page.metadata["file"]
        headings = list(_HEADING.finditer(page.page_content))
        if not headings:
            raise ValueError(f"Help page has no section headings: {file}")

        sections = []
        title_match = _TITLE.search(page.page_content)
        start = title_match.end() if title_match else 0
        preamble = page.page_content[start:headings[0].start()].strip()
        if preamble:
            sections.append((title, preamble))
        for index, heading in enumerate(headings):
            end = headings[index + 1].start() if index + 1 < len(headings) else len(page.page_content)
            body = page.page_content[heading.end():end].strip()
            if body:
                sections.append((heading.group(1).strip(), body))

        for heading, body in sections:
            offset = 0
            while offset < len(body):
                end = min(offset + max_chars, len(body))
                chunks.append(Document(page_content=body[offset:end], metadata={
                    "file": file,
                    "title": title,
                    "heading": heading,
                    "source": f"{title} › {heading}",
                }))
                if end == len(body):
                    break
                offset = end - overlap
    return chunks

