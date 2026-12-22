from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx

import config
import evaluate
import generate
import graph


def _accuracy(rows, method):
    matches = [row for row in rows if row["method"] == method]
    if not matches:
        return None
    return sum(row["correct"] for row in matches) / len(matches)


def plot_candidate_graph(candidates, selected_id, path, title):
    candidate_graph = graph.build_graph(candidates)
    positions = nx.spring_layout(candidate_graph, seed=config.RANDOM_SEED)
    colors = [
        "#E45756" if node == selected_id else "#4C78A8"
        for node in candidate_graph.nodes
    ]
    plt.figure(figsize=(7, 5))
    nx.draw_networkx(
        candidate_graph,
        positions,
        labels={
            node: node + (" *" if node == selected_id else "")
            for node in candidate_graph.nodes
        },
        node_color=colors,
        node_size=1000,
        font_size=8,
    )
    edge_labels = {
        (left, right): f"{data['weight']:.2f}"
        for left, right, data in candidate_graph.edges(data=True)
    }
    if edge_labels:
        nx.draw_networkx_edge_labels(candidate_graph, positions, edge_labels=edge_labels)
    plt.title(title)
    plt.axis("off")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    plt.tight_layout()
    plt.savefig(path, dpi=160)
    plt.close()


def plot_results(results_path=config.RESULTS_FILE, candidates_path=config.CANDIDATES_FILE):
    rows = evaluate.load_results(results_path)
    summary = evaluate.summarize_results(rows)
    for method in ("C5", "C6"):
        if method not in summary:
            raise ValueError("Plotting the verification comparison requires C5 and C6 results.")

    methods = [method for method in ("C1", "C2", "C3", "C4", "C5", "C6") if method in summary]
    if "Oracle (upper bound)" in summary:
        methods.append("Oracle (upper bound)")
    config.FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    figure, axis = plt.subplots(figsize=(8, 5))
    scores = [summary[method]["accuracy"] for method in methods]
    colors = [
        "#F2CF5B" if method == "Oracle (upper bound)" else "#4C78A8"
        for method in methods
    ]
    axis.bar(methods, scores, color=colors)
    axis.set(title="Accuracy by selection method", ylabel="Accuracy", ylim=(0, 1))
    figure.tight_layout()
    figure.savefig(config.FIGURES_DIR / "accuracy.png", dpi=160)
    plt.close(figure)

    candidate_records = generate.load_candidate_records(candidates_path)
    example = candidate_records[0]
    selected_rows = [
        row for row in rows
        if row["question_id"] == example["question_id"] and row["method"] == "C5"
    ]
    selected_id = selected_rows[0]["selected_candidate_id"] if selected_rows else None
    plot_candidate_graph(
        example["candidates"],
        selected_id,
        config.FIGURES_DIR / "candidate_graph.png",
        f"Candidate similarity graph: {example['question_id']}",
    )

    figure, axis = plt.subplots(figsize=(7, 5))
    for method in methods:
        axis.scatter(
            summary[method]["average_tokens"],
            summary[method]["accuracy"],
            label=method,
        )
        axis.annotate(
            method,
            (summary[method]["average_tokens"], summary[method]["accuracy"]),
            xytext=(4, 4),
            textcoords="offset points",
        )
    axis.set(
        title="Accuracy versus token consumption",
        xlabel="Average input + output tokens per question",
        ylabel="Accuracy",
        ylim=(0, 1),
    )
    axis.legend()
    figure.tight_layout()
    figure.savefig(config.FIGURES_DIR / "accuracy_vs_tokens.png", dpi=160)
    plt.close(figure)

    figure, axis = plt.subplots(figsize=(6, 5))
    verification_methods = ["C5", "C6"]
    verification_scores = [summary[method]["accuracy"] for method in verification_methods]
    axis.bar(verification_methods, verification_scores, color=["#4C78A8", "#E45756"])
    axis.set(
        title="Graph selection and visible verification",
        ylabel="Accuracy",
        ylim=(0, 1),
    )
    figure.tight_layout()
    figure.savefig(config.FIGURES_DIR / "graph_vs_verification.png", dpi=160)
    plt.close(figure)
    print(f"Saved four figures to {config.FIGURES_DIR}")


if __name__ == "__main__":
    plot_results()
