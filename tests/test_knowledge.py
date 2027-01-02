"""Feature 4 acceptance tests. All embeddings and vector operations are offline."""
from __future__ import annotations

import importlib
import socket
from pathlib import Path
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document

from tests.fakes import FakeVectorStore, fake_embeddings

HELP = Path(__file__).resolve().parents[1] / "data" / "help"
NAMESPACE = "quickbasket-help-corpus"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network use forbidden in Feature 4 unit tests")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)


@pytest.fixture
def knowledge():
    # Import inside the test fixture so tests remain collectable before code.
    return importlib.import_module("copilot.knowledge")


def test_K1_load_only_help_pages(knowledge):
    pages = knowledge.load_help_pages(HELP)
    assert len(pages) == 20
    assert {p.metadata["file"] for p in pages} == {p.name for p in HELP.glob("*.md")}
    assert all(isinstance(p, Document) and p.metadata["title"] for p in pages)
    assert not any(p.metadata["file"] == "policies.md" for p in pages)


def test_K2_heading_metadata(knowledge):
    chunks = knowledge.split_pages(knowledge.load_help_pages(HELP))
    fee = next(c for c in chunks if c.metadata["source"] == "Delivery times and fees › Delivery fee")
    assert fee.metadata == {
        "file": "03-delivery-times-and-fees.md", "title": "Delivery times and fees",
        "heading": "Delivery fee", "source": "Delivery times and fees › Delivery fee",
    }
    assert "Rs 150" in fee.page_content and "Rs 5,000" in fee.page_content
    assert all(0 < len(c.page_content) <= 800 for c in chunks)


@pytest.mark.parametrize("length", [799, 800, 801])
def test_K2_boundary_799_800_801(knowledge, length):
    text = "".join(str(i % 10) for i in range(length))
    page = Document(page_content="# Delivery times and fees\n\n## Delivery fee\n" + text,
                    metadata={"file": "03-delivery-times-and-fees.md", "title": "Delivery times and fees"})
    chunks = knowledge.split_pages([page])
    assert all(0 < len(c.page_content) <= 800 for c in chunks)
    assert chunks[0].page_content == text[:min(length, 800)]
    if length <= 800:
        assert len(chunks) == 1
    else:
        assert len(chunks) == 2
        assert chunks[1].page_content == text[-len(chunks[1].page_content):]
        assert len(chunks[0].page_content) + len(chunks[1].page_content) > length
    assert all(c.metadata["heading"] == "Delivery fee" for c in chunks)


class EmbeddingSpy:
    def __init__(self):
        self.base = fake_embeddings()
        self.docs = []
        self.queries = []

    def embed_documents(self, texts):
        self.docs.extend(texts)
        return self.base.embed_documents(texts)

    def embed_query(self, query):
        self.queries.append(query)
        return self.base.embed_query(query)


def test_K3_same_embedding_model(knowledge):
    emb, fake = EmbeddingSpy(), FakeVectorStore()
    chunks = knowledge.split_pages(knowledge.load_help_pages(HELP))
    fee = next(c for c in chunks if c.metadata["heading"] == "Delivery fee")
    knowledge.build_index(fake, emb, folder=HELP)
    result = knowledge.HelpSearch(fake, emb).search(fee.page_content)
    assert fee.page_content in emb.docs
    assert emb.queries == [fee.page_content]
    assert result["found"] is True
    assert result["results"][0]["file"] == "03-delivery-times-and-fees.md"
    assert result["results"][0]["score"] == pytest.approx(1.0)


def test_K4_configured_vector_index(knowledge):
    fake = FakeVectorStore()
    stats = knowledge.build_index(fake, fake_embeddings(), folder=HELP)
    chunks = knowledge.split_pages(knowledge.load_help_pages(HELP))
    assert stats == {"pages": 20, "chunks": len(chunks)}
    stored = fake.namespaces[NAMESPACE]
    assert len(stored) == len(chunks)
    assert all(len(row["values"]) == 64 for row in stored.values())
    assert {r["metadata"]["file"] for r in stored.values()} == {c.metadata["file"] for c in chunks}
    assert all({"text", "file", "title", "heading", "source"} <= r["metadata"].keys() for r in stored.values())


def record(record_id, dimension=64):
    return {"id": record_id, "values": [1.0] * dimension,
            "metadata": {"text": "Delivery fee", "file": "03-delivery-times-and-fees.md",
                         "title": "Delivery times and fees", "heading": "Delivery fee",
                         "source": "Delivery times and fees › Delivery fee"}}


def test_K5_rebuild_idempotent(knowledge):
    fake = FakeVectorStore()
    fake.replace_records(NAMESPACE, [record("stale")])
    first = knowledge.build_index(fake, fake_embeddings(), folder=HELP)
    ids = set(fake.namespaces[NAMESPACE])
    second = knowledge.build_index(fake, fake_embeddings(), folder=HELP)
    assert first == second
    assert ids == set(fake.namespaces[NAMESPACE])
    assert "stale" not in ids and len(ids) == first["chunks"]


def test_K5_scope_rebuild(knowledge):
    fake = FakeVectorStore()
    fake.replace_records("other-namespace", [record("untouched")])
    knowledge.build_index(fake, fake_embeddings(), folder=HELP)
    assert list(fake.namespaces["other-namespace"]) == ["untouched"]


class MockIndex:
    def __init__(self):
        self.namespaces = {NAMESPACE: {"stale": record("stale", 768)},
                           "other": {"preserve": record("preserve", 768)}}
        self.deleted = []
        self.queries = []

    def describe_index_stats(self):
        return SimpleNamespace(dimension=768, namespaces={
            n: SimpleNamespace(vector_count=len(rows)) for n, rows in self.namespaces.items()})

    def delete(self, *, delete_all, namespace):
        assert delete_all is True
        self.deleted.append(namespace)
        self.namespaces[namespace] = {}

    def upsert(self, *, vectors, namespace):
        self.namespaces.setdefault(namespace, {}).update({r["id"]: r for r in vectors})
        return SimpleNamespace(upserted_count=len(vectors))

    def query(self, *, vector, top_k, namespace, include_metadata):
        self.queries.append((namespace, top_k, include_metadata))
        return SimpleNamespace(matches=[
            SimpleNamespace(score=.9, metadata=r["metadata"])
            for r in self.namespaces[namespace].values()])


class MockControl:
    def __init__(self):
        self.index = MockIndex()
        self.targets = []

    def describe_index(self, name):
        self.targets.append(name)
        return SimpleNamespace(dimension=768, metric="cosine", status={"ready": True},
                               host="example.invalid")

    def Index(self, *, host):
        assert host == "example.invalid"
        return self.index


def test_K5_adapter_scoped_replace_and_query(knowledge):
    control = MockControl()
    adapter = knowledge.PineconeHelpStore(control, index_name="quickbasket-help")
    adapter.replace_records(NAMESPACE, [record("new", 768)])
    assert control.targets == ["quickbasket-help"]
    assert control.index.deleted == [NAMESPACE]
    assert set(control.index.namespaces[NAMESPACE]) == {"new"}
    assert set(control.index.namespaces["other"]) == {"preserve"}
    result = adapter.query_records(NAMESPACE, [1.0]*768, 3)
    assert result[0]["score"] == .9
    assert result[0]["metadata"]["file"] == "03-delivery-times-and-fees.md"
    assert control.index.queries == [(NAMESPACE, 3, True)]


def test_K5_empty_corpus_preserves_records(knowledge, tmp_path):
    fake = FakeVectorStore()
    fake.replace_records(NAMESPACE, [record("existing")])
    with pytest.raises(ValueError, match="help"):
        knowledge.build_index(fake, fake_embeddings(), folder=tmp_path)
    assert set(fake.namespaces[NAMESPACE]) == {"existing"}


def test_K4_dimension_mismatch_prevents_reset(knowledge):
    control = MockControl()
    adapter = knowledge.PineconeHelpStore(control, index_name="quickbasket-help")
    with pytest.raises(ValueError, match="dimension"):
        adapter.replace_records(NAMESPACE, [record("wrong", 64)])
    assert control.index.deleted == []
    assert set(control.index.namespaces[NAMESPACE]) == {"stale"}


class RankedFake:
    def __init__(self, scores):
        self.scores = scores

    def replace_records(self, namespace, records):
        raise AssertionError("Search cannot modify the backend")

    def query_records(self, namespace, vector, top_k):
        assert namespace == NAMESPACE and top_k == 3
        # Deliberately unsorted/oversized to ensure the service contract.
        return [{"score": score, "metadata": record(str(i))["metadata"]}
                for i, score in enumerate(self.scores)]


def test_K6_top3_with_source_score(knowledge):
    result = knowledge.HelpSearch(RankedFake([.65, .95, .70, .82]), fake_embeddings()).search("delivery")
    assert result["found"] and result["error"] is None
    assert [r["score"] for r in result["results"]] == [.95, .82, .70]
    assert all(set(r) == {"text", "source", "file", "score"} for r in result["results"])


@pytest.mark.parametrize("score,found", [(.59, False), (.60, True), (.61, True)])
def test_K7_cutoff_boundary(knowledge, score, found):
    result = knowledge.HelpSearch(RankedFake([score]), fake_embeddings()).search("delivery")
    assert result["found"] is found and result["error"] is None
    assert bool(result["results"]) is found


def test_K8_service_failure(knowledge):
    class Broken(RankedFake):
        def query_records(self, *args, **kwargs):
            raise RuntimeError("secret-provider-token-do-not-display")
    result = knowledge.HelpSearch(Broken([]), fake_embeddings()).search("delivery")
    assert result["found"] is False and result["results"] == []
    assert isinstance(result["error"], str) and result["error"]
    assert "secret-provider-token" not in result["error"]


def test_K5_cli_rebuild_success(knowledge, monkeypatch, capsys):
    from copilot import cli, config
    fake, emb = FakeVectorStore(), fake_embeddings()
    monkeypatch.setattr(config, "get_vector_client", lambda: fake)
    monkeypatch.setattr(config, "get_embeddings", lambda: emb)
    monkeypatch.setattr(knowledge, "build_index", lambda *args, **kwargs: {"pages": 20, "chunks": 42})
    assert cli.main(["rebuild-index"]) == 0
    output = capsys.readouterr().out.lower()
    assert "20" in output and "42" in output and "pages" in output and "chunks" in output


def test_K5_cli_error_redacted(knowledge, monkeypatch, capsys):
    from copilot import cli, config
    def broken():
        raise RuntimeError("secret-provider-token-do-not-display")
    monkeypatch.setattr(config, "get_vector_client", broken)
    monkeypatch.setattr(config, "get_embeddings", fake_embeddings)
    assert cli.main(["rebuild-index"]) != 0
    captured = capsys.readouterr()
    assert "secret-provider-token" not in captured.out + captured.err
    assert "failed" in (captured.out + captured.err).lower()

