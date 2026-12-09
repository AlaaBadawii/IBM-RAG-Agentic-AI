# RAG and Agentic AI Capstone Project

This is my independent implementation of the capstone for the **IBM RAG and Agentic AI Professional Certificate**. The goal is to build a restaurant and recipe assistant that can answer a request using restaurant descriptions, review photos, and recipe images. The first stage turns those sources into records that can be searched and evaluated. Later stages will use retrieval-augmented generation (RAG) to ground recommendations in those records.

## Where the build stands

**Module 1, Labs 1–3 are implemented.** Three batch commands prepare the data for retrieval.

| Command | Input | What it produces |
| --- | --- | --- |
| `restaurants` | California restaurant descriptions | One JSON record per successful extraction, with an item ID, cuisine, location, signature dishes, and other attributes. Pydantic validates the model output, and validation errors feed back into a bounded repair loop. |
| `recipes` | Recipe records and local food photos | A copy of each recipe with an `image_description` generated from its photo and dish name. |
| `reviews` | Review text and linked images | A copy of each review with an `image_captions` list. The prompt includes the review text to give the image context. |

The local data includes a 210-record restaurant extraction, 109 recipes with image descriptions, and 10 processed reviews, seven with nonempty caption lists. Generated JSON stays local. The captioning commands save progress by record ID so a batch can reuse previously written records. For reviews, a saved empty caption list also counts as processed.

## Run the pipelines

Run the following from the capstone directory with Python 3.10 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

For live runs, set `GEMINI_API_KEY` in your environment or in a local `.env` file. You can select models available to your account with `GEMINI_TEXT_MODEL` and `GEMINI_MULTIMODAL_MODEL`. The restaurant source, `data/raw/California-Culinary-Map.txt`, is included in the repository.

To run the captioning commands, place the course assets under `data/raw/`:

- `Recipes.json` and `synthetic_recipe_images/recipe<ID>.png` for recipes. Each filename uses the corresponding recipe's numeric ID.
- `Synthetic-User-Reviews.json` for reviews. The pipeline downloads the images referenced by each review.

Try a small batch with a separate output file for each command:

```bash
python -m src.cli restaurants --limit 3 --output data/processed/sample_restaurants.json
python -m src.cli recipes --limit 2 --output data/processed/sample_recipes.json
python -m src.cli reviews --limit 2 --output data/processed/sample_reviews.json
```

Omit `--limit` to process the full input. Without `--output`, the commands write `structured_restaurants.json`, `augmented_food_recipe.json`, and `augmented_user_review.json`, respectively, under `data/processed/`. Restaurant extraction replaces its output file on each run.

## Manage restaurant records (Lab 3)

Run `python -m src.cli manage-restaurants` from the capstone directory.
Browse by name, view a card, add from a description, edit fields, delete a record,
or exit. Select restaurants by their displayed number (starting at 1).
When editing, Enter keeps the current value. Separate list entries with commas.
Adding and deleting require confirmation.

Browsing, viewing, editing, and deleting work offline. Only adding needs
`GEMINI_API_KEY` and the Lab 1 raw example text for extraction. The three
batch commands also require a key for live model calls.

Changes go to `data/processed/structured_restaurants.json`. Before each
overwrite, the manager copies the previous file to
`data/processed/structured_restaurants.bak.json`, replacing the prior backup.
The first save creates the dataset without a backup.

## Run the tests

The tests use temporary files and stand-in clients. Run the suite with

```bash
python -m pytest -q
```

## What's next

1. **Build and evaluate multimodal retrieval.** Generate text and image embeddings, index them with metadata, and combine ranked results from both modalities. Evaluate whether filtering and reranking improve results on representative queries.
2. **Build the recommendation workflow.** Coordinate specialized agents around a single restaurant or recipe request, test their combined output, and expose recommendations and record editing through Gradio.
3. **Integrate MCP.** Expose tools and data through a Model Context Protocol server, connect a client and an LLM host, and verify tool execution end to end through the GUI.
4. **Assemble the capstone submission.** Capture the working pipelines, retrieval results, and integrated workflows as portfolio evidence.
