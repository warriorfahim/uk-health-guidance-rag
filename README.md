# UK Health Guidance RAG Demo

A small semantic search and retrieval-augmented question answering (RAG) demo over public UK health guidance.
It retrieves the most relevant passages for a question, answers using only those passages, and shows the sources.

> Status: work in progress. The pipeline, retrieval evaluation, manual answer checks, a FastAPI service with a Docker image and a public demo mode are in place. Not done: the 32 + 6 question answer check with OpenRouter at 400 words.

## What it does
1. Downloads public GOV.UK guidance pages as plain text (optional helper), then splits them into overlapping chunks.
2. Embeds the chunks with an open-source sentence-transformers model and stores them in a FAISS index.
3. Retrieves the top-k chunks for a query (semantic search).
4. Builds a prompt that asks an LLM to answer using only the retrieved text and to cite its sources. The Streamlit app sends it to a local Ollama model by default (`qwen2.5:7b`), or to OpenRouter if you pick it (see "Connecting an LLM"). A Hugging Face backend is still in the code but is not supported.
5. Evaluates retrieval on a hand-written question set (hit rate at k).
6. Runs a chunk-level check: for questions where a short answer phrase was copied by hand from the page, it tests whether the chunk containing that phrase is in the top k.
7. Runs a manual answer check: a sample of questions goes through retrieval and the LLM, and a report is written for you to mark by hand.
8. Optionally searches with BM25 keywords or a hybrid of BM25 and dense search (`--mode`, off by default; the app always uses dense search).
9. Optionally serves the same retrieval and grounded answer over HTTP with FastAPI and Docker (see "API and Docker").

## Project layout
```
src/ragdemo/   fetch, chunking, ingest, index, retrieve, hybrid, answer, llm, service, api, evaluate, chunk_check, answer_check
app.py         Streamlit interface
tests/         unit tests (run in CI, no model downloads needed)
data/          sources.txt (page list), chunks.jsonl and index.faiss (see "Data"); raw pages in data/raw/ are not committed
eval/          eval_questions.csv (question, expected_source), out_of_scope_questions.csv (question, note) and answer_spans.csv (hand-written answer phrases for the chunk-level check)
results/       saved output of real runs: retrieval, chunk-level checks, token-length check, embedding timing and answer-check reports
docs/          architecture.md and evaluation.md
.github/       CI workflow (tests and lint on every push)
```

## Quick start
```bash
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt
pip install -e .
streamlit run app.py
```
The repository includes `data/chunks.jsonl` and `data/index.faiss`, so the app runs without building anything. The first run downloads the embedding model. Answers need an LLM (see "Connecting an LLM"); without one the app shows the grounded prompt and the sources.

**Rebuild the data (optional).** This overwrites the included `data/chunks.jsonl` and `data/index.faiss`.
```bash
# 1. Get pages into data/raw/ (one .txt per page; the file name is the source id).
#    Either add your own, or download the public GOV.UK pages listed in data/sources.txt:
python -m ragdemo.fetch fetch       # writes data/raw/<slug>.txt and data/raw/manifest.csv
# 2. Chunk and index them
python -m ragdemo.ingest            # writes data/chunks.jsonl
python -m ragdemo.index             # writes data/index.faiss
```

**Run the checks.**
```bash
python -m ragdemo.evaluate          # prints hit rate at k = 1, 3, 5
python -m ragdemo.evaluate --misses # also lists questions whose source was not in the top 5
python -m ragdemo.chunk_check       # is the chunk holding the answer in the top k? (uses eval/answer_spans.csv)
python -m ragdemo.answer_check --out results/answer_check_new.md   # needs an LLM backend (see below)
```

## API and Docker
A FastAPI service gives the same retrieval and grounded answer over HTTP, using the same `data/` files as the app.
```powershell
pip install -r requirements.txt -r requirements-dev.txt
pip install -e .
uvicorn ragdemo.api:app          # interactive docs at http://127.0.0.1:8000/docs
```
`GET /health` says the process is up. `POST /ask` takes `{"question": "...", "k": 3}` and returns `answer`, `llm_used` and the numbered `sources`. If no LLM is usable, `answer` is null and the sources are still returned. The server's `LLM_BACKEND` setting chooses the LLM.

With Docker (the image does not contain the data, so mount it):
```powershell
docker build -t uk-health-rag .
docker run --rm -p 127.0.0.1:8000:8000 -v "${PWD}/data:/app/data:ro" -e OLLAMA_URL=http://host.docker.internal:11434 uk-health-rag
```
The Docker image was built and run in GitHub Codespaces on 26 November 2026 with OpenRouter, and checked with one question. It has not been tested with Ollama or deployed publicly. The service has no authentication or rate limiting, so keep it on your own machine until those are added.

## Fetching data
`ragdemo.fetch` uses only the standard library and two free GOV.UK APIs (no key needed):
- `discover` searches the Search API (default: UK Health Security Agency `detailed_guide` pages) and writes candidate paths to `data/sources.txt`, replacing the curated list in the repository. Edit the file to keep the pages you want. Options: `--org`, `--doc-type` (repeatable), `--query`, `--count`, `--out`.
- `fetch` downloads each path in `data/sources.txt` from the Content API, converts the HTML to plain text, and saves `data/raw/<slug>.txt` plus `data/raw/manifest.csv` (source, title, url, updated, licence). Options: `--sources`, `--raw-dir`.

Pages with fewer than 100 words (for example PDF-only or collection pages) and failed requests are skipped and listed at the end. Requests are throttled to stay well under the API rate limit. The manifest records the licence as OGL v3.0; check each page's own licence before relying on it.

## Connecting an LLM
`app.py` retrieves the top 3 chunks and sends one grounded prompt (replies capped at 400 tokens, or 1,500 with OpenRouter) to an LLM chosen by `LLM_BACKEND`:

**Local Ollama (default).** Runs `qwen2.5:7b` on your machine, so no data leaves it and there are no API costs.
```powershell
# install Ollama from ollama.com, then:
ollama pull qwen2.5:7b
streamlit run app.py
```
Override with `OLLAMA_MODEL` or `OLLAMA_URL` (default `http://localhost:11434`). Answers on CPU can take a while.

**Hugging Face Inference Providers (not supported).** The `hf` backend (`LLM_BACKEND=hf` with `HF_TOKEN`, default model `meta-llama/Llama-3.1-8B-Instruct`, override with `HF_MODEL`) is still in the code but is not used or maintained. It needs a paid Hugging Face subscription, and without one calls fail with HTTP 402 Payment Required. It was not part of the answer check.

**OpenRouter (optional).** `$env:LLM_BACKEND = "openrouter"` plus `$env:OPENROUTER_API_KEY = "sk-or-..."`; the model defaults to `baidu/ernie-5.5-flash-preview:free` (override with `OPENROUTER_MODEL`; check the current ID on openrouter.ai/models, as free preview models change). Free models can be rate limited (HTTP 429), and retrieved text is sent to OpenRouter and its model provider.

The app's sidebar has an "LLM backend" selector, so you can switch between Ollama, OpenRouter, Hugging Face (not supported) or none (grounded prompt only) without restarting; `LLM_BACKEND` sets the initial choice.

**Public demo mode.** Setting `PUBLIC_DEMO=1` makes `app.py` use OpenRouter only: the backend selector is hidden and a notice says the project is not affiliated with UKHSA and that questions are sent to a third-party AI service. It still needs `OPENROUTER_API_KEY`; without it the app falls back to showing the grounded prompt. In every mode questions are limited to 500 characters, and `app.py` adds `src/` to the import path so it runs where the package is not installed.

If no LLM is usable (Ollama not running, or `hf`/`openrouter` selected without its key), the app automatically falls back to showing the grounded prompt instead of an answer; `LLM_BACKEND=none` forces this. If a call to a working backend fails, the app shows the error. Retrieved sources are always listed. Retrieval evaluation (`ragdemo.evaluate`) does not use the LLM. Answer quality was checked by hand on a small sample (see `docs/evaluation.md`).

## Evaluation
`eval/eval_questions.csv` holds 51 hand-written questions, each with the expected source file (all 32 pages have at least one). Retrieval is measured two ways:
- **Hit@k (page level):** is the expected page among the top k chunks?
- **Chunk-Hit@k:** is a chunk containing the answer phrase, copied by hand from the page (`eval/answer_spans.csv`), among the top k?

The full results, decision rules and failure analysis are in [`docs/evaluation.md`](docs/evaluation.md), which names the raw output file in `results/` for each run.

### Retrieval (51 questions)

| Embedding model | Chunk size (words) | Hit@1 / @3 / @5 | Chunk-Hit@1 / @3 / @5 |
|-----------------|--------------------|-----------------|-----------------------|
| all-MiniLM-L6-v2 | 100 | 0.92 / 0.98 / 1.00 | 0.47 / 0.78 / 0.88 |
| all-MiniLM-L6-v2 | 150 | 0.94 / 0.98 / 1.00 | 0.61 / 0.80 / 0.88 |
| all-MiniLM-L6-v2 (baseline) | 200 | 0.90 / 0.98 / 0.98 | 0.69 / 0.88 / 0.92 |
| all-MiniLM-L6-v2 | 400 | 0.94 / 0.98 / 1.00 | 0.78 / 0.92 / 0.96 |
| bge-small-en-v1.5 | 100 | 0.98 / 0.98 / 1.00 | 0.57 / 0.76 / 0.88 |
| bge-small-en-v1.5 | 150 | 0.98 / 1.00 / 1.00 | 0.63 / 0.88 / 0.90 |
| **bge-small-en-v1.5 (current default)** | **200** | **0.98 / 1.00 / 1.00** | **0.65 / 0.90 / 0.96** |
| bge-small-en-v1.5 | 400 | 1.00 / 1.00 / 1.00 | 0.84 / 0.96 / 1.00 |

Overlap was 20% of the chunk size in every run. One question is about 0.02, so many of these gaps are one or two questions. Sizes are not directly comparable: a larger chunk is an easier target, and the top 5 cover more text (about 2,000 words at 400 words per chunk, against about 500 at 100).

### Other settings tried (bge, 200-word chunks)

| Change | Result | Default |
|--------|--------|---------|
| Overlap of 0, 20, 40 or 80 words | All four tied at Chunk-Hit@3 (46 of 51) | Stays at 40 |
| bge's query prefix (`--query-prefix`) | Chunk-Hit@3 0.90 to 0.94 (2 questions); no change at page level | Off (within noise) |
| BM25 + dense hybrid (`--mode hybrid`) | Chunk-Hit@1 33 to 44 of 51; Chunk-Hit@3 46 to 47, where the rule needed 49 | Off |

### Answer quality (manual check)
The same 32 in-scope and 6 out-of-scope questions, with bge retrieval and the top 3 chunks. I marked each answer by hand against the page text.

| | Ollama `qwen2.5:7b`, 200 words | Ollama `qwen2.5:7b`, 400 words | OpenRouter (free model), 200 words |
|---|---|---|---|
| In-scope answers marked correct (of 32) | 31 | 30 (2 partly) | 31 |
| Out-of-scope refused cleanly (of 6) | 4 | 5 | 6 |

One run each and one marker, so this is a spot check and not a benchmark. Earlier 12-question checks, including the MiniLM runs, are in `docs/evaluation.md`. The reports are the `results/answer_check_*.md` files.

### Comparing setups
The default model is `BAAI/bge-small-en-v1.5` (`ragdemo.index.DEFAULT_MODEL`, since 2026-11-23; reasons in [`docs/architecture.md`](docs/architecture.md)). `index`, `evaluate`, `chunk_check` and `answer_check` accept `--model`, `--chunks` and `--index`, so another model or chunk size can be run side by side; all but `index` also accept `--query-prefix` and `--mode`. To repeat the 200-word MiniLM row against a separate index file:
```bash
python -m ragdemo.index --model sentence-transformers/all-MiniLM-L6-v2 --index data/index_minilm.faiss
python -m ragdemo.evaluate --model sentence-transformers/all-MiniLM-L6-v2 --index data/index_minilm.faiss
python -m ragdemo.chunk_check --model sentence-transformers/all-MiniLM-L6-v2 --index data/index_minilm.faiss
```
The app always uses the default model, chunks and index, with no query prefix. If you change the default model you must rebuild `data/index.faiss` (`python -m ragdemo.index`); both models give 384-dimensional vectors, so a mismatch would not raise an error.

## What I learned
- **Finding the right page is not enough.** With MiniLM, the measles-risk question retrieved the right page but not the chunk holding the answer, and Ollama answered it wrongly. Page-level Hit@k cannot see this; the chunk-level check can. With bge the chunk was retrieved and the answer was correct.
- **Larger chunks found the answering chunk more often**, with both models. The answers were not clearly better: under a rule set in advance, 400 words needed at least 3 more correct answers out of 32 and got 1 fewer, so the default stays at 200 words.
- **The embedding model comparison was mixed.** bge was ahead of MiniLM at page level (Hit@1 0.98 against 0.90), but at chunk level with 200-word chunks it was behind at k=1 and only slightly ahead at k=3 and k=5. The models differ in more than input length, so this does not show that MiniLM's shorter limit caused its misses.
- **Writing decision rules first helped.** Hybrid search looked much better at k=1 but missed its rule at k=3, the number of chunks the app sends to the LLM.
- **LLMs mostly stayed within the sources, with exceptions.** Ollama blended flu and COVID guidance on one boundary question. The free OpenRouter model's first run had one empty and two cut-off answers; its later 32 + 6 question run had 31 correct answers and 6 clean refusals.

## Limitations
- Answers are only as good as the retrieved passages. The model is told to say when the sources do not contain the answer.
- Answer quality was judged by one person, on 12 questions per model at first and then on 32 in-scope and 6 out-of-scope questions for Ollama (200 and 400 words) and OpenRouter (200 words), with no scoring metric.
- Only two embedding models were compared (all-MiniLM-L6-v2 and bge-small-en-v1.5).
- The evaluation questions were written while reading the pages, so they share wording with them, which favours keyword matching.
- With 400-word chunks the LLM was run on 12 questions per backend and, for Ollama only, on 32 + 6 questions. The OpenRouter 400-word version of the larger check is not done.
- The OpenRouter runs used a free preview model. The first had a 400-token cap, and an earlier attempt hit rate limits (HTTP 429); later runs used a 1,500-token cap.
- This is a demo built on public data. It is not medical advice.

## How this was built
I built this project with Claude Code (Anthropic's AI coding assistant) helping with implementation: much of the code, the tests and the first drafts of the docs were written with it, and I reviewed the changes and ran everything myself. The parts that need human judgement were done by me:
- **The evaluation set.** I wrote `eval/eval_questions.csv` (51 questions) and `eval/out_of_scope_questions.csv` by hand, so they stay independent of the system being tested.
- **The answer-quality check.** I read every answer from the two LLMs and marked it by hand against the source pages (see `docs/evaluation.md`). I did the same for the later run with bge-retrieved chunks.
- **The chunk-level answer phrases.** I wrote all 51 phrases in `eval/answer_spans.csv` myself, by copying a short phrase from the answering sentence on each page. Claude produced a set of candidate phrases for 30 of the questions as a suggestion, but I did not use them.
- **The results.** Every number in this README comes from a real run saved in `results/`. Nothing is estimated.

## Data
Use public pages only, and check the licence (many GOV.UK pages are under the Open Government Licence). Do not commit raw data.

Exception: `data/chunks.jsonl` (the page text split into chunks) and `data/index.faiss` were committed once, in November 2026, so that an online demo can use them. They are not updated automatically, so they may differ from the current GOV.UK pages. The raw pages in `data/raw/` are not committed.

Contains public sector information licensed under the Open Government Licence v3.0.
