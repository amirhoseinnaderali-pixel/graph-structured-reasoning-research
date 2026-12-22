import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import config
import evaluate
import generate
import graph
import main
import plot


def candidates_with_answers(answers):
    return [
        {
            "candidate_id": candidate_id,
            "text": text,
            "answer": answer,
            "input_tokens": 2,
            "output_tokens": 3,
        }
        for candidate_id, text, answer in answers
    ]


class ProjectTests(unittest.TestCase):
    def test_cosine_similarity_and_identical_answers(self):
        self.assertAlmostEqual(graph.calculate_similarity("red red blue", "red blue"), 0.948683, places=5)
        self.assertAlmostEqual(graph.calculate_similarity("same answer", "same answer"), 1.0)
        self.assertEqual(graph.calculate_similarity("", "different"), 0.0)

    def test_graph_threshold_duplicates_and_disconnected_nodes(self):
        candidates = candidates_with_answers(
            [
                ("a", "same words here", "yes"),
                ("b", "same words here", "yes"),
                ("c", "completely separate", "no"),
            ]
        )
        candidate_graph = graph.build_graph(candidates, threshold=0.99)
        self.assertTrue(candidate_graph.has_edge("a", "b"))
        self.assertFalse(candidate_graph.has_edge("a", "c"))
        self.assertEqual(set(graph.calculate_scores(candidate_graph)), {"a", "b", "c"})
        for scoring_method in ("degree_centrality", "pagerank"):
            self.assertEqual(
                set(graph.calculate_scores(candidate_graph, scoring_method)),
                {"a", "b", "c"},
            )

    def test_empty_and_single_candidate_cases(self):
        empty_graph = graph.build_graph([])
        self.assertEqual(empty_graph.number_of_nodes(), 0)
        self.assertEqual(graph.calculate_scores(empty_graph), {})
        self.assertIsNone(graph.select_candidate([], "C5")["selected_candidate_id"])

        one = candidates_with_answers([("only", "one candidate", "yes")])
        self.assertEqual(graph.select_candidate(one, "C5")["selected_candidate_id"], "only")

    def test_tied_scores_are_deterministic(self):
        candidates = candidates_with_answers(
            [("z", "separate z", "same"), ("a", "separate a", "same")]
        )
        self.assertEqual(graph.select_candidate(candidates, "C3")["selected_candidate_id"], "a")
        disconnected = graph.build_graph(candidates, threshold=1.1)
        selected = graph.select_candidate(candidates, "C5", candidate_graph=disconnected)
        self.assertEqual(selected["selected_candidate_id"], "a")
        self.assertEqual(
            graph.select_candidate(candidates, "C2", seed=9)["selected_candidate_id"],
            graph.select_candidate(candidates, "C2", seed=9)["selected_candidate_id"],
        )

    def test_all_methods_use_the_same_unmodified_candidate_set(self):
        candidates = candidates_with_answers(
            [
                ("c0", "answer one", "one"),
                ("c1", "answer one", "one"),
                ("c2", "answer two", "two"),
            ]
        )
        original_hash = generate.candidate_set_hash(candidates)
        similarities = graph.calculate_similarity_matrix(candidates)
        candidate_graph = graph.build_graph(candidates, similarities)
        visible_scores = {"c0": 1, "c1": 1, "c2": 0}
        for method in main.METHODS:
            selected = graph.select_candidate(
                candidates,
                method,
                seed=42,
                visible_scores=visible_scores,
                similarities=similarities,
                candidate_graph=candidate_graph,
            )
            self.assertIn(selected["selected_candidate_id"], {c["candidate_id"] for c in candidates})
            self.assertEqual(generate.candidate_set_hash(candidates), original_hash)

    def test_hidden_answer_is_not_given_to_selectors(self):
        candidates = candidates_with_answers([("q-c0", "public response", "public")])
        record = {
            "candidate_set_hash": generate.candidate_set_hash(candidates),
            "token_consumption": 5,
            "candidates": candidates,
        }
        question = {
            "id": "q",
            "question": "public question",
            "answer": "PRIVATE_HIDDEN_LABEL",
            "visible_scores": {"q-c0": 1},
        }
        passed_arguments = []

        def fake_select(candidate_list, method, **kwargs):
            passed_arguments.append((candidate_list, method, kwargs))
            return {
                "method": method,
                "selected_candidate_id": "q-c0",
                "scores": {},
                "verification_cost": 1 if method == "C6" else 0,
            }

        with patch.object(graph, "select_candidate", side_effect=fake_select):
            rows = main.evaluate_candidate_set(question, record)
        self.assertEqual(len(rows), 7)
        self.assertEqual(rows[-1]["selected_candidate_id"], "")
        self.assertTrue(all("PRIVATE_HIDDEN_LABEL" not in repr(args) for args in passed_arguments))
        self.assertIsNone(passed_arguments[0][2]["visible_scores"])
        self.assertEqual(passed_arguments[-1][2]["visible_scores"], question["visible_scores"])

    def test_candidates_can_be_saved_and_reused_without_model_calls(self):
        question = {
            "id": "q",
            "question": "PUBLIC QUESTION",
            "answer": "PRIVATE ANSWER",
        }
        prompts = []

        def fake_request(prompt, seed):
            self.assertNotIn(question["answer"], prompt)
            prompts.append(prompt)
            return "Short reasoning.\nAnswer: 4", 7, 3

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "candidates.jsonl"
            with patch.object(config, "API_KEY", "offline-test-key"), patch.object(
                generate, "request_model", side_effect=fake_request
            ):
                saved = generate.generate_candidate_sets([question], path)
                loaded = generate.load_candidate_sets([question], path)
            self.assertEqual(len(prompts), config.CANDIDATES_PER_QUESTION)
            self.assertEqual(saved, loaded)
            self.assertEqual(saved[0]["token_consumption"], 50)

    def test_main_reuses_saved_candidates_and_writes_all_rows(self):
        question = {
            "id": "q",
            "question": "public question",
            "answer": "4",
            "visible_scores": {f"q-c{index}": int(index == 0) for index in range(5)},
        }
        candidates = candidates_with_answers(
            [
                (f"q-c{index}", f"answer {index}", "4" if index == 0 else str(index))
                for index in range(5)
            ]
        )
        record = {
            "question_id": "q",
            "question_hash": generate.question_hash(question["question"]),
            "candidate_set_hash": generate.candidate_set_hash(candidates),
            "token_consumption": 25,
            "candidates": candidates,
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            questions_path = root / "questions.jsonl"
            candidates_path = root / "candidates.jsonl"
            results_path = root / "results.csv"
            questions_path.write_text(json.dumps(question) + "\n", encoding="utf-8")
            candidates_path.write_text(json.dumps(record) + "\n", encoding="utf-8")
            with patch.object(generate, "request_model", side_effect=AssertionError):
                rows = main.run_experiment(
                    questions_path,
                    candidates_path,
                    results_path,
                    limit=1,
                    reuse_candidates=True,
                )
            self.assertEqual(len(rows), 7)
            self.assertEqual(len(evaluate.load_results(results_path)), 7)

    def test_visible_scores_are_checked_before_generation(self):
        question = {"id": "q", "question": "question", "answer": "hidden"}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            questions_path = root / "questions.jsonl"
            questions_path.write_text(json.dumps(question) + "\n", encoding="utf-8")
            with patch.object(generate, "generate_candidate_sets") as generate_mock:
                with self.assertRaisesRegex(ValueError, "generate candidates first"):
                    main.run_experiment(
                        questions_path,
                        root / "candidates.jsonl",
                        root / "results.csv",
                        limit=1,
                    )
                generate_mock.assert_not_called()
                generate_mock.return_value = []
                self.assertEqual(
                    main.run_experiment(
                        questions_path,
                        root / "candidates.jsonl",
                        root / "results.csv",
                        limit=1,
                        generate_only=True,
                    ),
                    [],
                )
                self.assertFalse((root / "results.csv").exists())

    def test_csv_results_and_summary(self):
        row = {
            "question_id": "q",
            "method": "C1",
            "num_candidates": 2,
            "selected_candidate_id": "q-c0",
            "correct": True,
            "token_consumption": 12,
            "selection_time": 0.01,
            "verification_cost": 0,
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "results.csv"
            evaluate.save_results([row], path)
            with path.open(newline="", encoding="utf-8") as result_file:
                self.assertEqual(len(list(csv.DictReader(result_file))), 1)
            loaded = evaluate.load_results(path)
            self.assertEqual(evaluate.summarize_results(loaded)["C1"]["accuracy"], 1.0)

    def test_offline_demo_never_calls_model(self):
        with patch.object(generate, "request_model", side_effect=AssertionError):
            with patch.object(main.plot, "plot_candidate_graph"):
                rows = main.run_demo()
        self.assertEqual(len(rows), 7)
        self.assertEqual(rows[0]["method"], "C1")
        self.assertEqual(rows[-1]["method"], "Oracle (upper bound)")

    def test_plot_generation_from_csv(self):
        candidates = candidates_with_answers(
            [
                ("q-c0", "answer four", "four"),
                ("q-c1", "answer four", "four"),
            ]
        )
        methods = ["C1", "C2", "C3", "C4", "C5", "C6", "Oracle (upper bound)"]
        rows = [
            {
                "question_id": "q",
                "method": method,
                "num_candidates": 2,
                "selected_candidate_id": "" if method.startswith("Oracle") else "q-c0",
                "correct": method in {"C1", "C5", "C6", "Oracle (upper bound)"},
                "token_consumption": 10,
                "selection_time": 0.01,
                "verification_cost": 2 if method == "C6" else 0,
            }
            for method in methods
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            results_path = root / "results.csv"
            candidates_path = root / "candidates.jsonl"
            figures_path = root / "figures"
            evaluate.save_results(rows, results_path)
            candidates_path.write_text(
                json.dumps({"question_id": "q", "candidates": candidates}) + "\n",
                encoding="utf-8",
            )
            with patch.object(config, "FIGURES_DIR", figures_path):
                plot.plot_results(results_path, candidates_path)
            self.assertEqual(
                {path.name for path in figures_path.iterdir()},
                {
                    "accuracy.png",
                    "candidate_graph.png",
                    "accuracy_vs_tokens.png",
                    "graph_vs_verification.png",
                },
            )


if __name__ == "__main__":
    unittest.main()
