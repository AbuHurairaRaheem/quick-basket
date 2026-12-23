"""Offline setup contracts; provider factories must not perform service calls."""
from pathlib import Path
import socket
import pytest
from copilot import config
from tests.fakes import fake_embeddings, FakeVectorStore


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network calls are forbidden in setup tests")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(config, "load_dotenv", lambda *a, **k: False)


def test_P4_embeddings_are_repeatable_and_64_dimensional():
    embeddings = fake_embeddings()
    a, b = embeddings.embed_documents(["delivery fees", "refund policy"])
    assert len(a) == len(b) == 64
    assert a == embeddings.embed_query("delivery fees")
    assert a != b


def test_P4_vector_fake_isolated_and_checks_dimensions():
    first, second = FakeVectorStore(), FakeVectorStore()
    values = fake_embeddings().embed_query("delivery")
    metadata = {"file": "03-delivery-times-and-fees.md"}
    first.upsert("chunk-1", values, metadata)
    metadata["file"] = "changed"
    assert first.records["chunk-1"]["metadata"]["file"] != "changed"
    assert second.records == {}
    with pytest.raises(ValueError, match="dimension"):
        first.upsert("bad", [1.0], {})
    first.clear()
    assert first.records == {}


def test_P3_embedding_factory_rejects_missing_key(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setenv("EMBEDDING_MODEL", "gemini-embedding-001")
    monkeypatch.setenv("EMBEDDING_DIM", "768")
    with pytest.raises(RuntimeError, match="GOOGLE_API_KEY"):
        config.get_embeddings()


def test_P3_vector_factory_rejects_missing_key_without_local_fallback(monkeypatch):
    monkeypatch.delenv("PINECONE_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="PINECONE_API_KEY"):
        config.get_vector_client()


def test_P2_template_retains_phase1_and_pinecone_targets():
    path = Path(__file__).resolve().parents[1] / ".env.example"
    settings = dict(line.split("=", 1) for line in path.read_text().splitlines()
                    if line and not line.startswith("#") and "=" in line)
    assert {"GOOGLE_API_KEY", "MODEL", "STORE_TODAY", "REQUESTS_PER_MINUTE"} <= settings.keys()
    assert settings["PINECONE_API_KEY"] == ""
    assert settings["PINECONE_INDEX"] == "quickbasket-help"
    assert settings["EMBEDDING_DIM"] == "768"
    assert settings["PINECONE_METRIC"] == "cosine"
    assert settings["PINECONE_CLOUD"] == "aws"
    assert settings["PINECONE_REGION"] == "us-east-1"
    assert not any(key.startswith("QDRANT_") for key in settings)


def test_P3_embedding_factory_uses_settings_without_network(monkeypatch):
    from langchain_google_genai import GoogleGenerativeAIEmbeddings
    monkeypatch.setenv("GOOGLE_API_KEY", "offline-test-only")
    monkeypatch.setenv("EMBEDDING_MODEL", "gemini-embedding-001")
    monkeypatch.setenv("EMBEDDING_DIM", "768")
    model = config.get_embeddings()
    assert isinstance(model, GoogleGenerativeAIEmbeddings)
    assert model.output_dimensionality == 768
    assert "gemini-embedding-001" in model.model


def test_P3_embedding_dimension_invalid(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "offline-test-only")
    monkeypatch.setenv("EMBEDDING_DIM", "0")
    with pytest.raises(RuntimeError, match="EMBEDDING_DIM"):
        config.get_embeddings()


def test_P3_pinecone_factory_returns_client_without_network(monkeypatch):
    from pinecone import Pinecone
    monkeypatch.setenv("PINECONE_API_KEY", "offline-test-only")
    client = config.get_vector_client()
    assert isinstance(client, Pinecone)
    client.close()
