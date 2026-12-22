import csv
import re
from pathlib import Path


CSV_FIELDS = [
    "question_id",
    "method",
    "num_candidates",
    "selected_candidate_id",
    "correct",
    "token_consumption",
    "selection_time",
    "verification_cost",
]


def normalize_answer(answer):
    return re.sub(r"\s+", " ", str(answer).strip().casefold())


def answer_is_correct(candidate, expected_answer):
    actual = normalize_answer(candidate.get("answer", candidate.get("text", "")))
    accepted = expected_answer if isinstance(expected_answer, list) else [expected_answer]
    return any(actual == normalize_answer(answer) for answer in accepted)


def evaluate_selection(
    question,
    candidates,
    selection,
    token_consumption,
    selection_time,
):
    selected_id = selection["selected_candidate_id"]
    selected = next(
        (candidate for candidate in candidates if candidate["candidate_id"] == selected_id),
        None,
    )
    if selected is None:
        raise ValueError(f"Selected candidate does not exist: {selected_id}")
    return {
        "question_id": question["id"],
        "method": selection["method"],
        "num_candidates": len(candidates),
        "selected_candidate_id": selected_id,
        "correct": answer_is_correct(selected, question["answer"]),
        "token_consumption": token_consumption,
        "selection_time": selection_time,
        "verification_cost": selection["verification_cost"],
    }


def evaluate_oracle(question, candidates, token_consumption):
    # This is an upper-bound metric, not a candidate-selection method.
    return {
        "question_id": question["id"],
        "method": "Oracle (upper bound)",
        "num_candidates": len(candidates),
        "selected_candidate_id": "",
        "correct": any(
            answer_is_correct(candidate, question["answer"])
            for candidate in candidates
        ),
        "token_consumption": token_consumption,
        "selection_time": 0.0,
        "verification_cost": 0,
    }


def save_results(rows, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as result_file:
        writer = csv.DictWriter(result_file, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def load_results(path):
    with open(path, newline="", encoding="utf-8") as result_file:
        rows = list(csv.DictReader(result_file))
    if not rows:
        raise ValueError(f"No experiment results in {path}")
    for row in rows:
        row["correct"] = row["correct"].strip().lower() == "true"
        for field in ("num_candidates", "token_consumption", "verification_cost"):
            row[field] = int(row[field])
        row["selection_time"] = float(row["selection_time"])
    return rows


def summarize_results(rows):
    grouped = {}
    for row in rows:
        grouped.setdefault(row["method"], []).append(row)
    baseline = (
        sum(row["correct"] for row in grouped["C1"]) / len(grouped["C1"])
        if grouped.get("C1")
        else None
    )
    summary = {}
    for method, method_rows in grouped.items():
        accuracy = sum(row["correct"] for row in method_rows) / len(method_rows)
        summary[method] = {
            "accuracy": accuracy,
            "average_tokens": sum(row["token_consumption"] for row in method_rows)
            / len(method_rows),
            "average_selection_time": sum(row["selection_time"] for row in method_rows)
            / len(method_rows),
            "average_verification_cost": sum(
                row["verification_cost"] for row in method_rows
            )
            / len(method_rows),
            "improvement_percentage_points": (
                None if baseline is None else (accuracy - baseline) * 100
            ),
        }
    return summary
