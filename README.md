# Graph-Structured Reasoning

## Research Question

Can graph-based candidate selection improve reasoning accuracy compared with simpler selectors when every method receives the same candidate answers?

## Main Idea

Generate one fixed set of candidate answers for each question, then run each selector against that same set. A graph treats each answer as a node and links answers whose text is sufficiently similar.

The earlier [`graph_reasoning`](https://github.com/amirhoseinnaderali-pixel/graph_reasoning) project explored graphs of thought and text chunks for one signal-processing problem. It recorded graph structure, but not answer correctness. This project instead studies selection accuracy across a controlled candidate set.

## Graph Construction

Each answer is represented by a word-count vector. Similarity is cosine similarity:

`similarity(a, b) = (a · b) / (||a|| ||b||)`

For example, if candidate A has vector `(2, 1)` and candidate B has `(1, 1)`, their similarity is `3 / (sqrt(5) * sqrt(2))`, about `0.95`. The graph connects a pair when similarity is at least `0.75`; the edge weight is that similarity. The original experiment specifies cosine similarity and normalized embeddings, but its embedding provider was left unset, so this rewrite uses simple word counts and does not reproduce the original embeddings.

The graph selector scores each node by weighted degree: the sum of its edge weights. Degree centrality and PageRank are also available as exploratory scoring choices.

## Selection Methods

The original README and historical summary use these labels: **C1** first candidate; **C2** seeded random candidate; **C3** majority answer; **C4** highest total cosine similarity without a graph; **C5** graph weighted-degree selection; **C6** graph shortlist followed by selection using permitted visible-verifier scores. The oracle is an evaluation-only upper bound: it measures whether any candidate was correct and never selects a candidate.

The old `docs/methodology.md` numbers these conditions differently (and calls C6 an ablation group). This rewrite follows the labels in the original result table and records the inconsistency rather than treating the two schemes as equivalent.

## Experimental Setup

The repository does not contain question data or candidate outputs. The retained EXP-001 manifest is marked `UNFROZEN`, has zero tasks, and leaves the source and embedding provider unset. Supply a JSONL file via `QUESTIONS_FILE`; each row needs `id`, `question`, and hidden `answer` fields. To run C6, include `visible_scores`, keyed by candidate IDs such as `q1-c0`, from the originally permitted visible verifier. The hidden answer is used only after selection.

The model is called once per candidate, not once per selector. Generated candidates and provider-reported input/output tokens are saved in `results/candidates.jsonl` for reuse. `--reuse-candidates` skips generation. Since visible-verifier scores depend on generated candidates, a two-stage run can use `--generate-only`, add scores from the permitted visible verifier to the question file, then run with `--reuse-candidates`. Verification cost counts the shortlisted candidates scored; it is not a token estimate. `OPENAI_API_KEY` is read from the environment; generation can incur API charges.

## Results

These are historical reported accuracies, not measurements reproduced by this rewrite. The original task-level candidate files and accuracy CSVs were not found on the repository branches. The retained summary is [`results/tables/historical_experiment_summary.md`](results/tables/historical_experiment_summary.md).

| Historical condition | Accuracy |
|---|---:|
| C1 — First candidate | 55.0% |
| C2 — Seeded random | 54.5% |
| C3 — Consensus | 59.5% |
| C4 — Similarity ranking | 60.5% |
| C5 — Graph selection | 61.5% |
| C6 — Graph + verification | 71.0% |
| Oracle upper bound | 77.5% |

The reported graph-only difference is **+6.5 percentage points** (C5 − C1). The reported C6 − C5 difference is **+9.5 points**. That is a difference between the combined graph-plus-verification condition and graph-only selection; the experiment lacks a non-graph verification control, so it does not isolate a causal verifier effect. No statistical-significance claim is made here. New results are saved to `results/results.csv`; plots use only that file.

## How to Run

Install dependencies and provide a JSONL question file with an answer label that selectors never receive:

```bash
pip install -r requirements.txt
export QUESTIONS_FILE=/path/to/questions.jsonl
export OPENAI_API_KEY=your-key
python main.py --demo
python main.py --limit 5
python main.py --limit 100
python main.py --limit 100 --reuse-candidates
python main.py --limit 5 --generate-only
python plot.py
```

`--demo` is synthetic, runs offline, and does not write research result rows. Running the experiment uses real model calls.

## Limitations

Historical accuracy values are reported in project documentation but cannot be independently recomputed from public task-level runs. The benchmark manifest is unfrozen and no question set is bundled. Word-count vectors preserve the cosine formula but are not the unset sentence-embedding model from the original configuration. Evaluation uses normalized exact-answer matching, not execution of generated code. C6 needs supplied visible-verifier scores; the oracle is never an inference-time selector. The historical accuracy labels also conflict across original documents.

## References

- Project citation metadata: [`CITATION.cff`](CITATION.cff).
- Historical exploratory code and graph artifacts: [`graph_reasoning`](https://github.com/amirhoseinnaderali-pixel/graph_reasoning).
