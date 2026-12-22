import argparse
import time

import config
import evaluate
import generate
import graph
import plot


METHODS = ("C1", "C2", "C3", "C4", "C5", "C6")


def evaluate_candidate_set(question, candidate_record, seed=config.RANDOM_SEED):
    candidates = candidate_record["candidates"]
    if generate.candidate_set_hash(candidates) != candidate_record["candidate_set_hash"]:
        raise ValueError(f"Candidate set changed for {question['id']}.")
    token_consumption = sum(
        candidate["input_tokens"] + candidate["output_tokens"]
        for candidate in candidates
    )
    if token_consumption != candidate_record["token_consumption"]:
        raise ValueError(f"Token total mismatch for {question['id']}.")

    similarity_started = time.perf_counter()
    similarities = graph.calculate_similarity_matrix(candidates)
    similarity_time = time.perf_counter() - similarity_started
    graph_started = time.perf_counter()
    candidate_graph = graph.build_graph(candidates, similarities)
    graph_time = time.perf_counter() - graph_started

    rows = []
    for method in METHODS:
        started = time.perf_counter()
        selection = graph.select_candidate(
            candidates,
            method,
            seed=seed,
            visible_scores=question.get("visible_scores") if method == "C6" else None,
            similarities=similarities,
            candidate_graph=candidate_graph,
        )
        selection_time = time.perf_counter() - started
        if method == "C4":
            selection_time += similarity_time
        elif method in {"C5", "C6"}:
            selection_time += similarity_time + graph_time
        rows.append(
            evaluate.evaluate_selection(
                question,
                candidates,
                selection,
                token_consumption,
                selection_time,
            )
        )

    # The answer label is used only here, after every selector has returned.
    rows.append(evaluate.evaluate_oracle(question, candidates, token_consumption))
    return rows


def run_experiment(
    questions_path=config.QUESTIONS_FILE,
    candidates_path=config.CANDIDATES_FILE,
    results_path=config.RESULTS_FILE,
    limit=config.NUMBER_OF_QUESTIONS,
    reuse_candidates=False,
    generate_only=False,
):
    if limit < 1:
        raise ValueError("--limit must be at least one.")
    questions = generate.load_questions(questions_path)[:limit]
    if not generate_only:
        for question in questions:
            visible_scores = question.get("visible_scores", {})
            required_ids = {
                f"{question['id']}-c{index}"
                for index in range(config.CANDIDATES_PER_QUESTION)
            }
            if not isinstance(visible_scores, dict) or not required_ids.issubset(
                visible_scores
            ):
                raise ValueError(
                    f"C6 needs visible_scores for {question['id']}; "
                    "generate candidates first with --generate-only."
                )
    if reuse_candidates:
        candidate_records = generate.load_candidate_sets(questions, candidates_path)
    else:
        candidate_records = generate.generate_candidate_sets(
            questions, candidates_path
        )

    if generate_only:
        print(f"Saved candidates for {len(candidate_records)} questions.")
        print("Add permitted visible-verifier scores, then rerun with --reuse-candidates.")
        return []

    rows = []
    for question_index, (question, candidate_record) in enumerate(
        zip(questions, candidate_records)
    ):
        question_rows = evaluate_candidate_set(
            question, candidate_record, seed=config.RANDOM_SEED + question_index
        )
        rows.extend(question_rows)
        print(f"{question['id']}: evaluated {len(METHODS)} selectors and oracle.")

    evaluate.save_results(rows, results_path)
    print_summary(rows)
    return rows


def print_summary(rows):
    print("\nAccuracy and compute")
    for method, values in evaluate.summarize_results(rows).items():
        difference = values["improvement_percentage_points"]
        difference_text = "n/a" if difference is None else f"{difference:+.1f} pp"
        print(
            f"{method}: accuracy={values['accuracy']:.1%}, "
            f"change_vs_C1={difference_text}, "
            f"average_tokens={values['average_tokens']:.1f}, "
            f"average_selection_time={values['average_selection_time']:.6f}s, "
            f"verification_cost={values['average_verification_cost']:.1f}"
        )


def run_demo():
    question = {
        "id": "demo-1",
        "question": "What is two plus two?",
        "answer": "4",
        "visible_scores": {
            "demo-1-c0": 1,
            "demo-1-c1": 1,
            "demo-1-c2": 0,
            "demo-1-c3": 1,
            "demo-1-c4": 0,
        },
    }
    texts = [
        "Adding two and two gives four. Answer: 4",
        "Adding two and two gives four. Answer: 4",
        "Two plus two is five. Answer: 5",
        "Two and two make four. Answer: 4",
        "Two plus two is six. Answer: 6",
    ]
    candidates = [
        {
            "candidate_id": f"demo-1-c{index}",
            "text": text,
            "answer": text.rsplit("Answer:", 1)[1].strip(),
            "input_tokens": 0,
            "output_tokens": 0,
        }
        for index, text in enumerate(texts)
    ]
    candidate_record = {
        "question_id": question["id"],
        "candidate_set_hash": generate.candidate_set_hash(candidates),
        "token_consumption": 0,
        "candidates": candidates,
    }
    rows = evaluate_candidate_set(question, candidate_record)
    print("SYNTHETIC DEMO ONLY — these candidates are not research results.")
    print_summary(rows)

    graph_selection = next(row for row in rows if row["method"] == "C5")
    plot.plot_candidate_graph(
        candidates,
        graph_selection["selected_candidate_id"],
        config.FIGURES_DIR / "demo_candidate_graph.png",
        "Synthetic demo graph — not research evidence",
    )
    print(f"Saved labelled demo graph to {config.FIGURES_DIR / 'demo_candidate_graph.png'}")
    return rows


def main():
    parser = argparse.ArgumentParser(description="Compare selectors on one shared candidate set.")
    parser.add_argument("--demo", action="store_true", help="Run the offline synthetic demo.")
    parser.add_argument("--limit", type=int, default=config.NUMBER_OF_QUESTIONS)
    parser.add_argument("--reuse-candidates", action="store_true")
    parser.add_argument("--generate-only", action="store_true")
    parser.add_argument("--questions", default=str(config.QUESTIONS_FILE))
    parser.add_argument("--candidates", default=str(config.CANDIDATES_FILE))
    parser.add_argument("--results", default=str(config.RESULTS_FILE))
    arguments = parser.parse_args()

    if arguments.demo:
        run_demo()
    else:
        run_experiment(
            questions_path=arguments.questions,
            candidates_path=arguments.candidates,
            results_path=arguments.results,
            limit=arguments.limit,
            reuse_candidates=arguments.reuse_candidates,
            generate_only=arguments.generate_only,
        )


if __name__ == "__main__":
    main()
