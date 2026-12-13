# RAG and Agentic AI Capstone Project

An independent implementation of the capstone for the **IBM RAG and Agentic AI Professional Certificate**. The project builds a restaurant and recipe assistant in stages: structured data preparation, multimodal vector indexing, and similarity retrieval with metadata filtering.

The repository currently implements the data and retrieval layers. It is **not yet a complete end-to-end RAG application**: answer generation, recommendation agents, a Gradio interface, and MCP integration are still planned. The work is educational and has not been validated for production use.

## Current status

Last completed module: **Module 2, Lesson 2 — Similarity Retrieval with Metadata Filtering**.

| Area | Status |
| --- | --- |
| Restaurant extraction and validation | Implemented |
| Recipe image captioning | Implemented |
| Review-aware image captioning | Implemented |
| Local restaurant record manager | Implemented |
| Multimodal vector indexing | Implemented |
| Text-to-article similarity retrieval | Implemented |
| Image-to-image similarity retrieval | Implemented |
| Metadata filtering | Implemented |
| Answer generation | Not implemented |
| Recommendation agents | Not implemented |
| Gradio interface | Not implemented |
| MCP integration | Not implemented |
| Retrieval quality evaluation | Not implemented |

## Key capabilities

| Command | Input | Output |
| --- | --- | --- |
| `restaurants` | California restaurant descriptions | Validated restaurant JSON records with item IDs, cuisine-like fields, location, signature dishes, and other attributes. Validation failures feed a bounded repair loop. |
| `recipes` | Recipe records and local recipe images | Recipe records enriched with an `image_description` generated from the photo and dish name. |
| `reviews` | Review text and linked images | Review records enriched with review-aware `image_captions`. Captions are prepared but not currently indexed. |
| `manage-restaurants` | Processed restaurant records | Terminal interface to browse, view, add, edit, or delete local records. |
| `index` | Processed restaurant and recipe data plus recipe images | Two persistent ChromaDB collections: restaurant text embeddings and food-image embeddings. |
| `retrieve --text` | Text query | Top-k restaurant articles ranked by cosine distance, optionally filtered by metadata. |
| `retrieve --image` | Query image | Top-k visually similar food images ranked by cosine distance, optionally filtered by metadata. |

## Architecture

The system separates offline data preparation and indexing from online retrieval. Indexing and retrieval use local embedding models and do not call Gemini. Data preparation does require a Gemini API key.

```mermaid
flowchart LR
    subgraph Prep["Data preparation (requires Gemini API key)"]
        A[California restaurant text] --> B[LLM extraction and Pydantic validation]
        B --> C[structured_restaurant.json]
        R[Recipes.json and recipe images] --> S[LLM image captioning]
        S --> T[augmented_food_recipe.json]
        U[User reviews and review images] --> V[LLM review-aware captioning]
        V --> W[augmented_user_review.json]
    end

    subgraph Index["Indexing (local embedding models)"]
        C --> D[Restaurant documents]
        D --> E[MiniLM text embeddings]
        E --> F[(restaurant_articles)]
        T --> G[Food-image documents]
        G --> H[CLIP image embeddings]
        H --> I[(food_images)]
    end

    subgraph Query["Retrieval (existing index only)"]
        Q1[Text query] --> E2[MiniLM query embedding]
        E2 --> F
        Q2[Query image] --> H2[CLIP query embedding]
        H2 --> I
        F --> K[Top-k cosine results with optional metadata filter]
        I --> K
        K --> L[JSON results]
    end

    W -. prepared, not indexed .-> X[Future review retrieval]
    L -. planned .-> Y[Answer generation, agents, Gradio, MCP]
```

Implemented retrieval paths:

- **Text to restaurant article:** MiniLM text embedding, ChromaDB cosine similarity search, optional metadata filter.
- **Image to food image:** CLIP image embedding, ChromaDB cosine similarity search, optional metadata filter.

Not implemented:

- Text-to-image or image-to-text cross-modal retrieval.
- Sparse/BM25 retrieval, hybrid fusion, reranking, or relevance thresholds.
- Answer generation or agent orchestration over retrieval results.

> **Scope note:** This is metadata-filtered vector similarity retrieval. It is not hybrid search, and it is not a complete RAG pipeline while answer generation and agents remain unfinished.

## Technology stack

| Layer | Choice |
| --- | --- |
| Language | Python 3.10 or newer |
| Data validation | Pydantic |
| Data-preparation LLM | Google Gemini via `google-genai` |
| Text embeddings | `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions) |
| Image embeddings | `openai/clip-vit-base-patch32` (CLIP ViT-B/32, 512 dimensions) |
| Vector store | ChromaDB persistent client with HNSW cosine index |
| Document container | LangChain `Document` |
| Testing | pytest |
| Interface | Terminal CLI and terminal restaurant manager |

**LangChain versus ChromaDB:** the current retrieval code imports only `langchain_core.documents.Document` as an in-memory document container. Collection creation, upserts, persistence, and queries use ChromaDB's native Python API. The repository does not use LangChain's Chroma wrapper in the indexing or retrieval path.

## Repository layout

```text
.
├── data/
│   ├── raw/                    # Source datasets and recipe images (mostly gitignored)
│   ├── processed/              # Pipeline outputs (gitignored)
│   └── vector_store/           # Persistent ChromaDB data (gitignored)
├── src/
│   ├── cli.py                  # CLI entry point for all commands
│   ├── config.py               # Paths, model names, and environment configuration
│   ├── schemas/
│   │   └── restaurant.py       # Pydantic restaurant models
│   ├── pipelines/
│   │   ├── loader.py           # Raw text loading and paragraph splitting
│   │   ├── structurer.py       # LLM extraction, validation, and repair
│   │   └── multimodal.py       # Recipe and review captioning
│   ├── management/
│   │   └── restaurant_manager.py
│   ├── ui/
│   │   └── restaurant_ui.py    # Terminal restaurant manager
│   ├── llm/
│   │   ├── client.py           # Gemini client wrapper
│   │   └── prompts.py          # Extraction and captioning prompts
│   ├── retrieval/
│   │   ├── documents.py        # Restaurant and food-image document construction
│   │   ├── text_embeddings.py  # MiniLM embedding functions
│   │   ├── image_embeddings.py # CLIP image embedding functions
│   │   ├── index_builder.py    # Collection construction and synchronization
│   │   ├── vector_store.py     # ChromaDB client, collections, query helpers
│   │   └── retriever.py        # Article and image retrieval pipelines
│   ├── agents/                 # Planned agent layer
│   └── mcp/                    # Planned MCP integration
└── tests/                      # Unit, integration, CLI, and compatibility tests
```

`src/agents/` and `src/mcp/` currently contain package scaffolding only.

## Installation and configuration

Run all commands from the repository root with Python 3.10 or newer:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Set `GEMINI_API_KEY` in your environment or a local `.env` file. The tracked `.env.example` is a starting point. The project also supports these optional overrides:

| Variable | Default |
| --- | --- |
| `GEMINI_TEXT_MODEL` | `gemini-3.5-flash-lite` |
| `GEMINI_MULTIMODAL_MODEL` | `gemini-4-hydrogen` |
| `GEMINI_TEXT_THINKING_LEVEL` | `minimal` |
| `GEMINI_MULTIMODAL_THINKING_LEVEL` | `high` |
| `TEXT_EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` |
| `IMAGE_EMBEDDING_MODEL` | `openai/clip-vit-base-patch32` |

The Gemini key is required for live extraction, captioning, and adding restaurants through the manager. It is **not** required for indexing or retrieval. The first indexing or retrieval run may download the embedding models and therefore may need internet access.

The restaurant source, `data/raw/California-Culinary-Map.txt`, is tracked. Course-provided assets such as `Recipes.json`, `Synthetic-User-Reviews.json`, and `synthetic_recipe_images/` are expected under `data/raw/` and are not committed.

## Data preparation and management

### Sources and outputs

| Command | Input | Default output |
| --- | --- | --- |
| `restaurants` | `data/raw/California-Culinary-Map.txt` | `data/processed/structured_restaurant.json` |
| `recipes` | `data/raw/Recipes.json` and `data/raw/synthetic_recipe_images/recipe<ID>.png` | `data/processed/augmented_food_recipe.json` |
| `reviews` | `data/raw/Synthetic-User-Reviews.json` plus images referenced by each review | `data/processed/augmented_user_review.json` |
| `manage-restaurants` | `data/processed/structured_restaurant.json` | Updated restaurant file plus a backup |

Try a small batch before processing a full dataset:

```bash
python -m src.cli restaurants --limit 3 --output data/processed/sample_restaurants.json
python -m src.cli recipes --limit 2 --output data/processed/sample_recipes.json
python -m src.cli reviews --limit 2 --output data/processed/sample_reviews.json
```

Omit `--limit` to process the full input.

### Pipeline behavior

- **Restaurant extraction** splits the raw text into restaurant descriptions, asks Gemini to produce structured JSON, and validates it with Pydantic. Invalid output enters a bounded repair loop. Records that still fail are skipped and logged, and the output file is replaced on each run.
- **Recipe captioning** adds an `image_description` generated from the recipe image and dish name. Progress is checkpointed by recipe ID, so an interrupted run can reuse completed records.
- **Review captioning** downloads the images referenced by each review and adds review-aware `image_captions`. Progress is checkpointed by review ID. Image fetch failures raised as request, OS, or retry errors are logged and skipped; other failures may propagate. A saved empty caption list counts as processed.
- **Restaurant management** provides a terminal menu for browsing, viewing, adding, editing, and deleting records. Before overwriting the dataset, the manager copies the previous file to `structured_restaurant.bak.json`, replacing the prior backup. Adding a restaurant requires `GEMINI_API_KEY`.

### Local data snapshot

The local datasets used for the recorded workflows contain:

| Artifact | Records | Indexed |
| --- | --- | --- |
| Restaurant records | 210 | Yes, as `restaurant_articles` |
| Recipe records and images | 109 | Yes, as `food_images` |
| User reviews | 10, with 7 nonempty caption lists | No |

Counts describe the local snapshot and can change if the pipelines are rerun. Generated data and the vector database remain local and are not included in the repository.

Run the manager with:

```bash
python -m src.cli manage-restaurants
```

## Multimodal indexing

### What is indexed

| Collection | Source | Document text | Embedding |
| --- | --- | --- | --- |
| `restaurant_articles` | Validated restaurant records | All populated restaurant fields except `itemId`, with list fields joined for readability | MiniLM text embedding (384-d) |
| `food_images` | Processed recipes with `image_description` and the corresponding `recipe<ID>.png` | Recipe name and image description | CLIP image embedding (512-d) from the actual image pixels |

Restaurant document IDs are the restaurant `itemId` values. Food-image document IDs are the recipe IDs. Both are stored as strings for ChromaDB.

The food-image collection embeds the image pixels, not the recipe name or caption text. The document text is stored for display and context; it is not the source of the image vector.

### Index implementation

- Both collections are configured for **cosine distance** with ChromaDB's HNSW index.
- Embeddings are generated before insertion and supplied explicitly to ChromaDB. ChromaDB does not generate them.
- Embeddings are L2-normalized. Text uses MiniLM; images use CLIP in evaluation mode with no gradient tracking.
- The text model, CLIP model, and CLIP processor are initialized on first use and cached for subsequent calls.
- Records are processed in configurable batches. The default batch size is 32.
- Stable IDs are upserted with document text and metadata. After synchronization, records missing from the current source dataset are deleted from the collection.
- `create_if_missing` is configurable on the vector-store helpers. Indexing uses the default `True`; retrieval explicitly passes `False` so a read does not create new directories or collections.

### Indexing commands

```bash
python -m src.cli index
python -m src.cli index --restaurants
python -m src.cli index --food-images
python -m src.cli index --batch-size 16
python -m src.cli index --help
```

With no modality flag, the command builds both collections. `--restaurants` and `--food-images` are mutually exclusive. The data sources must have been prepared first, and every required recipe image must exist.

## Similarity retrieval and metadata filtering

Module 2, Lesson 2 added reusable retrieval over the existing collections:

| Function | Purpose |
| --- | --- |
| `retrieve_articles(query, top_k=5, where_filter=None, *, persist_directory=...)` | Embed a text query with MiniLM and retrieve similar restaurant articles. |
| `retrieve_images_by_image(image_path, top_k=5, where_filter=None, *, persist_directory=...)` | Embed a query image with CLIP and retrieve visually similar food images. |
| `query_collection(collection, query_embedding, top_k=5, where_filter=None)` | Validate inputs and run a ChromaDB similarity query. |
| `format_query_results(results)` | Convert single-query ChromaDB results into a flat list of structured records. |

### Retrieval flow

1. Open the persistent ChromaDB client and the selected collection with `create_if_missing=False`.
2. Generate the query embedding with the same model used at indexing time.
3. Query for the top-k nearest neighbors, optionally applying a metadata filter.
4. Format each result as an object containing `id`, `document`, `metadata`, and `distance`.

`top_k` is an upper bound. If the collection or filtered candidate set is smaller, fewer results are returned. An empty match returns an empty list.

### Metadata schema

| Collection | Filterable metadata fields |
| --- | --- |
| `restaurant_articles` | `itemId` (int), `name`, `location`, `type`, `food_style`, optional `rating` (float), optional `price_range` (int) |
| `food_images` | `recipe_id` (int), `name`, `cuisine`, `image_path`, `source` |

The key schema difference is intentional:

- Restaurant records use `food_style` (and `type`) for cuisine-like classification.
- Food-image records use `cuisine`.

A filter written for one collection does not automatically apply to the other. Use a field that exists in the selected collection.

Restaurant metadata comes from LLM extraction; image metadata comes from the recipe records and the indexing pipeline. Most filterable values are free-form strings rather than normalized enum values. Equality filtering is exact and case-sensitive, so use values that actually appear in the collection.

### Filter syntax

`--where` accepts a JSON object that is passed to ChromaDB's `where` parameter. The simplest form is equality:

```bash
python -m src.cli retrieve \
  --text "Italian restaurants serving pizza and pasta" \
  --top-k 5 \
  --where '{"location": "Pasadena"}'
```

For images, filter on image metadata:

```bash
python -m src.cli retrieve \
  --image data/raw/synthetic_recipe_images/recipe1.png \
  --top-k 5 \
  --where '{"cuisine": "Italian"}'
```

Simple equality supports one condition. Use ChromaDB operator expressions for more complex filters, for example:

```bash
--where '{"$and": [{"location": "Pasadena"}, {"food_style": "Italian"}]}'
```

The project validates that the filter is valid JSON and a JSON object. It does not validate field names or operator semantics; those are handled by ChromaDB. Invalid fields or operators may produce no matches or an error from ChromaDB.

### Result shape

Each result is a JSON object with this shape:

```json
{
  "id": "1000001",
  "document": "...",
  "metadata": {
    "itemId": 1000001,
    "name": "...",
    "location": "...",
    "type": "...",
    "food_style": "..."
  },
  "distance": 0.3664
}
```

`distance` is ChromaDB cosine distance, where lower values indicate greater similarity. It is not a calibrated relevance probability. Results are returned in ascending distance order; there is no score normalization, relevance threshold, reranking, or post-filtering.

### Programmatic use

```python
from src.retrieval.retriever import retrieve_articles

results = retrieve_articles(
    query="Italian restaurants serving pizza and pasta",
    top_k=5,
    where_filter={"location": "Pasadena"},
)

for result in results:
    print(result["distance"], result["metadata"].get("name"))
```

## CLI reference and examples

### Article retrieval

```bash
python -m src.cli retrieve --text "Italian restaurants serving pizza and pasta" --top-k 5
```

### Metadata-filtered article retrieval

```bash
python -m src.cli retrieve \
  --text "Italian restaurants serving pizza and pasta" \
  --top-k 5 \
  --where '{"location": "Pasadena"}'
```

### Image-to-image retrieval

```bash
python -m src.cli retrieve \
  --image data/raw/synthetic_recipe_images/recipe1.png \
  --top-k 5
```

### Retrieval arguments

| Argument | Required | Description |
| --- | --- | --- |
| `--text` | One of `--text` or `--image` | Text query for restaurant article retrieval. |
| `--image` | One of `--text` or `--image` | Query image path for food-image retrieval. |
| `--top-k` | No | Maximum number of results. Default: 5. Must be a positive integer. |
| `--where` | No | Metadata filter as a JSON object. Must be valid JSON and a JSON object. |

Exactly one retrieval modality must be selected. The CLI enforces this with a required mutually exclusive group, and `run_retrieve()` validates it again. Results are printed to standard output as pretty-printed JSON.

The retrieval command requires an existing vector store and collection. If the database directory is missing, the client raises `FileNotFoundError`. If the collection is missing, ChromaDB raises `NotFoundError`. Retrieval does not create a missing directory or collection.

## Testing and verification

The suite uses synthetic datasets and temporary directories. Embedding generation is mocked where appropriate, while isolated ChromaDB integration tests use real temporary persistent collections.

### Verified baseline

Current local result:

```text
440 passed, 3 warnings
```

Previous baseline: 286 passing tests. This lesson adds **154 passing test cases** with zero failures.

The three warnings are non-blocking ChromaDB `DeprecationWarning` messages about legacy embedding function configuration. They do not fail the suite.

Recorded environment: Python 3.12.14, ChromaDB 1.5.9, Transformers 4.57.6. Wall-clock time varies by machine.

Run the suite with:

```bash
python -m pytest -q
```

### Testing strategy

| Layer | What it verifies |
| --- | --- |
| Unit tests | Input validation, document construction, embedding preprocessing, batching, result formatting, and failure propagation. |
| Integration tests | Real temporary ChromaDB collections, persistence, upserts, stale-record synchronization, similarity ranking, and metadata filtering. |
| Mocked embeddings | Deterministic text and image vectors so ranking and filtering behavior can be tested without downloading models. |
| CLI tests | Argument parsing, modality exclusivity, JSON filter parsing, output formatting, command routing, invalid input handling, and backward compatibility. |
| Compatibility tests | Existing data-preparation, indexing, and management commands remain functional. |

These tests establish **automated functional correctness**. They do not establish semantic retrieval quality. No precision, recall, accuracy, latency, or load benchmarks have been measured, and no independent CI workflow is configured.

## Retrieval experiments

Three real retrieval experiments were run against the local index. They are functional checks, not a retrieval-quality evaluation.

### Unfiltered article retrieval

**Query:** `"Italian restaurants serving pizza and pasta"`

- Five Italian-related restaurant records were retrieved.
- Results were ranked by ascending cosine distance.
- Best cosine distance: approximately **0.3664**.

### Metadata-filtered article retrieval

The same query was run with the filter `{"location": "Pasadena"}`.

- All five returned records satisfied the location constraint.
- Best cosine distance: approximately **0.7565**.
- Semantic relevance decreased because the eligible candidate pool was restricted.
- None of the returned records was clearly an Italian restaurant.

This experiment demonstrates that a metadata filter works as a hard constraint and that restricting candidates can remove relevant records. Nearest-neighbor retrieval does not guarantee semantic relevance; it returns the closest available vectors under the current constraints.

### Image-to-image retrieval

**Query image:** `data/raw/synthetic_recipe_images/recipe1.png` (Classic Margherita Pizza)

- The query image retrieved itself as the closest match.
- Its cosine distance was approximately zero.
- Other retrieved recipes included Spaghetti Aglio e Olio, Pasta Arrabbiata, Moussaka, and Garlic Naan.

Image retrieval captures visual similarity, not recipe semantics or cuisine correctness. These observations show that the pipeline runs and ranks results; they do not measure retrieval quality.

## Known limitations

### Scope

- The project is not an end-to-end RAG system. There is no answer generation, citation construction, or LLM response synthesis over retrieved records.
- Recommendation agents, Gradio, and MCP integration are not implemented.
- Review captions are prepared, but review records and review images are not indexed.

### Retrieval

- Only same-modality retrieval is implemented: text to restaurant articles and image to food images. There is no text-to-image or image-to-text search.
- No sparse/BM25 retrieval, hybrid fusion, reranking, or relevance threshold is implemented.
- `top-k` always returns the nearest available records, even when they are weak matches.
- Metadata filters are exact and case-sensitive. Free-form extracted values can make filters brittle.
- Restricting the candidate pool can reduce semantic relevance, as shown by the Pasadena experiment.
- No retrieval-quality metrics or evaluation dataset exist yet.

### Indexing

- Indexing regenerates embeddings on each run instead of detecting unchanged source content.
- Index construction is not transactional. An error can leave earlier batches or a completed collection updated.
- Stale-record synchronization assumes each source file is a complete, authoritative dataset; omitted records are deleted from its collection.
- Changing an embedding model may require rebuilding its collection, especially if the vector dimension changes.
- Food-image metadata stores the local image path used at indexing time, so a copied database may contain machine-specific paths. Re-index locally for portability.

### Engineering

- The project does not pin all dependencies.
- No CI workflow is configured.
- The test suite reports three ChromaDB deprecation warnings related to legacy embedding function configuration.
- The repository is educational and has not been production-hardened for scale, security, or operational monitoring.

## Roadmap

Completed milestones:

1. Restaurant data extraction and validation.
2. Recipe and review image captioning.
3. Local restaurant data management.
4. Multimodal vector indexing.
5. Text and image similarity retrieval with metadata filtering.

Planned next steps:

1. Add a retrieval evaluation harness with ground-truth queries and metrics such as precision@k, recall@k, and MRR.
2. Expand retrieval to review content and evaluate cross-modal search where appropriate.
3. Add relevance thresholds, reranking, and possibly hybrid retrieval.
4. Build answer generation with citations over retrieved records.
5. Add recommendation agents and tool orchestration.
6. Integrate the workflow with Gradio.
7. Add MCP integration.
8. Add CI and complete dependency pinning.
