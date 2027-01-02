"""Feature 4: heading-aware help-center knowledge base."""

from __future__ import annotations

import hashlib
import math
import os
import re
import time
from pathlib import Path
from typing import Any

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



# The assignment's logical collection name is retained; the approved Pinecone
# adaptation scopes all records to a dedicated help-data namespace.
_DEFAULT_COLLECTION = "quickbasket_help"
_HELP_NAMESPACE = "quickbasket-help-corpus"
_PRODUCTION_INDEX = "quickbasket-help"
_PRODUCTION_DIMENSION = 768


def _namespace(collection: str) -> str:
    """Map a logical collection to a safely bounded help namespace."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", collection):
        raise ValueError("Invalid help collection name")
    if collection == _DEFAULT_COLLECTION:
        return _HELP_NAMESPACE
    return f"{_HELP_NAMESPACE}-{collection}"


def _validate_vectors(records: list[dict[str, Any]], dimension: int) -> None:
    """Reject incomplete, non-finite, zero, or mismatched vectors before a reset."""
    if not records:
        raise ValueError("No help records to index")
    for record in records:
        vector = record["values"]
        if len(vector) != dimension:
            raise ValueError("Vector dimension mismatch")
        if not all(math.isfinite(v) for v in vector) or not any(vector):
            raise ValueError("Invalid help vector")


class PineconeHelpStore:
    """Small v7 external-vector adapter; never creates or deletes an index."""

    def __init__(self, client: Any, index_name: str = _PRODUCTION_INDEX) -> None:
        self.client = client
        self.index_name = index_name
        self._data_index: Any = None

    def _index(self) -> Any:
        if self._data_index is None:
            details = self.client.describe_index(self.index_name)
            if details.dimension != _PRODUCTION_DIMENSION or details.metric != "cosine":
                raise ValueError("Pinecone index dimension or metric mismatch")
            if not details.status["ready"]:
                raise RuntimeError("Pinecone index is not ready")
            self._data_index = self.client.Index(host=details.host)
        return self._data_index

    @staticmethod
    def _check_namespace(namespace: str) -> None:
        if not re.fullmatch(r"quickbasket-help-corpus(?:-[A-Za-z0-9_-]{1,64})?", namespace):
            raise ValueError("Refusing access outside the help namespace")

    def _count(self, namespace: str) -> int:
        stats = self._index().describe_index_stats()
        if stats.dimension != _PRODUCTION_DIMENSION:
            raise ValueError("Pinecone data index dimension mismatch")
        row = stats.namespaces.get(namespace)
        return int(row.vector_count) if row is not None else 0

    def _await_count(self, namespace: str, expected: int) -> None:
        deadline = time.monotonic() + 60
        while self._count(namespace) != expected:
            if time.monotonic() >= deadline:
                raise RuntimeError("Help namespace count not confirmed; retry after checking index")
            time.sleep(1)

    def replace_records(self, namespace: str, records: list[dict[str, Any]]) -> None:
        """Replace only the approved help namespace and verify the final count (K5)."""
        self._check_namespace(namespace)
        _validate_vectors(records, _PRODUCTION_DIMENSION)
        ids = {record["id"] for record in records}
        if len(ids) != len(records):
            raise ValueError("Duplicate help vector IDs")
        index = self._index()
        if self._count(namespace) > 0:
            index.delete(delete_all=True, namespace=namespace)
            self._await_count(namespace, 0)
        response = index.upsert(vectors=records, namespace=namespace)
        if response.upserted_count != len(records):
            raise RuntimeError("Help index upsert incomplete")
        self._await_count(namespace, len(records))

    def query_records(self, namespace: str, vector: list[float], top_k: int) -> list[dict[str, Any]]:
        self._check_namespace(namespace)
        if len(vector) != _PRODUCTION_DIMENSION:
            raise ValueError("Query vector dimension mismatch")
        response = self._index().query(vector=vector, top_k=top_k,
                                       namespace=namespace, include_metadata=True)
        return [{"score": float(match.score), "metadata": dict(match.metadata or {})}
                for match in response.matches]


def _backend(client: Any) -> Any:
    """Accept the injected application double or adapt the existing Pinecone factory."""
    if callable(getattr(client, "replace_records", None)) and callable(getattr(client, "query_records", None)):
        return client
    return PineconeHelpStore(client, index_name=os.getenv("PINECONE_INDEX", _PRODUCTION_INDEX))


def build_index(client: Any, embeddings: Any,
                collection: str = _DEFAULT_COLLECTION,
                folder: str | Path = "data/help") -> dict[str, int]:
    """Prevalidate corpus and vectors before a scoped replacement (K3-K5)."""
    namespace = _namespace(collection)
    pages = load_help_pages(folder)
    if not pages:
        raise ValueError("No help pages to index")
    chunks = split_pages(pages)
    if not chunks:
        raise ValueError("No help chunks to index")

    vectors = embeddings.embed_documents([chunk.page_content for chunk in chunks])
    if len(vectors) != len(chunks):
        raise ValueError("Embedding and help chunk counts differ")
    records: list[dict[str, Any]] = []
    ordinals: dict[tuple[str, str], int] = {}
    for chunk, vector in zip(chunks, vectors, strict=True):
        key = (chunk.metadata["file"], chunk.metadata["heading"])
        ordinals[key] = ordinals.get(key, 0) + 1
        record_id = hashlib.sha256(f"{key[0]}\0{key[1]}\0{ordinals[key]}".encode("utf-8")).hexdigest()
        records.append({
            "id": record_id,
            "values": list(vector),
            "metadata": {**chunk.metadata, "text": chunk.page_content},
        })
    _validate_vectors(records, len(records[0]["values"]))
    _backend(client).replace_records(namespace, records)
    return {"pages": len(pages), "chunks": len(chunks)}



class HelpSearch:
    """Retrieve the best three help chunks with a configured relevance floor."""

    def __init__(self, client: Any, embeddings: Any,
                 collection: str = _DEFAULT_COLLECTION, min_score: float = 0.6) -> None:
        if not math.isfinite(min_score) or not -1 <= min_score <= 1:
            raise ValueError("Invalid help score cutoff")
        self.backend = _backend(client)
        self.embeddings = embeddings
        self.namespace = _namespace(collection)
        self.min_score = min_score

    def search(self, query: str) -> dict[str, Any]:
        """Return only the documented result fields; do not leak service errors (K6–K8)."""
        if not query.strip():
            return {"found": False, "results": [], "error": None}
        try:
            vector = list(self.embeddings.embed_query(query))
            if not vector or not all(math.isfinite(v) for v in vector) or not any(vector):
                raise ValueError("Invalid help query vector")
            matches = self.backend.query_records(self.namespace, vector, 3)
            ranked = sorted(matches, key=lambda item: float(item["score"]), reverse=True)[:3]
            if not ranked or float(ranked[0]["score"]) < self.min_score:
                return {"found": False, "results": [], "error": None}
            results = []
            for match in ranked:
                metadata = match["metadata"]
                score = float(match["score"])
                if not math.isfinite(score):
                    raise ValueError("Invalid help result score")
                results.append({
                    "text": metadata["text"],
                    "source": metadata["source"],
                    "file": metadata["file"],
                    "score": score,
                })
            return {"found": True, "results": results, "error": None}
        except Exception:
            # Provider exception strings may include URLs, tokens or request data.
            return {"found": False, "results": [],
                    "error": "Help center is unavailable. Please try again later."}

