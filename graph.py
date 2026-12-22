import random
import re
from collections import Counter

import networkx as nx
import numpy as np

import config


def _text(candidate):
    if isinstance(candidate, str):
        return candidate
    return str(candidate.get("text", candidate.get("answer", "")))


def _candidate_id(candidate):
    return str(candidate["candidate_id"])


def _answer(candidate):
    return str(candidate.get("answer", candidate.get("text", "")))


def _normalized_answer(answer):
    return re.sub(r"\s+", " ", answer.strip().casefold())


def calculate_similarity_matrix(candidates):
    texts = [_text(candidate) for candidate in candidates]
    word_counts = [
        Counter(re.findall(r"\w+", text.casefold()))
        for text in texts
    ]
    vocabulary = sorted({word for counts in word_counts for word in counts})
    vectors = np.zeros((len(texts), len(vocabulary)), dtype=float)
    word_indexes = {word: index for index, word in enumerate(vocabulary)}

    for row, counts in enumerate(word_counts):
        for word, count in counts.items():
            vectors[row, word_indexes[word]] = count

    norms = np.linalg.norm(vectors, axis=1)
    similarities = np.zeros((len(texts), len(texts)), dtype=float)
    for left in range(len(texts)):
        similarities[left, left] = 1.0
        for right in range(left + 1, len(texts)):
            if norms[left] and norms[right]:
                score = float(
                    np.dot(vectors[left], vectors[right]) / (norms[left] * norms[right])
                )
            elif texts[left].casefold().strip() == texts[right].casefold().strip():
                score = 1.0
            else:
                score = 0.0
            similarities[left, right] = score
            similarities[right, left] = score
    return similarities


def calculate_similarity(candidate_a, candidate_b):
    return float(calculate_similarity_matrix([candidate_a, candidate_b])[0, 1])


def build_graph(candidates, similarities=None, threshold=None):
    threshold = (
        config.SIMILARITY_THRESHOLD if threshold is None else float(threshold)
    )
    if similarities is None:
        similarities = calculate_similarity_matrix(candidates)
    similarities = np.asarray(similarities, dtype=float)
    count = len(candidates)
    if similarities.shape != (count, count):
        raise ValueError("Similarity matrix size must match candidate count.")

    candidate_ids = [_candidate_id(candidate) for candidate in candidates]
    if len(set(candidate_ids)) != len(candidate_ids):
        raise ValueError("Candidate IDs must be unique.")

    graph = nx.Graph()
    for candidate in candidates:
        graph.add_node(
            _candidate_id(candidate),
            text=_text(candidate),
            answer=_answer(candidate),
        )
    for left in range(count):
        for right in range(left + 1, count):
            similarity = float(similarities[left, right])
            if similarity >= threshold:
                graph.add_edge(
                    candidate_ids[left],
                    candidate_ids[right],
                    weight=similarity,
                )
    return graph


def calculate_scores(candidate_graph, method="weighted_degree"):
    if candidate_graph.number_of_nodes() == 0:
        return {}
    if method == "weighted_degree":
        return {
            node: float(score)
            for node, score in candidate_graph.degree(weight="weight")
        }
    if method == "degree_centrality":
        return nx.degree_centrality(candidate_graph)
    if method == "pagerank":
        nodes = sorted(candidate_graph.nodes())
        scores = {node: 1.0 / len(nodes) for node in nodes}
        damping = 0.85
        for _ in range(100):
            next_scores = {
                node: (1.0 - damping) / len(nodes)
                for node in nodes
            }
            dangling_score = sum(
                scores[node]
                for node in nodes
                if sum(
                    candidate_graph[node][neighbor].get("weight", 1.0)
                    for neighbor in candidate_graph.neighbors(node)
                ) == 0
            )
            for node in nodes:
                total_weight = sum(
                    candidate_graph[node][neighbor].get("weight", 1.0)
                    for neighbor in candidate_graph.neighbors(node)
                )
                if total_weight == 0:
                    continue
                for neighbor in candidate_graph.neighbors(node):
                    weight = candidate_graph[node][neighbor].get("weight", 1.0)
                    next_scores[neighbor] += (
                        damping * scores[node] * weight / total_weight
                    )
            for node in nodes:
                next_scores[node] += damping * dangling_score / len(nodes)
            difference = sum(
                abs(next_scores[node] - scores[node]) for node in nodes
            )
            scores = next_scores
            if difference < 1e-8:
                break
        return scores
    raise ValueError(f"Unknown graph scoring method: {method}")


def _choose_highest(scores):
    return sorted(scores, key=lambda candidate_id: (-scores[candidate_id], candidate_id))[0]


def select_candidate(
    candidates,
    method,
    seed=config.RANDOM_SEED,
    visible_scores=None,
    similarities=None,
    candidate_graph=None,
):
    if not candidates:
        return {
            "method": method,
            "selected_candidate_id": None,
            "scores": {},
            "verification_cost": 0,
        }

    ids = [_candidate_id(candidate) for candidate in candidates]
    if len(set(ids)) != len(ids):
        raise ValueError("Candidate IDs must be unique.")

    verification_cost = 0
    if method == "C1":
        selected = candidates[0]
        scores = {candidate_id: float(index == 0) for index, candidate_id in enumerate(ids)}
    elif method == "C2":
        selected = random.Random(seed).choice(candidates)
        scores = {candidate_id: float(candidate_id == selected["candidate_id"]) for candidate_id in ids}
    elif method == "C3":
        counts = Counter(_normalized_answer(_answer(candidate)) for candidate in candidates)
        candidate_scores = {
            _candidate_id(candidate): float(counts[_normalized_answer(_answer(candidate))])
            for candidate in candidates
        }
        selected_id = _choose_highest(candidate_scores)
        selected = next(candidate for candidate in candidates if _candidate_id(candidate) == selected_id)
        scores = candidate_scores
    elif method == "C4":
        if similarities is None:
            similarities = calculate_similarity_matrix(candidates)
        scores = {
            ids[index]: float(sum(similarities[index]) - similarities[index, index])
            for index in range(len(candidates))
        }
        selected_id = _choose_highest(scores)
        selected = next(candidate for candidate in candidates if _candidate_id(candidate) == selected_id)
    elif method in {"C5", "C6", "degree_centrality", "pagerank"}:
        if candidate_graph is None:
            candidate_graph = build_graph(candidates, similarities)
        scoring_method = "weighted_degree" if method in {"C5", "C6"} else method
        graph_scores = calculate_scores(candidate_graph, scoring_method)
        if method != "C6":
            selected_id = _choose_highest(graph_scores)
            selected = next(candidate for candidate in candidates if _candidate_id(candidate) == selected_id)
            scores = graph_scores
        else:
            shortlist = sorted(
                graph_scores,
                key=lambda candidate_id: (-graph_scores[candidate_id], candidate_id),
            )[: config.VERIFICATION_SHORTLIST_SIZE]
            if visible_scores is None:
                raise ValueError("C6 requires permitted visible-verifier scores.")
            if any(candidate_id not in visible_scores for candidate_id in shortlist):
                raise ValueError("Visible-verifier scores are missing for the graph shortlist.")
            visible_scores = {key: float(value) for key, value in visible_scores.items()}
            selected_id = sorted(
                shortlist,
                key=lambda candidate_id: (-visible_scores[candidate_id], candidate_id),
            )[0]
            selected = next(candidate for candidate in candidates if _candidate_id(candidate) == selected_id)
            scores = {candidate_id: visible_scores[candidate_id] for candidate_id in shortlist}
            verification_cost = len(shortlist)
    else:
        raise ValueError(f"Unknown selection method: {method}")

    return {
        "method": method,
        "selected_candidate_id": _candidate_id(selected),
        "scores": scores,
        "verification_cost": verification_cost,
    }
