# Evaluation report

## Dataset

The synthetic evaluation set contains 40 questions across 10 synthetic equipment models. Each question has a ground-truth manual and one-based PDF page in `data/evaluation/ground_truth.json`. `data/evaluation/synthetic.pages.jsonl` contains the matching synthetic page text used to build a local test index.

## Metrics and method

- **Recall@3:** expected manual and page appear in the three highest-scoring results.
- **MRR:** reciprocal rank of the first result with the expected manual and page, averaged over questions.
- **Source accuracy@1:** top result has the expected manual and page.
- **Equipment-model filter accuracy:** all returned results match the requested model.
- **Retrieval latency:** elapsed time around query embedding and Chroma search.
- **End-to-end latency:** only collected when `--include-llm` is explicitly supplied; that option sends hosted Groq requests and may incur charges.
- **Groundedness:** requires a human reviewer to check each generated answer against the cited excerpt, including safety wording. No automatic groundedness score is claimed.

## Results

**Not run.** Python, Tesseract, and project dependencies are not installed in the current workspace, and no real PDF manuals are present. This report intentionally contains no fabricated scores. Run `scripts/evaluate_retrieval.py` after indexing the synthetic corpus to produce `data/evaluation/results.json` with measured retrieval metrics.
