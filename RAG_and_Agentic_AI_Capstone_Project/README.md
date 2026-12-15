# RAG and Agentic AI Capstone Project

An independent implementation of the capstone for the **IBM RAG and Agentic AI Professional Certificate**. The project builds a restaurant and recipe assistant through structured data preparation, multimodal vector indexing, metadata-filtered retrieval, and weighted multimodal fusion.

**Current milestone:** Module 2, Lesson 3 — Multimodal Similarity Fusion. **724 automated tests passed** in the recorded local regression run.

The data and retrieval layers are implemented. This is not yet an end-to-end RAG application: answer generation, recommendation agents, Gradio, and MCP integration remain planned. The project is educational, not production-validated.

## Capabilities

| Command | Capability |
| --- | --- |
| `restaurants` | Extract and validate structured restaurant records, with bounded JSON repair. |
| `recipes` | Generate food image descriptions conditioned on recipe names. |
| `reviews` | Generate review-aware image captions. |
| `manage-restaurants` | Browse, view, add, update, and delete local restaurant records. |
| `index` | Build persistent restaurant-text and food-image vector collections. |
| `retrieve --text` | Retrieve restaurant articles by semantic similarity. |
| `retrieve --image` | Retrieve food images by visual similarity. |
| `retrieve-multimodal` | Retrieve and fuse evidence from text, an image, or both, with independent metadata filters and configurable weights. |

## Architecture

Data preparation uses Gemini; indexing and retrieval use local embedding models and native ChromaDB APIs.

```mermaid
flowchart TD
    subgraph Prep[Data preparation]
        A[Restaurant descriptions] --> B[Gemini extraction and Pydantic validation]
        B --> C[Structured restaurants]
        D[Recipes and images] --> E[Gemini image captioning]
        E --> F[Augmented recipes]
        G[Reviews and linked images] --> H[Review-aware captions]
    end
    subgraph Index[Persistent indexing]
        C --> M[MiniLM text encoder]
        M --> R[(restaurant_articles)]
        F --> P[CLIP image encoder]
        P --> I[(food_images)]
    end
    subgraph Retrieval[Query-time retrieval and fusion]
        T[Text query] --> TM[MiniLM text encoder]
        T --> TC[CLIP text encoder]
        V[Image query] --> VC[CLIP image encoder]
        TM --> AR[Article search]
        R --> AR
        TC --> TI[Text-to-image search]
        VC --> VI[Image-to-image search]
        I --> TI
        I --> VI
        AT[Article metadata filter] --> AR
        IT[Image metadata filter] --> TI
        IT --> VI
        TI --> IM[Normalize and merge image signals when both are active]
        VI --> IM
        AR --> AF[Normalize article scores]
        IM --> WF[Weighted article and image ranking]
        AF --> WF
        WF --> O[Top-N JSON results]
    end
    H -. not indexed .-> X[Future review retrieval]
    O -. planned .-> Y[Answer generation and agents]
```

The original `retrieve` command remains available for single-collection, distance-ranked retrieval. The new command performs late fusion of independently retrieved dense-vector candidates; it is not sparse/dense hybrid search.

### Supported query paths

| Input | Article retrieval | Image retrieval |
| --- | --- | --- |
| Text only | MiniLM text to restaurant text | CLIP text to food image |
| Image only | Not executed | CLIP image to food image |
| Text and image | MiniLM text to restaurant text | Both CLIP paths, merged by image ID |

Lesson 3 introduces cross-modal text-to-image retrieval and weighted article/image ranking. The independent implementation extends this with image-only and combined-input orchestration, two-signal image merging, and a dedicated CLI command. No new collection or embedding model is required.

## Technology stack

| Layer | Technology |
| --- | --- |
| Language | Python 3.10+ |
| Validation | Pydantic |
| Data-preparation LLM | Google Gemini (`google-genai`) |
| Text embeddings | `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions) |
| Cross-modal embeddings | `openai/clip-vit-base-patch32` (512 dimensions, shared text/image space) |
| Tensor operations | PyTorch |
| Vector store | Persistent ChromaDB, HNSW cosine distance |
| Document container | LangChain `Document` |
| Testing | pytest |
| Interface | Terminal CLI and terminal restaurant manager |

LangChain's `Document` is used as a document container. Persistence, collection operations and search use native ChromaDB, not LangChain's Chroma wrapper.

## Repository layout

```text
.
├── data/
│   ├── raw/                    # Source data and local images
│   ├── processed/              # Generated data (gitignored)
│   └── vector_store/           # Persistent indexes (gitignored)
├── src/
│   ├── cli.py
│   ├── config.py
│   ├── schemas/restaurant.py
│   ├── pipelines/
│   │   ├── loader.py
│   │   ├── structurer.py
│   │   └── multimodal.py
│   ├── management/restaurant_manager.py
│   ├── ui/restaurant_ui.py
│   ├── llm/
│   │   ├── client.py
│   │   └── prompts.py
│   ├── retrieval/
│   │   ├── documents.py
│   │   ├── text_embeddings.py
│   │   ├── image_embeddings.py # CLIP text and image encoding
│   │   ├── index_builder.py
│   │   ├── vector_store.py
│   │   ├── retriever.py        # Retrieval paths and orchestration
│   │   └── fusion.py           # Normalization, merging and ranking
│   ├── agents/                 # Planned, package scaffolding
│   └── mcp/                    # Planned, package scaffolding
└── tests/
    ├── test_fusion.py
    ├── test_image_embeddings.py
    ├── test_retriever.py
    ├── test_cli.py
    └── ...
```

## Installation and configuration

Run commands from the `RAG_and_Agentic_AI_Capstone_Project` directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Set `GEMINI_API_KEY` in the environment or a local `.env` file using `.env.example` as a starting point. Optional overrides (defaults carried forward from the previous project documentation):

| Variable | Default |
| --- | --- |
| `GEMINI_TEXT_MODEL` | `gemini-3.5-flash-lite` |
| `GEMINI_MULTIMODAL_MODEL` | `gemini-4-hydrogen` |
| `GEMINI_TEXT_THINKING_LEVEL` | `minimal` |
| `GEMINI_MULTIMODAL_THINKING_LEVEL` | `high` |
| `TEXT_EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` |
| `IMAGE_EMBEDDING_MODEL` | `openai/clip-vit-base-patch32` |

Gemini credentials are required for live extraction, captioning and adding restaurants, not for indexing or retrieval. The first embedding-model initialization may require internet access to download model files. Never commit API keys or local `.env` files.

The tracked restaurant source is `data/raw/California-Culinary-Map.txt`. Course-provided `Recipes.json`, `Synthetic-User-Reviews.json`, and `synthetic_recipe_images/` are expected under `data/raw/` and are not committed.

## Data preparation and management

| Command | Source | Default output |
| --- | --- | --- |
| `restaurants` | `data/raw/California-Culinary-Map.txt` | `data/processed/structured_restaurant.json` |
| `recipes` | `data/raw/Recipes.json` and `data/raw/synthetic_recipe_images/recipe<ID>.png` | `data/processed/augmented_food_recipe.json` |
| `reviews` | `data/raw/Synthetic-User-Reviews.json` and linked images | `data/processed/augmented_user_review.json` |
| `manage-restaurants` | `data/processed/structured_restaurant.json` | Updated records and backup |

```bash
python -m src.cli restaurants --limit 3 --output data/processed/sample_restaurants.json
python -m src.cli recipes --limit 2 --output data/processed/sample_recipes.json
python -m src.cli reviews --limit 2 --output data/processed/sample_reviews.json
python -m src.cli manage-restaurants
```

Omit `--limit` and custom `--output` to generate the full default artifacts required by indexing.

- Restaurant extraction uses Pydantic validation and a bounded repair loop; unrecoverable records are logged and skipped. The output file is replaced on each run.
- Recipe and review captioning checkpoint progress by record ID. Review image fetch failures raised as request, OS or retry errors are logged and skipped; other failures may propagate. An empty saved caption list counts as processed.
- The restaurant manager backs up the previous dataset to `structured_restaurant.bak.json` before overwriting it; the previous backup is replaced.

Previously recorded local snapshot (not recounted for this milestone): 210 restaurant records, 109 recipes/images, and 10 reviews (7 nonempty caption lists). Reviews are not indexed. Generated data and vector stores are local artifacts.

## Multimodal indexing

| Collection | Stored document | Indexed vector |
| --- | --- | --- |
| `restaurant_articles` | Populated restaurant fields except `itemId` | MiniLM text, 384-d |
| `food_images` | Recipe name and image description | CLIP image pixels, 512-d |

Restaurant IDs are `itemId`; image IDs are recipe IDs, stored as strings in ChromaDB. Recipe descriptions are stored as context, not embedded as the image vector.

Both collections use HNSW cosine distance. L2-normalized vectors are supplied explicitly; ChromaDB does not generate them. Models and the CLIP processor initialize lazily and are cached within a process. CLIP runs in evaluation mode without gradient tracking. Indexing uses configurable batches, stable-ID upserts, and deletes stale records absent from the authoritative source snapshot.

```bash
python -m src.cli index
python -m src.cli index --restaurants
python -m src.cli index --food-images
python -m src.cli index --batch-size 16
```

Without a modality flag, both collections are built. The two modality flags are mutually exclusive; batch size defaults to 32. Prepare the default datasets and required recipe images first.

## Similarity retrieval and metadata filtering

Retrieval opens existing stores and collections with `create_if_missing=False`; it does not create missing indexes. Missing database directories raise `FileNotFoundError`; missing collections raise ChromaDB `NotFoundError`.

| Function | Purpose |
| --- | --- |
| `retrieve_articles()` | MiniLM text query against restaurant articles. |
| `retrieve_images_by_image()` | CLIP image query against food images. |
| `retrieve_images_by_text()` | CLIP text query against food images. |
| `query_collection()` | Validate and execute a top-k query with optional metadata constraints. |
| `format_query_results()` | Flatten single-query ChromaDB output. |
| `retrieve_multimodal()` | Route active query paths, merge image signals and rank results. |

Individual retrieval functions accept `top_k=5`, `where_filter=None`, and keyword-only `persist_directory`. Top-k is an upper bound; fewer or no results may be returned.

### Metadata schema

| Collection | Fields |
| --- | --- |
| `restaurant_articles` | `itemId` (int), `name`, `location`, `type`, `food_style`, optional `rating` (float), optional `price_range` (int) |
| `food_images` | `recipe_id` (int), `name`, `cuisine`, `image_path`, `source` |

Restaurant cuisine-like attributes use `food_style` and `type`, whereas food images use `cuisine`. Equality filters are exact and case-sensitive. Filters are JSON objects; ChromaDB handles field and operator semantics. For multiple conditions, use an operator expression, for example `{"$and": [{"location": "Pasadena"}, {"food_style": "Italian"}]}`.

### Legacy CLI

```bash
python -m src.cli retrieve --text "Italian restaurants serving pizza and pasta" --top-k 5
python -m src.cli retrieve --text "Italian restaurants" --where '{"location": "Pasadena"}'
python -m src.cli retrieve --image data/raw/synthetic_recipe_images/recipe1.png --where '{"cuisine": "Italian"}'
```

The `retrieve` command requires exactly one of `--text` or `--image`. It accepts `--top-k` (positive integer, default 5) and `--where` (optional JSON object). Results contain `id`, `document`, `metadata`, and `distance`, sorted by ascending cosine distance.

## Multimodal similarity fusion

The fusion layer is independent of the vector store and embedding models.

### 1. Convert cosine distance to similarity

`to_similarity()` computes `similarity = 1 - distance`. Lower distances correspond to higher similarities; similarities can be negative.

### 2. Normalize candidate pools

`minmax_normalize()` independently scales the active candidate pools:

```text
normalized_score = (score - min_score) / (max_score - min_score)
```

An empty pool returns an empty list. If the range is less than `1e-8` (including singleton or equal-score pools), every candidate receives `1.0`. This is relative ranking, not confidence calibration.

### 3. Merge image signals for combined queries

`merge_image_results()` normalizes the CLIP text-to-image and image-to-image pools separately, deduplicates candidates by image ID and computes:

```text
merged_score = w_text_image * text_score + w_visual_image * visual_score
```

The default weights are 0.5 and 0.5. A candidate missing from one pool receives zero for that signal. If an entire pool is empty, the remaining pool receives weight 1.0. When both are empty, the merged result is empty.

The retained `distance` belongs to the text retrieval record when both paths return an image; otherwise it belongs to the available path. It is not a fused distance.

### 4. Rank across article and image modalities

`fuse_rank()` independently normalizes article scores and ordinary image scores. For merged image candidates, it uses `merged_score` directly without a second normalization.

```text
article fused_score = w_text * normalized_article_score
image fused_score   = w_img  * normalized_image_score
```

Defaults: article weight 0.6, image weight 0.4. Results are concatenated, sorted by descending `fused_score` (stable for exact ties), and truncated to `top_n`. Weight pairs used by the fusion functions must be finite, nonnegative and sum to 1 within floating-point tolerance.

For image-only queries, the orchestrator sets effective weights to 0 and 1 regardless of the supplied article/image weights. For text-based queries, an empty article or image pool does not redistribute the final modality weights. A zero modality weight does not disable retrieval or remove zero-score candidates.

## Multimodal CLI

```bash
# Text only
python -m src.cli retrieve-multimodal --text "fresh sushi"

# Image only
python -m src.cli retrieve-multimodal \
  --image data/raw/synthetic_recipe_images/recipe49.png

# Combined input
python -m src.cli retrieve-multimodal --text "fresh sushi" \
  --image data/raw/synthetic_recipe_images/recipe49.png

# Change final modality weights
python -m src.cli retrieve-multimodal --text "fresh sushi" \
  --w-text 0.3 --w-img 0.7

# Independent metadata filters
python -m src.cli retrieve-multimodal --text "fresh sushi" \
  --where-text '{"location": "Oakland"}' \
  --where-img '{"cuisine": "Vietnamese"}' --top-n 5

python -m src.cli retrieve-multimodal --help
```

| Argument | Default | Meaning |
| --- | --- | --- |
| `--text` | None | Text query; nonblank when supplied. |
| `--image` | None | Local query image path. |
| `--k-text` | 5 | Article candidate limit. |
| `--k-img` | 5 | Candidate limit per active image search. |
| `--w-text` | 0.6 | Final article weight. |
| `--w-img` | 0.4 | Final image weight. |
| `--w-text-image` | 0.5 | Text-to-image signal weight, used for combined input. |
| `--w-visual-image` | 0.5 | Image-to-image signal weight, used for combined input. |
| `--where-text` | None | Article metadata filter as JSON object. |
| `--where-img` | None | Image metadata filter applied to both active image paths. |
| `--top-n` | 5 | Maximum final results; nonnegative integer. |

At least one query input is required; both are allowed. Both CLI candidate limits must be positive integers. Combined input can retrieve up to `k_text + 2*k_img` candidates before image deduplication and final truncation. Filters are parsed independently. Output is pretty-printed JSON to standard output.

### Result example

Illustrative structure using scores observed for recipe 49 in the combined-input experiment (document and metadata shortened):

```json
{
  "id": "49",
  "document": "Recipe: Rice Paper Rolls with Peanut Dip",
  "metadata": {"cuisine": "Vietnamese", "recipe_id": 49},
  "distance": 0.7413148283958435,
  "modality": "image",
  "text_score": 1.0,
  "visual_score": 1.0,
  "merged_score": 1.0,
  "normalized_score": 1.0,
  "fused_score": 0.4
}
```

The signal-specific fields appear for merged image results, not ordinary single-path image results or articles. Scores are relative to retrieved candidate pools and configured weights; they are not probabilities.

### Programmatic use

```python
from pathlib import Path
from src.retrieval.retriever import retrieve_multimodal

results = retrieve_multimodal(
    query="fresh sushi",
    image_path=Path("data/raw/synthetic_recipe_images/recipe49.png"),
    k_text=5,
    k_img=5,
    w_text=0.6,
    w_img=0.4,
    w_text_image=0.5,
    w_visual_image=0.5,
    where_text={"location": "Oakland"},
    where_img={"cuisine": "Vietnamese"},
    top_n=5,
)
for result in results:
    print(result["modality"], result["fused_score"], result["metadata"].get("name"))
```

The Python API also accepts `top_n=None` to return all fused candidates, and a keyword-only `persist_directory` override.

## Testing and verification

Recorded local regression at implementation commit [`cf01b04`](https://github.com/AlaaBadawii/IBM-RAG-Agentic-AI/commit/cf01b04c7367a770cbdeab4b00c24e75b9cd457a), December 15, 2026:

```text
724 passed, 3 warnings in 61.75s
```

| Milestone | Passing tests |
| --- | ---: |
| Before Lesson 2 | 286 |
| Lesson 2 | 440 |
| Lesson 3 | 724 |

Lesson 3 adds 284 passing test cases relative to Lesson 2 (64.5% growth). The four affected test files also passed together: 452 tests in 50.55 seconds. The three pre-existing ChromaDB warnings concern legacy embedding function configuration.

| Test area | Coverage |
| --- | --- |
| Fusion | Similarity conversion, normalization, weighted ranking, limits, ties, signal merging, deduplication, empty pools and input preservation. |
| CLIP text encoding | Processor configuration, encoder selection, gradient tracking, normalization, invalid inputs and failure propagation. |
| Retrieval integration | Temporary persistent ChromaDB collections with deterministic mocked embeddings; routing, filters, candidate limits and score merging. |
| CLI | All arguments, validation, JSON output, routing, parameter propagation and legacy compatibility. |
| Existing suite | Data preparation, indexing, management, persistence and other prior behavior. |

```bash
python -m pytest -q
python -m pytest tests/test_fusion.py tests/test_image_embeddings.py tests/test_retriever.py tests/test_cli.py -q
```

The results were reported by the local developer; the published implementation commit was independently checked on GitHub. Tests were not independently rerun remotely. Earlier recorded environment: Python 3.12.14, ChromaDB 1.5.9, Transformers 4.57.6; dependency versions were not re-measured in the final run. No independent CI workflow was documented at this milestone.

## Retrieval experiments

### Lesson 2 observations

- Text query `Italian restaurants serving pizza and pasta`: five Italian-related results; best cosine distance approximately 0.3664.
- The same query filtered by Pasadena: five location-matching results, best distance approximately 0.7565; semantic relevance decreased.
- Image query `recipe1.png` (Classic Margherita Pizza): retrieved itself first with near-zero distance.

### Lesson 3 functional experiments

| Scenario | Observed result | End-to-end CLI time |
| --- | --- | ---: |
| Text only, 0.6/0.4 weights | The Neon Koi ranked first (0.6); rice paper rolls ranked second (0.4). | Not recorded |
| Image only, recipe 49 | Query image ranked first; cosine distance approximately 4.77e-7; fused score 1.0. | 18.5 s |
| Text plus recipe 49 | Recipe 49 appeared once, with both normalized signals 1.0 and final score 0.4. | 15.5 s |
| Image-heavy text query, 0.3/0.7 | Three images ranked ahead of two articles. | 18.1 s |
| Oakland / Vietnamese filters | Three results; all satisfied their respective modality constraints. | 17.2 s |

The four timed CLI invocations averaged 17.325 seconds (about 17.33 s). Each measurement is a single invocation including process startup and potential model initialization. These are not controlled latency benchmarks; they do not isolate inference, database query time or warm-cache behavior.

The sushi query retrieved visually or loosely related dishes rather than exact sushi images. The highest-ranked image had raw cosine similarity approximately 0.259 but normalized score 1.0. The Neon Koi and Iron & Silk also appeared under distinct IDs with similar descriptions. These observations motivate evaluation and data quality work; they do not establish measured retrieval accuracy.

## Known limitations

- **Scope:** No answer synthesis, citations, recommendation agents, Gradio or MCP integration yet. Review captions are prepared but not indexed.
- **Retrieval quality:** No ground-truth dataset, precision@k, recall@k, MRR or NDCG measurements. Top-k can return weak matches; there is no relevance threshold, sparse/BM25 search or learned reranker. Min–max scores depend on the candidate pool, including singleton and equal-score cases. Missing image signals are treated as zero, which may penalize candidates outside a path's top-k.
- **Cross-modal scope:** Text-to-image is supported; direct image-to-article retrieval is not. Duplicate entities with different record IDs are not deduplicated by fusion.
- **Validation:** Image-only mode overrides supplied modality weights rather than validating them; signal weights are used only for combined input. Some fusion validation occurs after retrieval. The legacy CLI still contains separate metadata parsing logic.
- **Performance:** Active retrieval paths run sequentially. Model caching is process-local. Controlled cold/warm profiling and concurrency decisions are deferred.
- **Metadata:** Exact, case-sensitive free-form values may restrict relevant candidates. Image paths can be machine-specific; rebuild indexes locally for portability.
- **Indexing:** Embeddings are regenerated on each run; synchronization is not transactional and treats the source snapshot as authoritative. Changing embedding models may require rebuilding collections, particularly when dimensions change.
- **Engineering:** Dependencies are not fully pinned, existing ChromaDB deprecation warnings remain, and production scalability, security and operational monitoring are not established.

## Roadmap

Completed milestones:

1. Restaurant extraction and validation.
2. Recipe and review image captioning.
3. Local restaurant data management.
4. Persistent multimodal indexing.
5. Similarity retrieval with metadata filtering.
6. Multimodal weighted fusion, cross-modal text-to-image retrieval and combined-input CLI.

Planned work (priorities may evolve with the remaining capstone lessons):

1. Answer generation grounded in retrieved evidence.
2. Recommendation agents and tool orchestration.
3. Gradio interface and MCP integration.
4. Retrieval evaluation with independent relevance labels and ranking metrics; investigate duplicate records, score calibration and relevance thresholds.
5. Evaluate review retrieval, direct image-to-article search, sparse/dense hybrid retrieval and reranking where useful.
6. Profile cold and warm retrieval and evaluate concurrency only when justified by measurements.
7. Improve dependency pinning, CI and operational readiness.
