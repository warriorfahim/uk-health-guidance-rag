# UK Health Guidance RAG Demo

Ask a question about public UK health guidance and get an answer built only from the retrieved passages, with its sources shown. This is a small semantic search and retrieval-augmented question answering (RAG) demo.

> Personal project, not affiliated with or endorsed by UKHSA. Built on public data. **Not medical advice.** Work in progress.

**Example** (local Ollama `qwen2.5:7b`, run on 24 November 2026)

> **Q:** Who is most at risk of catching measles at the moment?
>
> **A:** People aged 30 and under who did not receive 2 doses of MMR vaccine as children are most at risk of catching measles now. [2]
>
> Source [2]: `mmr-catchup-programme-diagnosis-case-management-and-advice.txt`

## Key results

Tested on 51 hand-written questions over 32 GOV.UK pages, with 200-word chunks unless stated.

| Embedding model | Chunk size (words) | Right page in top 3 | Answering passage in top 3 |
|---|---|---|---|
| all-MiniLM-L6-v2 (first baseline) | 200 | 0.98 | 0.88 |
| **bge-small-en-v1.5 (current default)** | **200** | **1.00** | **0.90** |
| bge-small-en-v1.5 | 400 | 1.00 | 0.96 |

- **Finding the right page is not enough.** With MiniLM, the measles question above retrieved the right page but not the passage holding the answer, and Ollama answered it wrongly. With bge, the passage was retrieved and the answer was correct.
- **Better retrieval did not clearly mean better answers.** 400-word chunks found the answering passage more often, but got 30 of 32 answers correct against 31 at 200 words. I had decided in advance that 400 words needed at least 3 more correct answers to become the default, so 200 stayed.
- **Setting the pass mark first helped.** Combining keyword and embedding search looked much better for the top result, but missed its target for the top 3, which is what the app sends to the LLM.

**Answer quality**, marked by hand against the page text. Each run used 32 questions the pages can answer and 6 they cannot, with bge retrieval.

| | Ollama, 200 words | Ollama, 400 words | OpenRouter (free model), 200 words |
|---|---|---|---|
| Answerable questions marked correct (of 32) | 31 | 30 (2 partly) | 31 |
| Unanswerable questions refused cleanly (of 6) | 4 | 5 | 6 |

This is one run each with one marker: a spot check, not a benchmark. Full results and failure analysis are in [`docs/evaluation.md`](docs/evaluation.md).

## Quick start

You need Python 3.10 or later (CI uses 3.12).

```bash
git clone https://github.com/warriorfahim/uk-health-guidance-rag.git
cd uk-health-guidance-rag
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt
pip install -e .
```

For answers from a local model, install [Ollama](https://ollama.com), then:

```bash
ollama pull qwen2.5:7b
streamlit run app.py
```

The repository includes the search data, so there is nothing to build. The first run downloads the embedding model. Without an LLM, the app still shows the sources and the prompt it would have sent. Answers on CPU can take a while.

## How it works

1. Public GOV.UK pages are saved as plain text and split into overlapping chunks (200 words, 40 shared with the next).
2. Each chunk is embedded with `BAAI/bge-small-en-v1.5` and stored in a FAISS index.
3. Your question retrieves the 3 closest chunks.
4. An LLM is asked to answer using only those chunks, cite them, and say when they do not contain the answer.

There is also an HTTP API (FastAPI, with a Docker image) and optional keyword or hybrid search for experiments. Design decisions are in [`docs/architecture.md`](docs/architecture.md).

## Limitations

- Answers are only as good as the retrieved passages.
- One person judged answer quality, on small samples, with no scoring metric.
- Only two embedding models were compared.
- The questions were written while reading the pages, so they share wording with them, which favours keyword matching.
- With 400-word chunks, the larger answer check was run with Ollama only, not OpenRouter.
- The OpenRouter runs used a free preview model. An earlier attempt hit rate limits, and the first run used a shorter reply cap than later runs.

## Reference

<details>
<summary><b>Choosing the LLM</b></summary>

Set `LLM_BACKEND`, or use the selector in the app's sidebar.

| Backend | What you need | Notes |
|---|---|---|
| `ollama` (default) | Ollama running locally | Data stays on your machine. Override with `OLLAMA_MODEL` or `OLLAMA_URL` (default `http://localhost:11434`). |
| `openrouter` | `OPENROUTER_API_KEY` | Questions and retrieved text go to OpenRouter and its model provider. Override the model with `OPENROUTER_MODEL`. |
| `none` | Nothing | Shows the prompt and sources only. |
| `hf` | `HF_TOKEN` and a paid Hugging Face subscription | Not supported or maintained. Override the model with `HF_MODEL`. |

For OpenRouter in PowerShell:

```powershell
$env:LLM_BACKEND = "openrouter"
$env:OPENROUTER_API_KEY = "sk-or-..."
streamlit run app.py
```

The default OpenRouter model is `baidu/ernie-5.5-flash-preview:free`. Free preview models change, so check the ID on openrouter.ai/models. They can also be rate limited (HTTP 429). Replies are capped at 1,500 tokens with OpenRouter and 400 otherwise.

If the chosen backend is not usable, the app shows the prompt instead of an answer. If a call to a working backend fails, it shows the error. Questions are limited to 500 characters.

**Public demo mode:** `PUBLIC_DEMO=1` makes the app use OpenRouter only, hides the selector and shows a notice about third-party processing. It still needs `OPENROUTER_API_KEY`.
</details>

<details>
<summary><b>API and Docker</b></summary>

After the quick start install:

```bash
uvicorn ragdemo.api:app          # interactive docs at http://127.0.0.1:8000/docs
```

- `GET /health` says the process is up.
- `POST /ask` takes `{"question": "...", "k": 3}` and returns `answer`, `llm_used` and the numbered `sources`. If no LLM is usable, `answer` is null and the sources are still returned.
- The server's `LLM_BACKEND` setting chooses the LLM.

With Docker, using OpenRouter. Set `OPENROUTER_API_KEY` in your terminal first. The image does not contain the data, so it is mounted.

```bash
docker build -t uk-health-rag .
docker run --rm -p 127.0.0.1:8000:8000 -v "${PWD}/data:/app/data:ro" -e LLM_BACKEND=openrouter -e OPENROUTER_API_KEY uk-health-rag
```

The image was built and run in GitHub Codespaces on 26 November 2026 with OpenRouter, and checked with one question. It has not been tested with Ollama or deployed publicly. The service has no authentication or rate limiting, so keep it on your own machine until those are added.
</details>

<details>
<summary><b>Rebuilding the data</b></summary>

This overwrites the included `data/chunks.jsonl` and `data/index.faiss`.

```bash
python -m ragdemo.fetch fetch       # downloads the pages listed in data/sources.txt to data/raw/
python -m ragdemo.ingest            # writes data/chunks.jsonl
python -m ragdemo.index             # writes data/index.faiss
```

You can also add your own `.txt` files to `data/raw/` (one per page; the file name is the source id).

`ragdemo.fetch` uses only the standard library and two free GOV.UK APIs:

- `discover` searches for pages and writes their paths to `data/sources.txt`, **replacing the curated list**. Options: `--org`, `--doc-type` (repeatable), `--query`, `--count`, `--out`.
- `fetch` downloads each listed page and writes `data/raw/manifest.csv` (source, title, url, updated, licence). Options: `--sources`, `--raw-dir`.

Pages under 100 words and failed requests are skipped and listed at the end. Requests are throttled. The manifest records the licence as OGL v3.0; check each page's own licence before relying on it.
</details>

<details>
<summary><b>Running the evaluation</b></summary>

```bash
python -m ragdemo.evaluate          # is the right page in the top 1, 3, 5?
python -m ragdemo.evaluate --misses # also lists questions missed in the top 5
python -m ragdemo.chunk_check       # is the answering passage in the top k?
python -m ragdemo.answer_check --out results/answer_check_new.md   # needs an LLM
```

`index`, `evaluate`, `chunk_check` and `answer_check` accept `--model`, `--chunks` and `--index`. All but `index` also accept `--query-prefix` and `--mode`. For example, to compare with MiniLM using a separate index file:

```bash
python -m ragdemo.index --model sentence-transformers/all-MiniLM-L6-v2 --index data/index_minilm.faiss
python -m ragdemo.evaluate --model sentence-transformers/all-MiniLM-L6-v2 --index data/index_minilm.faiss
python -m ragdemo.chunk_check --model sentence-transformers/all-MiniLM-L6-v2 --index data/index_minilm.faiss
```

The app always uses the default model, chunks and index. If you change the default model, rebuild `data/index.faiss`: both models give 384-dimensional vectors, so a mismatch would not raise an error.
</details>

<details>
<summary><b>Project layout</b></summary>

```
src/ragdemo/   fetch, chunking, ingest, index, retrieve, hybrid, answer, llm, service, api, evaluate, chunk_check, answer_check
app.py         Streamlit interface
tests/         unit tests (run in CI, no model downloads needed)
data/          sources.txt, chunks.jsonl, index.faiss; raw pages in data/raw/ are not committed
eval/          questions, out-of-scope questions and hand-written answer phrases
results/       saved output of real runs
docs/          architecture.md and evaluation.md
.github/       CI workflow (tests and lint on every push and pull request)
```
</details>

## How this was built

I built this project with Claude Code (Anthropic's AI coding assistant) helping with implementation: much of the code, the tests and the first drafts of the docs were written with it, and I reviewed the changes and ran everything myself. The parts that need human judgement were done by me:

- **The evaluation set.** I wrote `eval/eval_questions.csv` (51 questions) and `eval/out_of_scope_questions.csv` by hand, so they stay independent of the system being tested.
- **The answer-quality check.** I read every answer from the two LLMs and marked it by hand against the source pages (see `docs/evaluation.md`). I did the same for the later run with bge-retrieved chunks.
- **The chunk-level answer phrases.** I wrote all 51 phrases in `eval/answer_spans.csv` myself, by copying a short phrase from the answering sentence on each page. Claude produced a set of candidate phrases for 30 of the questions as a suggestion, but I did not use them.
- **The results.** Every number in this README comes from a real run saved in `results/`. Nothing is estimated.

## Data and licence

Use public pages only, and check the licence (many GOV.UK pages are under the Open Government Licence). Do not commit raw data.

Exception: `data/chunks.jsonl` (the page text split into chunks) and `data/index.faiss` were committed once, in November 2026, so that an online demo can use them. They are not updated automatically, so they may differ from the current GOV.UK pages. The raw pages in `data/raw/` are not committed.

Contains public sector information licensed under the Open Government Licence v3.0.
