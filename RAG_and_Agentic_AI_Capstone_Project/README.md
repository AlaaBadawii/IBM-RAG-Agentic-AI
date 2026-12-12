# RAG and Agentic AI Capstone Project

This is my independent implementation of the capstone for the **IBM RAG and Agentic AI Professional Certificate**. It is an educational project: each stage is built and tested independently to understand the data preparation, indexing, retrieval, and agent workflows behind a restaurant and recipe assistant.

## Project status

**Module 1, Labs 1–3, and Module 2, Lesson 1 are implemented.** The data-preparation labs extract structured restaurant records, caption recipe images, and prepare review-aware image captions. Lab 3 also provides an interactive local restaurant-record manager.

**Multimodal vector indexing is implemented.** The index currently contains restaurant text and recipe food images. Multimodal query and retrieval, filtering and ranking, recommendation agents, Gradio, and MCP integration remain upcoming; retrieval quality has not yet been evaluated.

| Command | Input | What it produces |
| --- | --- | --- |
| `restaurants` | California restaurant descriptions | Validated JSON records with item IDs, cuisine, location, signature dishes, and other attributes. Validation errors feed into a bounded repair loop. |
| `recipes` | Recipe records and local food photos | Recipe records enriched with an `image_description` generated from the photo and dish name. |
| `reviews` | Review text and linked images | Review records enriched with review-aware `image_captions`. These captions are prepared, but are not currently indexed. |
| `manage-restaurants` | Processed restaurant records | An interactive interface to browse, view, add, edit, or delete local records. |
| `index` | Processed restaurant and recipe data plus recipe images | Persistent, separate restaurant-text and food-image vector collections. |

The local datasets used for indexing contain 210 restaurant records and 109 recipe records with image descriptions. The review-captioning pipeline has also been run on 10 reviews, seven with nonempty caption lists. Generated data and the vector database remain local and are not included in the repository.

## Set up and run the data pipelines

Run commands from the capstone project directory with Python 3.10 or newer:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

For live extraction and captioning, set `GEMINI_API_KEY` in your environment or a local `.env` file. You can select models available to your account with `GEMINI_TEXT_MODEL` and `GEMINI_MULTIMODAL_MODEL`. The restaurant source, `data/raw/California-Culinary-Map.txt`, is included in the repository.

To run the captioning commands, place the course assets under `data/raw/`:

- `Recipes.json` and `synthetic_recipe_images/recipe<ID>.png` for recipes. Each filename uses the corresponding recipe's numeric ID.
- `Synthetic-User-Reviews.json` for reviews. The pipeline downloads the images referenced by each review.

Try a small batch with a separate output file for each command:

```bash
python -m src.cli restaurants --limit 3 --output data/processed/sample_restaurants.json
python -m src.cli recipes --limit 2 --output data/processed/sample_recipes.json
python -m src.cli reviews --limit 2 --output data/processed/sample_reviews.json
```

Omit `--limit` to process the full input. By default, the commands write to:

- `data/processed/structured_restaurant.json` (restaurant extraction)
- `data/processed/augmented_food_recipe.json` (recipe captions)
- `data/processed/augmented_user_review.json` (review captions)

Restaurant extraction replaces its output file on each run.
Recipe and review captioning save progress by record ID so later runs can reuse processed records. For reviews, a saved empty caption list also counts as processed.

## Manage restaurant records

Run `python -m src.cli manage-restaurants` from the capstone directory. Browse by name, view a card, add from a description, edit fields, delete a record, or exit. Select restaurants by their displayed number (starting at 1). When editing, Enter keeps the current value; separate list entries with commas. Adding and deleting require confirmation.

Browsing, viewing, editing, and deleting work offline. Adding needs `GEMINI_API_KEY` and the Lab 1 raw example text for extraction. The three batch commands also need a key for live model calls.

Changes are saved to `data/processed/structured_restaurant.json`. Before each overwrite, the manager copies the previous file to `data/processed/structured_restaurant.bak.json`, replacing the prior backup. The first save creates the dataset without a backup.

## Multimodal vector indexing

The index builder makes two kinds of documents:

- Each restaurant record becomes searchable text assembled from its populated fields (excluding its item ID). Its stable document ID is the restaurant `itemId`; metadata includes fields such as name, location, type, food style, rating, and price range.
- Each recipe becomes a food-image document with the recipe name and image description as text. The actual `recipe<ID>.png` image is loaded to generate the image embedding. Its stable document ID is the recipe ID; metadata includes the recipe ID, name, cuisine, image path, and source.

Restaurant text uses `sentence-transformers/all-MiniLM-L6-v2` to generate 384-dimensional embeddings. Food images use `openai/clip-vit-base-patch32` (CLIP ViT-B/32) to generate 512-dimensional image embeddings from the image pixels. Both modalities are L2-normalized. Models and the CLIP processor are initialized on first use and cached for subsequent embedding calls. Documents and images are processed in configurable batches.

The index is persisted under `data/vector_store/` in two independent ChromaDB collections: `restaurant_articles` and `food_images`. Both collections are configured for cosine distance with ChromaDB's HNSW index. Embeddings are computed before insertion and supplied explicitly to ChromaDB; it does not generate them. Stable IDs are upserted with document text and metadata, and records missing from the current source are deleted after synchronization.

```text
restaurant JSON -> restaurant documents -> MiniLM text embeddings -> restaurant_articles \
                                                                                       -> persistent ChromaDB
recipe JSON + actual images -> food-image documents -> CLIP image embeddings -> food_images /
```

Indexing does not require a Gemini API key. The first run may download the embedding models and therefore may require internet access.

Run the indexer from the capstone directory:

```bash
python -m src.cli index
python -m src.cli index --restaurants
python -m src.cli index --food-images
python -m src.cli index --batch-size 16
python -m src.cli index --help
```

With no modality flag, the command builds both collections. The modality flags build only the selected collection. The default batch size is 32.

### Known limitations

- Indexing regenerates embeddings on each run instead of checking whether source content changed.
- Index construction is not transactional; an error can leave earlier batches or a completed collection updated.
- Changes to source datasets require reindexing.
- Stale-record synchronization assumes each source file is a complete, authoritative dataset; omitted records are removed from its collection.
- Changing an embedding model may require rebuilding its collection, especially if its vector dimension changes.
- Review captions are prepared, but review records and their images are not currently indexed.
- Retrieval quality has not yet been evaluated.

## Verification and tests

The test suite uses synthetic datasets and temporary directories. Embedding generation is mocked in index-builder tests, while isolated ChromaDB integration tests use real temporary persistent collections. Coverage includes input validation, document construction, batching, synchronization, persistence, error propagation and failure handling, CLI behavior, and backward compatibility for existing commands.

Run the tests from the capstone directory:

```bash
python -m pytest -q
```

**Recorded local verification:** 210 restaurant documents and 109 food-image documents were indexed, for 319 records total. All 286 automated tests passed with zero test failures; the run reported one known, non-blocking ChromaDB deprecation warning. Stored embeddings passed dimension, uniqueness, normalization, finite-value, and document/metadata-presence checks. These are local implementation and data-integrity checks, not retrieval-accuracy metrics or independently verified CI results.

The recorded verification environment was Python 3.12.14, ChromaDB 1.5.9, and Transformers 4.57.6. The project does not pin all dependencies.

## Roadmap

1. Build multimodal query and retrieval pipelines.
2. Add filtering, ranking, reranking, and retrieval evaluation.
3. Develop recommendation agents.
4. Integrate the workflow with Gradio.
5. Add MCP integration.
6. Prepare the final capstone submission.
