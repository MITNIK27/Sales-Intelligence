# Expona changes needed for Sales Intelligence

**Purpose.** Sales Intelligence (SI) is an internal app for InfoBeans sales reps. Today it keeps its own
document library (upload, Google Drive links, search, short facts with quotes). We want Expona to be
able to take over as the knowledge source later, behind a seam we already have. This page lists what
the SI tenant needs in Expona, and what has to change in Expona for that to work.

**How this was written.** From reading the Expona code (the `expona3-develop` folder). Nothing was run.
Where something could not be confirmed, it is listed under "Questions for you" at the end.

**Status.** Nothing is built on either side yet. This is the work list to agree before anyone starts.

## 1. What SI needs from a knowledge source

1. Put a file in with details attached (name, link back to the original, when it last changed, which
   business unit it belongs to) and see when it is ready.
2. Replace a file when it changes, and remove it, using SI's own id for the file.
3. Ask a question and get back **passages only**, no generated answer: the text, which document and
   version, where in it (page or slide), a link to the original, a score. Narrowed by business unit
   or by document.
4. Access that is limited to the SI tenant, from SI's server, without a person signing in.

Files are decks, PDFs, Word, Markdown and text, up to 20 MB. SI turns Google Sheets into Markdown
before sending them. About 400 files to start with, across five business units (Storage, ServiceNow,
Salesforce, BFSI, AI Led Engineering).

## 2. Creating the SI tenant

A tenant in Expona is a row in `firebase_tenants`, keyed by a unique `website_url`. Steps, on **dev
first** and prod only after section 5 passes:

1. **Create it** in the SuperAdmin console (Create tenant), or `POST /tenant` on the Firebase tenant
   service. Name: "InfoBeans Sales Intelligence".
2. **Choose its `website_url`.** SI is an internal app with no public website, but the tenant model needs
   a unique one. Use SI's own address as an identifier only, and **never run website discovery or
   ingestion for this tenant**. (Decision for you: confirm this is acceptable, or tell us another way.)
3. **Assign a plan.** Creation leaves the tenant without one (the free-plan step is commented out), so
   use SuperAdmin "assign plan". A PDF costs 10 KU per MB, so agree a budget for about 400 files. As an
   illustration, 400 files of 5 MB each is about 20,000 KU. Please also say whether API ingestion and
   search should count against KU at all.
4. **Users.** The tenant gets its `service_account` placeholder user automatically; it is not a login.
   Machine access comes from the API key in change 1 below. Add one or two InfoBeans staff as `admin` or
   `manager` if they should see the tenant in the Expona dashboard.
5. **Key handover.** The tenant's API key goes to the SI team once, over a secure channel. It lives only in
   SI's server `.env`, never in a release package.

## 3. Changes needed in Expona

### Must have

| # | Change | Today | Where to look |
|---|---|---|---|
| 1 | **Per-tenant API keys for machines.** A table of keys (store only a hash; tenant, scopes `ingest` / `search` / `delete`, created, last used, revoked). The tenant comes **from the key**, never from the request body. Create, show once, rotate and revoke in SuperAdmin. | One global `X-API-Key` per service, and the caller passes any `tenant_id`, so any key holder can read any tenant. Upload, list and delete need a Firebase user. | each service's `api/dependencies.py`; `firebase_tenants` schema in `db/schema` |
| 2 | **A document API for a calling app.** `POST` a file with a `metadata` JSON; `PUT` by `external_id` to replace it (a new version); `GET` its status (`uploaded`, `ingesting`, `completed`, `failed`, with the error); `DELETE`; list. Same `external_id` twice means replace, not a second copy. Accept **pdf, pptx, docx, md, txt**. Optional signed callback when done; polling is enough to start. | PDF only. No metadata. No duplicate or version handling (every upload is a new id). The orchestrator's PDF start expects a file already in blob storage. | `dashboard-agents/api/routers/pdf_ingestion_router.py`; orchestrator `/pipeline/pdf/start`; `tenant_pdf_uploads` (add `external_id` unique per tenant, `metadata` jsonb, `content_hash`, `version`); new readers for pptx, docx, md, txt |
| 3 | **Keep the details and the position on every passage.** Store in the vector and graph payloads: `document_id`, `external_id`, document name, version, business unit, a resolvable `source_url`, `source_modified_at`, and the page or slide as its own field. | Metadata is only `chunk_id`, `tenant_id`, `chunk_index`, `source_url` (for PDFs a synthetic `pdf://...`), `source_type`, `token_count`, `url_id`, `pdf_id`. The page exists only as a `Page N:` prefix inside the text. | `agent-vector-builder/agent/pinecone_client.py`; chunker |
| 4 | **A passages-only search API.** `POST /v1/search` with `{query, top_k, filters: {business_unit, external_ids}}` that returns each passage with text, score, document (name, version, link, modified date, business unit) and locator. Vector and keyword results merged, no answer generation, tenant from the key. | `/retrieve` (port 8026) returns text, score, `source_url`, `chunk_index` only, and takes no filters. Keyword and graph search is a separate service. | `retriever-agents/agent-pinecone-retriever`, `agent-neo4j-retriever` |
| 5 | **Replace and delete are complete.** When a new version finishes, the old one is no longer searched; delete removes vectors, graph data and blob. Both addressed by `external_id`. | Delete by `pdf_id` exists and purges all stores; there is no replace. | orchestrator `/pipeline/pdf/delete` |

### Should have

6. **Rate limits per key**, and search that does not use up chat KU. Today there is no HTTP rate limiting.
7. **An automated test that one tenant's key cannot read another's data** through any new route
   (isolation is by convention today: Pinecone namespace, `tenant_id` in graph keys and SQL filters).
8. **Expose the new routes at the public edge** (Caddy and nginx path), with TLS, and restrict by IP if the
   SI server's address is fixed. Do not open the raw agent ports.
9. **Usage per key in monitoring**, and an alert for failed ingestion. No alerting is configured today.
10. **An OpenAPI page** for the new routes, so SI can build against it.

## 4. Decisions that are not Saumya's

- **Where document text goes.** SI's rule is that passages from our documents go to **Gemini only**.
  From the code, Expona sends document content to **Azure OpenAI** at the image describer, the graph
  builder and the vector builder (embeddings), and query text and passages at the rewriter, judge and
  answer generator. Azure OpenAI is not on SI's cleared list. The owner and security must decide
  whether to approve it for this material (and record it), or choose another route. Until then **no SI
  document should be sent to Expona.**
- **Knowledge cards.** SI's proof lines rest on short facts, each with a quote checked against its
  passage. Expona has no equivalent (it has entity relationships). First version: passages only.
  Whether SI builds cards from retrieved passages, or Expona gains a card step, is for later.
- **Embedding model.** Expona uses 1536-dimension `text-embedding-ada-002`; SI uses 768-dimension
  Gemini. Nothing needs to match, because Expona embeds both the documents and the questions.

## 5. Acceptance checks, on dev

1. Create the tenant, assign a plan, create a key. The key works only for that tenant.
2. Upload a PDF, a deck, a Word file, a Markdown file and a text file with metadata. Each reaches
   `completed`; a bad file reaches `failed` with a readable error.
3. Search returns the right passage with document name, version, link, page or slide, and score.
4. Search with `business_unit` returns only that unit's passages.
5. Upload the same `external_id` with changed content: the old text no longer appears and the new does.
6. Upload identical content again: no second copy.
7. Delete: the document's passages and graph entries are gone.
8. A key from another tenant cannot read, replace or delete any of this.
9. A revoked key is refused at once.
10. A 20 MB file succeeds and a larger one is refused with a clear message.

## 6. What SI does on its side

An adapter behind the existing knowledge seam; Drive reading that sends files to Expona using the Drive
file id as `external_id`; settings for the base address and key in SI's server `.env`; a switch so SI's
own library stays available as the fallback; and updated governance records and evals before any switch.

## Questions for you

- Are the agent ports (80xx) reachable from the internet on dev and prod, or only through the edge?
- What are the actual Azure model deployment names (vision, chat, embeddings)?
- Is `ENABLE_GRAPH_INGESTION` on in prod? Is graph retrieval needed for passages-only search?
- What are the Pinecone index limits and cost for about 400 files (several thousand passages)?
- Has the Resend and Stripe work been executed on dev, and does a tenant without a plan or card work?
- Roughly how long should this take, and who reviews the key and isolation design?
