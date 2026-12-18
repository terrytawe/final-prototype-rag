# Designing an Authorization Propagation Layer for Enterprise RAG Pipelines

A step-by-step method for building a RAG system that answers only from documents each user is
authorized to read. Users sign in through Keycloak. Their roles are read from Keycloak, turned
into a scope token, and applied as a filter inside the vector search, so the model never receives
a passage the user could not open. The layer carries that scope into every step: the vector
search, the passages the model is given, the answer it returns, and every administrative change.
The assistant never decides access itself: the organization's roles do.

## How it works

1. **Tag.** An administrator ingests a document and tags it with one or more complete
   combinations of attribute values, such as `[{"area": "it", "level": "2"}, {"area": "hr",
   "level": "3"}]`. A reader needs one role that covers a whole combination; values are never
   combined across roles or across combinations, so john, who holds hr levels 1–2 and it level 1
   in two separate roles, reads neither of those. Changing or deleting the document needs one
   role that covers every combination. The Ingest form takes one row per area with any number of
   levels, and stores the row as one combination per level: finance with levels 1 and 2 becomes
   (finance, 1) and (finance, 2). A preview shows which roles cover which combinations and who
   holds them.
2. **Index.** The document is split into passages. Every passage carries one flag per
   combination, such as `access_it_2: true`, and the combinations as a JSON string in
   `access_combinations`.
3. **Scope.** When a user asks a question, the backend verifies their Keycloak access token,
   reads their effective roles, and turns them into a *scope token*, cached for a fixed lifetime.
4. **Search.** The token is compiled into the vector store's own filter, so out-of-scope
   passages are never retrieved.
5. **Check.** Every passage returned is checked against the same token before the model sees
   it. An answer that cites a document or passage it was not given is withheld.

Which attributes exist, and their allowed values, are defined in Keycloak by the role
`authorization_object.document`, not in the application. The engine works unchanged for any set.

## Structure

| Folder | What it is |
|---|---|
| `auth/` | The authorization layer, a separate package with no web, vector store or model code |
| `backend/` | The RAG application (FastAPI, ChromaDB, Ollama embeddings, Anthropic answers), a client of the layer |
| `frontend/` | The web screens: Keycloak sign-in, questions, and Ingest and Documents for administrators |
| `keycloak/` | The exported realm `project` |
| `corpus/` | The test corpus: 48 tagged documents, their manifest, 21 questions, the reference sheet, and the tools that build and check them |

Every setting and secret is in one `.env` at the repository root, read by
`backend/src/scope/settings.py` and by the frontend.

## The authorization layer

| Access-control role (NIST SP 800-162) | In `auth/` |
|---|---|
| Information point | `identity.py` verifies the access token; `entitlements.py` reads the user's effective client roles through the Keycloak Admin API |
| Decision point | `grants.py`: one grant per authorization role; `reaches()` / `why_not()` for reading, `authorise()` for writing |
| Enforcement point | `store_filter.py` (inside the Chroma query), `checks.py` (results and citations), the write checks |

```python
token = layer.scope(access_token)            # verified token -> roles -> scope token
outcome = layer.read_filter(token)           # nothing | everything | restricted filter
kept, dropped = layer.admit(token, results, metadata_of)
layer.explain(subject, tags)                 # allowed? through which role, or why not
layer.refresh(subject)                       # a change in Keycloak takes effect now
```

- **Rules.** AND across attributes, OR within an attribute. Grants from different roles are never
  merged, so two roles cannot combine into access neither gives alone.
- **Failing closed.** If Keycloak cannot be read, the request gets 503, never an empty or partial
  scope. A role whose attributes do not fit the definition is refused, not read as fewer rights.
- **Propagation.** A role withdrawn in Keycloak stops working when the token expires
  (`SCOPE_TOKEN_LIFETIME_SECONDS`), or at once when an administrator presses
  **Refresh permissions**.
- **Audit.** Every decision is one JSON line in `AUDIT_PATH`, including which role let each
  passage through, and every system reset.
- **Reuse.** `auth.integrations.langchain.ScopedRetriever` puts the same layer in front of a
  LangChain pipeline.

## Identity and roles: Keycloak

| Client | Used by | What for |
|---|---|---|
| `project` | the frontend | Public client. Users sign in with the authorization code flow and PKCE. Access tokens carry audience `project`. |
| `project-entitlements` | the backend | Confidential service account with read-only realm-management roles and the `kc-admin-api` scope. Reads users and roles. |

The realm's groups hold composite roles, and each composite holds one or more authorization
roles such as `hr_documents_reader.authorization_1`. Each authorization role states the object,
the activities, and the values it grants per attribute. A user's grants are the authorization roles
they hold through their groups.

## Running it

Requirements: Docker with the Keycloak container, `uv` (Python 3.14), Node 22 or later, Ollama
with the embedding model named in `.env`, and an Anthropic API key in `.env`.

1. Start Keycloak, so the realm answers at `KEYCLOAK_URL`: `docker start keycloak`.
2. Start Ollama: `ollama serve`, if it is not already running.
3. From the repository root, start both servers:

   ```sh
   ./start.sh
   ```

   It checks Keycloak and Ollama, installs dependencies, starts the backend, waits for it, then
   starts the frontend. Ctrl-C stops both. To start them by hand instead, in two terminals:

   ```sh
   cd backend && uv sync && uv run uvicorn scope.main:app --port 8000   # also installs ../auth
   cd frontend && npm install && npm start                              # WEB_PORT, http://localhost:3000
   ```

4. Open http://localhost:3000, click **Sign in**, and sign in with a realm user.

The application starts empty. Administrators ingest documents on the **Ingest** screen, or you can
load the whole test corpus at once, as described in [Test corpus](#test-corpus).
**Documents → Reset system** removes every document, passage and tag list again; it needs a role
that may delete documents of any value, and it is recorded in the decision log.

## Test corpus

`corpus/` holds the internal documents of an invented development bank with seven areas
(operations, finance, it, hr, insurance, audit, legal) and levels 1 to 3. Six documents are tagged
with two areas. The same topics are written at each level, so one question has a different correct
answer for each reader.

| File | What it is |
|---|---|
| `corpus/project-reference.md` | The bank, its staff and projects, every fact with the areas and levels that may hold it, and the document plan |
| `corpus/documents/` | The 48 files: Word, PDF, email and text |
| `corpus/manifest.json` | Each file's details and its tags, in the format the indexer reads |
| `corpus/questions.json` | 21 questions with the correct answer per level and the facts that must not appear |
| `corpus/tools/` | The scripts and source texts that build and check the corpus |

To load it:

1. In Keycloak, check that the `area` attribute of `authorization_object.document` lists all seven
   areas. Documents with an area that is missing are held back.
2. Stop the backend. Then, from the repository root, replace what is in `data/`:

   ```sh
   mkdir -p data/documents
   cp corpus/documents/* data/documents/
   cp corpus/manifest.json data/documents.json
   cd backend && uv run python -m scope.indexing ../data/documents.json --rebuild
   ```

This is a shortcut for testing. It writes the manifest directly, so the write checks of the Ingest
screen are not applied. To demonstrate ingestion, upload documents through the screen.

To rebuild the corpus after changing the reference sheet or a source text, and to check it:

```sh
uv run --no-project --python 3.14 --with python-docx --with reportlab python corpus/tools/build_corpus.py
cd backend
uv run python ../corpus/tools/build_questions.py
uv run python ../corpus/tools/check_corpus.py
```

The check fails if a fact appears in a document whose area or level does not allow it, including in
file names, email headers and file properties.

## Demonstration

| User | Groups | Can read |
|---|---|---|
| john | hr_benefits_officer | hr levels 1–2, it level 1 (two separate grants) |
| bob | it_engineer | it levels 1–2 |
| mary | finance_analyst | finance levels 1–3 |
| diana | hr_manager | hr levels 1–3; may create and change hr levels 1–2 |
| tiffany | it_engineer, finance_analyst | it levels 1–2, finance levels 1–3 |
| james, administrator | document_administrator | everything; every administrative action |
| terry | none | nothing (403) |

1. As james, ingest one document tagged (hr, 2) and one tagged (it, 2).
2. As john, ask about both: the (hr, 2) document answers; the (it, 2) document never appears,
   although john holds both an hr role and an it role.
3. As james, ingest a document tagged with two combinations, (it, 2) and (hr, 3). bob reads it
   through (it, 2) and diana through (hr, 3); john reads neither, because no single role of his
   covers a whole combination.
4. As terry, any question is refused with 403.

With the test corpus loaded, one question shows the difference between readers. Ask "What is the
state of staff performance reviews?". john (hr levels 1–2) learns the deadline and how many reviews
were on time. diana (hr levels 1–3) also learns of an individual case. mary, who holds no hr role,
learns none of it.

## Development

```sh
cd auth && uv run pytest && uv run ruff check .        # the layer, conformance suites included
cd ../backend && uv run pytest && uv run ruff check .  # the application
```

No test needs Keycloak, Ollama or a network: they use a realm-shaped fake Keycloak.

These tools use the live realm, from `backend/`:

```sh
uv run python tools/check_scopes.py --users terry       # store results == role rules, per user
uv run --group demo python tools/langchain_demo.py      # the layer inside a LangChain chain
```

And from `auth/`, while you remove a user's group membership in the Keycloak admin console:

```sh
uv run --env-file ../.env python tools/measure_propagation.py --user john \
    --combination area=hr,level=2 --lifetime 30          # add --refresh to compare
```

### Rebuilding the vector store

After a change to how passages are stored, purge every passage and index the manifest again.
Stop the backend first, so no indexing job runs at the same time; then, from `backend/`:

```sh
uv run python -m scope.indexing ../data/documents.json --rebuild
```

It deletes the passages in `CHROMA_PATH` and re-indexes every manifest entry. It never touches the
source files or the manifest, so a failed rebuild can simply be run again. Entries whose tags are
not a list of combinations are reported as held back; retag or delete them on the Documents
screen, where only a role that covers every combination may do so.
