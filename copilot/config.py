"""Environment settings and the configured chat model.

This is the only module that creates a real chat model. Every agent receives
its model from the caller so tests use the offline fake model.
"""

from __future__ import annotations

import os
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from langchain_google_genai import GoogleGenerativeAIEmbeddings
    from pinecone import Pinecone

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.rate_limiters import InMemoryRateLimiter

DEFAULT_TODAY = "2026-12-21"
DEFAULT_REQUESTS_PER_MINUTE = 6.0


def get_embeddings() -> GoogleGenerativeAIEmbeddings:
    """Create configured Gemini embeddings without making an embedding request."""
    from langchain_google_genai import GoogleGenerativeAIEmbeddings
    load_dotenv()
    key = os.getenv("GOOGLE_API_KEY", "").strip()
    if not key:
        raise RuntimeError("Missing GOOGLE_API_KEY in .env")
    try:
        dimension = int(os.getenv("EMBEDDING_DIM", "768"))
        if dimension != 768:
            raise ValueError
    except ValueError:
        raise RuntimeError("EMBEDDING_DIM must be 768 for the production index") from None
    model = os.getenv("EMBEDDING_MODEL", "gemini-embedding-001").strip()
    if not model:
        raise RuntimeError("Missing EMBEDDING_MODEL in .env")
    return GoogleGenerativeAIEmbeddings(
        model=model, google_api_key=key, output_dimensionality=dimension,
        vertexai=False,
    )


def get_vector_client() -> Pinecone:
    """Return a Pinecone 7.x control-plane client, without network calls.

    This replaces QdrantClient. No local fallback, index lookup, creation or
    rebuild happens here. This is the SDK 7.x client contract.
    """
    from pinecone import Pinecone
    load_dotenv()
    key = os.getenv("PINECONE_API_KEY", "").strip()
    if not key:
        raise RuntimeError("Missing PINECONE_API_KEY in .env; no local fallback")
    return Pinecone(api_key=key)


def check_rag() -> None:
    """Explicit real-service diagnostic; never creates an index."""
    vector = get_embeddings().embed_query("QuickBasket setup check")
    if len(vector) != 768:
        raise RuntimeError("Embedding length does not match required dimension 768")
    print(len(vector))
    client = get_vector_client()
    info = client.describe_index(os.getenv("PINECONE_INDEX", "quickbasket-help"))
    if info.dimension != 768 or info.metric != "cosine":
        raise RuntimeError("Existing index dimension or metric does not match settings")
    if not info.status["ready"]:
        raise RuntimeError("Pinecone index is not ready")
    print("Pinecone OK")


def store_today() -> str:
    """Return the store date from ``STORE_TODAY`` as text like ``2026-12-21``."""
    load_dotenv()
    return os.getenv("STORE_TODAY", DEFAULT_TODAY)


def _requests_per_minute() -> float:
    raw = os.getenv("REQUESTS_PER_MINUTE", str(DEFAULT_REQUESTS_PER_MINUTE))
    try:
        value = float(raw)
    except ValueError as exc:
        raise RuntimeError(
            "REQUESTS_PER_MINUTE must be a positive number in .env"
        ) from exc
    if value <= 0:
        raise RuntimeError("REQUESTS_PER_MINUTE must be a positive number in .env")
    return value


def get_model() -> BaseChatModel:
    """Create the chat model named in ``MODEL`` using settings from ``.env``.

    The model uses the configured per-minute rate limit and a few retries.
    Temperature is intentionally left at the provider/library default.
    """
    load_dotenv()
    api_key = os.getenv("GOOGLE_API_KEY", "").strip()
    model_name = os.getenv("MODEL", "").strip()
    if not api_key or not model_name:
        raise RuntimeError(
            "Missing GOOGLE_API_KEY or MODEL in .env. "
            "Copy .env.example to .env and fill both settings."
        )

    requests_per_minute = _requests_per_minute()
    rate_limiter = InMemoryRateLimiter(
        requests_per_second=requests_per_minute / 60.0,
        check_every_n_seconds=0.1,
        max_bucket_size=1,
    )
    model = init_chat_model(
        model_name,
        api_key=api_key,
        rate_limiter=rate_limiter,
        max_retries=3,
    )
    if not isinstance(model, BaseChatModel):
        raise RuntimeError(f"MODEL must configure a chat model, got {model!r}")
    return model


def main() -> None:
    """Make one real model call as the setup check (S5)."""
    try:
        if sys.argv[1:] == ["rag"]:
            check_rag()
            return
        model = get_model()
        reply = model.invoke("Reply with a short greeting for QuickBasket staff.")
    except RuntimeError as exc:
        print(f"Configuration error: {exc}")
        raise SystemExit(1) from None
    except Exception as exc:  # network/provider failure: keep the message short
        print(f"Model check failed: {exc}")
        raise SystemExit(1) from None

    content = reply.content
    if isinstance(content, list):
        content = "".join(
            block.get("text", "") if isinstance(block, dict) else str(block)
            for block in content
        )
    print(content)


if __name__ == "__main__":
    main()
