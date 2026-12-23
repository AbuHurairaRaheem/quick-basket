# Phase 2 setup

Pinecone replaces Qdrant with user approval. The production target is
`quickbasket-help`, 768 dimensions, cosine, AWS `us-east-1`.

The `pinecone>=7,<8` dependency deliberately selects the documented 7.x
vector API, resolved to 7.3.0 in uv.lock. Use `Pinecone(api_key=...)`,
`describe_index`, `create_index` with `ServerlessSpec`, and `Index` for
vector operations. Do not mix newer schema/document APIs into this contract.
No index is created by the configuration factory.

`get_vector_client()` returns a Pinecone 7.x control-plane client.
It validates the key is present and does not make network calls, choose a
local fallback, or create an index. This differs from the assigned Qdrant
client return type. `get_embeddings()` returns GoogleGenerativeAIEmbeddings
with the configured model and output_dimensionality=768. No task_type is set.

`python -m copilot.config rag` is an explicit real-service operation: it
checks an actual embedding length, then describes the existing index and
checks readiness, dimension and metric. It never creates an index. Obtain
user approval before running it. A missing index is a failed diagnostic,
not permission to create one. Credentials stay in the user's private .env.

Tests use deterministic 64-dimensional embeddings and an isolated vector
fake. The fake is an application double, not a claim of SDK compatibility.
Qdrant-specific hidden tests, memory_qdrant(), local-folder fallback and
the original diagnostic text are incompatible contracts unless adapted.

Official references consulted:
- https://docs.pinecone.io/reference/sdks/python/overview
- https://reference.langchain.com/python/langchain-google-genai/embeddings/GoogleGenerativeAIEmbeddings
- https://ai.google.dev/gemini-api/docs/embeddings

Personal checkpoints still pending: assignment setup manual diagnostic
(adapted for Pinecone), Wi-Fi-off test run, PR Files changed review, and
review/merge. No real embedding length or service connectivity is claimed.

Automated validation: full suite 112 passed (104 Phase 1 plus 8 setup),
using a dedicated temporary directory and no pytest cache writes. Setup
tests explicitly block socket connections and disable dotenv loading.
NumPy 2.2.6 is pinned for the deterministic embedding fake after an
incomplete 2.5.5 installation was observed. No fake was substituted and
no assertion was weakened. The factory red tests were committed before
config implementation. Real diagnostics and index creation were not run.
