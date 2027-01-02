# Spec: Help center knowledge base

- Feature: 04 Help center knowledge base
- Status: Checked

> A spec says WHAT and WHY. Owner approved K1-K8 and the scoped namespace approach in chat on 2027-01-02; review owner-reported. No feature code.

## 1. Goal
Customers need accurate answers to delivery, returns, and other store policies. Retrieve only relevant help-center evidence so the customer assistant can cite a source rather than guess.

## 2. User stories
- As a customer, I want an accurate answer about delivery or refund policy with the source, so I can trust it.
- As a maintainer, I want a repeatable index rebuild and clear failures, so the assistant stays reliable.

## 3. Rules
- K1: The help center's supplied Markdown pages are the only source for customer policy answers.
- K2: Split pages at section headings; long sections have chunks of at most 800 characters with a small overlap. Retain each chunk's file, title and heading.
- K3: Use the same configured embedding model on help chunks and customer queries.
- K4: Store every chunk and vector in the designated search backend. Owner confirmed lead acceptance of the existing Pinecone substitution; Qdrant local-folder behavior is not implemented. Preserve offline test isolation.
- K5: Rebuild replaces existing help records; print page/chunk counts. Rebuilding twice must return the same counts without duplicates. Proposed adaptation: reset only the designated help-data namespace in the existing index, never the entire index.
- K6: Return at most three most relevant chunks, best first, with text, source, file and score per result.
- K7: When even the best score is below the configured cutoff, return not found and no weak results.
- K8: When search service is unavailable, return a clear failure result without crashing or exposing secrets.

## 4. Acceptance criteria
- K1-a: Given the 20 supplied help pages and the separate staff policy file, when loading help pages, then 20 help documents load, each with its title and filename, excluding staff policies.
- K2-a: Given Delivery times and fees, heading Delivery fee, when chunks are created, then the chunk contains Rs 150 and Rs 5,000 and remembers the original file, title, heading and source.
- K2-b: Given a synthetic extension of the delivery-fee section measuring 799, 800 and 801 characters, when splitting, then all chunks are at most 800 characters; the 801-character section splits with overlap and no missing text.
- K3-a: Given the exact delivery-fee chunk as a query in an offline test, when indexing and searching, then the same injected deterministic embedding model handles both paths; no real service is called.
- K4-a: Given supplied refund-policy chunks and a fresh offline vector fake, when indexing, then every chunk and vector is stored with its metadata; live configuration retains the existing 768-dimensional cosine index, quickbasket-help.
- K5-a: Given a stale record and all 20 help pages, when rebuilding twice in the fake, then the returned counts and stable record identities match, the stale record is gone and no duplicates remain.
- K5-b: Given an unrelated namespace in a fake backend, when rebuilding the designated help namespace, then unrelated records are unchanged.
- K6-a: Given four candidates with scores .95, .82, .70, .65, when searching, then the top three are returned in order, with text/source/file/score.
- K7-a: Given the default cutoff .60 and best scores .59, .60 and .61, when searching, then .59 returns not found and an empty list; .60 and .61 return found.
- K8-a: Given a provider failure during a delivery query, when searching, then found is false, results are empty, error explains unavailability without credentials or stack traces, and the application does not crash.

## 5. Edge cases
- Empty help corpus: reject a destructive live rebuild; report missing corpus clearly.
- Missing title or section heading: surface invalid input rather than inventing metadata; confirm intended treatment in review.
- Wrong vector dimension or unavailable backend: fail safely, without changing the index or attempting a different provider.

## 6. Not included
- Customer agent, login, ticket handling, web chat or actual model evaluations.
- Hybrid search, provider switch, new index creation, real customer data, real payments.
- Live namespace mutation without explicit approval.

## 7. Questions and client answers
| Question | Client's answer / decision |
|---|---|
| Is Pinecone acceptable instead of Qdrant? | Owner confirmed lead accepted substitution on 2027-01-02. The Qdrant-specific local fallback and hidden-test compatibility remain documented exceptions. |
| How should rebuild work with Pinecone? | Proposed: scoped help namespace in the existing index, preserving unrelated records. Owner approved proceeding on 2027-01-02; no live index operation authorized by this spec. |
| Initial score cutoff? | Use .60 from existing settings. Tune only from measured evaluation evidence. |

## 8. Change log
- v1 (2027-01-02): Draft from Phase 2 client brief K1–K8, existing approved Pinecone setup and the provided data; personal review not yet complete.


