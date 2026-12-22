import hashlib
import json
import urllib.request
from pathlib import Path

import config


def load_questions(path=config.QUESTIONS_FILE):
    questions = []
    seen_ids = set()
    with open(path, encoding="utf-8") as question_file:
        for line_number, line in enumerate(question_file, start=1):
            if not line.strip():
                continue
            question = json.loads(line)
            if not {"id", "question", "answer"}.issubset(question):
                raise ValueError(f"Question line {line_number} is missing required fields.")
            if question["id"] in seen_ids:
                raise ValueError(f"Duplicate question id: {question['id']}")
            seen_ids.add(question["id"])
            questions.append(question)
    if not questions:
        raise ValueError(f"No questions found in {path}")
    return questions


def question_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def candidate_set_hash(candidates):
    content = [
        [candidate["candidate_id"], candidate["text"], candidate["answer"]]
        for candidate in candidates
    ]
    encoded = json.dumps(content, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def extract_answer(text):
    for line in reversed(text.splitlines()):
        if line.strip().lower().startswith("answer:"):
            return line.split(":", 1)[1].strip()
    return text.strip()


def request_model(prompt, seed):
    if not config.API_KEY:
        raise RuntimeError("Set OPENAI_API_KEY before generating candidates.")

    payload = {
        "model": config.MODEL_NAME,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": config.TEMPERATURE,
        "max_tokens": config.MAX_TOKENS,
        "seed": seed,
    }
    request = urllib.request.Request(
        config.API_BASE_URL.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + config.API_KEY,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        data = json.loads(response.read().decode("utf-8"))

    usage = data.get("usage", {})
    if "prompt_tokens" not in usage or "completion_tokens" not in usage:
        raise RuntimeError("The model response did not report actual token usage.")
    text = data["choices"][0]["message"]["content"]
    if not isinstance(text, str) or not text.strip():
        raise RuntimeError("The model returned an empty answer.")
    return text.strip(), int(usage["prompt_tokens"]), int(usage["completion_tokens"])


def generate_candidates(question_id, question_text, count=None, seed=config.RANDOM_SEED):
    count = count or config.CANDIDATES_PER_QUESTION
    candidates = []
    prompt = (
        "Reason briefly about the question, then end with one line in the form "
        "'Answer: ...'.\n\nQuestion:\n" + question_text
    )
    for index in range(count):
        text, input_tokens, output_tokens = request_model(
            prompt, seed + index
        )
        candidates.append(
            {
                "candidate_id": f"{question_id}-c{index}",
                "text": text,
                "answer": extract_answer(text),
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
            }
        )
    return candidates


def generate_candidate_sets(questions, path=config.CANDIDATES_FILE):
    if not config.API_KEY:
        raise RuntimeError("Set OPENAI_API_KEY before generating candidates.")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(f"{path} exists; use --reuse-candidates or choose another path.")

    records = []
    for question_index, question in enumerate(questions):
        candidates = generate_candidates(
            question["id"],
            question["question"],
            seed=config.RANDOM_SEED + question_index,
        )
        records.append(
            {
                "question_id": question["id"],
                "question_hash": question_hash(question["question"]),
                "candidate_set_hash": candidate_set_hash(candidates),
                "token_consumption": sum(
                    item["input_tokens"] + item["output_tokens"] for item in candidates
                ),
                "candidates": candidates,
            }
        )

    with path.open("x", encoding="utf-8") as candidate_file:
        for record in records:
            candidate_file.write(json.dumps(record, ensure_ascii=False) + "\n")
    return records


def load_candidate_sets(questions, path=config.CANDIDATES_FILE):
    records = load_candidate_records(path)
    by_id = {record["question_id"]: record for record in records}
    if len(by_id) != len(records):
        raise ValueError("Candidate file contains duplicate question IDs.")

    selected_records = []
    for question in questions:
        record = by_id.get(question["id"])
        if record is None:
            raise ValueError(f"No saved candidates for question {question['id']}.")
        if record["question_hash"] != question_hash(question["question"]):
            raise ValueError(f"Question text changed for {question['id']}.")
        if len(record["candidates"]) != config.CANDIDATES_PER_QUESTION:
            raise ValueError(f"Wrong number of candidates for {question['id']}.")
        if record["candidate_set_hash"] != candidate_set_hash(record["candidates"]):
            raise ValueError(f"Candidate hash mismatch for {question['id']}.")
        selected_records.append(record)
    return selected_records


def load_candidate_records(path=config.CANDIDATES_FILE):
    records = []
    with open(path, encoding="utf-8") as candidate_file:
        for line in candidate_file:
            if line.strip():
                records.append(json.loads(line))
    if not records:
        raise ValueError(f"No candidate sets found in {path}")
    return records
