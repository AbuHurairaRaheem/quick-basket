# Plan: Help center knowledge base

- Spec: specs/04-knowledge-base/spec.md
- Status: Planned (owner approved draft in chat; personal check owner-reported)

## 1. Approach
Use the installed LangChain Document and existing deterministic 64-d fake. Read only Markdown files in the configured help directory, keep titles/heading metadata, and use deterministic character windows with small overlap for long sections. Use the same injected embeddings for indexing and searching. Keep the required public signatures independent of the SDK. In production adapt the existing Pinecone control-plane factory to its data-plane Index; map the default logical collection to the dedicated help namespace. Before clearing, validate a nonempty corpus, vectors, dimensions and the existing target. Clear only the namespace, wait for its count to become zero, upsert stable records and wait for the expected count; no physical index deletion. Search safely with the configured threshold.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/knowledge.py | New | Loading, chunking, backend adapter, build/search |
| tests/fakes.py | Changed | Extend existing FakeVectorStore with scoped replacement and cosine query; keep original methods |
| tests/test_knowledge.py | New | K1–K8 acceptance criteria, SDK adapter, edge and CLI tests |
| copilot/cli.py | Changed | Add rebuild-index command; preserve chat/logs |
| specs/04-knowledge-base/* | New | This feature's SDD record |

## 3. Data
Document: page_content, metadata {file, title}; chunk metadata {file,title,heading,source}. Source example: Delivery times and fees › Delivery fee. Record ID: deterministic SHA256 of filename/heading/chunk ordinal; Pinecone vector values and flat metadata (text, file, title, heading, source). Logical collection quickbasket_help maps to namespace quickbasket-help-corpus in configured physical index quickbasket-help (768, cosine, AWS us-east-1). Offline 64-dimensional fake is isolated from physical index.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| load_help_pages(folder="data/help") | folder | list of Documents with file/title metadata | K1 |
| split_pages(pages,max_chars=800) | pages, positive max <=800 | chunk Documents | K2 |
| build_index(client,embeddings,collection="quickbasket_help",folder="data/help") | injected client/embeddings/data | {"pages": int, "chunks": int} | K3-K5 |
| HelpSearch(client,embeddings,collection="quickbasket_help",min_score=0.6).search(query) | query | {"found":bool,"results":[{"text","source","file","score"}],"error":str or None} | K6-K8 |
| PineconeHelpStore.replace_records(namespace,records) / query_records(namespace,vector,top_k) | scoped namespace, vector records | replace and verify count; matches list with score/metadata | K4-K6 |
| CLI rebuild-index | configured factories | print pages/chunks; sanitized failure exit code | K5 |

## 5. Screens
No new web UI. Terminal: uv run python -m copilot.cli rebuild-index. Search through HelpSearch and a personal diagnostic; no provider activity in unit tests.

## 6. Test plan
| Test name | Criterion | Test file |
|---|---|---|
| test_K1_load_only_help_pages | K1-a | tests/test_knowledge.py |
| test_K2_heading_metadata | K2-a | tests/test_knowledge.py |
| test_K2_boundary_799_800_801 | K2-b | tests/test_knowledge.py |
| test_K3_same_embedding_model | K3-a | tests/test_knowledge.py |
| test_K4_configured_vector_index | K4-a | tests/test_knowledge.py |
| test_K5_rebuild_idempotent | K5-a | tests/test_knowledge.py |
| test_K5_scope_rebuild | K5-b | tests/test_knowledge.py |
| test_K5_adapter_scoped_replace_and_query | K4-a/K5-b/K6-a adapter contract | tests/test_knowledge.py |
| test_K5_empty_corpus_preserves_records | K5 edge | tests/test_knowledge.py |
| test_K5_cli_rebuild_success / test_K5_cli_error_redacted | K5 CLI | tests/test_knowledge.py |
| test_K6_top3_with_source_score | K6-a | tests/test_knowledge.py |
| test_K7_cutoff_boundary | K7-a | tests/test_knowledge.py |
| test_K8_service_failure | K8-a | tests/test_knowledge.py |

## 7. Risks
- User confirmed lead acceptance of Pinecone, but Qdrant-specific hidden tests remain incompatible. No claim of equivalence.
- Scoped namespace reset only; validate before data writes and verify namespace counts with bounded polling because Pinecone writes can lag.
- Deterministic fake measures exact-text retrieval, not semantic quality. User must personally perform real delivery, Roman Urdu and unknown-question checks.
- No provider operation or quota use during offline tests. Do not add dependencies.
- SDK 7.3.0 installed source confirms Pinecone.Index(name/host), upsert(vectors,namespace), query(top_k,vector,namespace,include_metadata), delete(delete_all,namespace), describe_index_stats(). See official https://docs.pinecone.io/reference/api/2024-07/data-plane/upsert and https://docs.pinecone.io/guides/data/check-data-freshness; use installed 7.x contract rather than newer Documents APIs.

