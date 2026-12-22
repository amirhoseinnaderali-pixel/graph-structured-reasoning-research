import os
from pathlib import Path


ROOT = Path(__file__).resolve().parent

MODEL_NAME = os.getenv("MODEL_NAME", "gpt-4.1-mini")
API_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
API_KEY = os.getenv("OPENAI_API_KEY")
DATASET_NAME = os.getenv("DATASET_NAME", "user-provided JSONL questions")
QUESTIONS_FILE = Path(os.getenv("QUESTIONS_FILE", ROOT / "questions.jsonl"))

NUMBER_OF_QUESTIONS = 100
CANDIDATES_PER_QUESTION = 5
TEMPERATURE = 0.2
MAX_TOKENS = 800
SIMILARITY_THRESHOLD = 0.75
RANDOM_SEED = 42
VERIFICATION_SHORTLIST_SIZE = 2

OUTPUT_DIR = ROOT / "results"
CANDIDATES_FILE = OUTPUT_DIR / "candidates.jsonl"
RESULTS_FILE = OUTPUT_DIR / "results.csv"
FIGURES_DIR = OUTPUT_DIR / "figures"
