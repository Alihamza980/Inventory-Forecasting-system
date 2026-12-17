"""ML constants."""
from pathlib import Path

SAVED_MODELS_DIR = Path(__file__).resolve().parent / "saved_models"
ARTIFACT_PATH = SAVED_MODELS_DIR / "best_model.joblib"

TEST_DAYS = 60            # chronological hold-out window (max)
MIN_TOTAL_DAYS = 60       # minimum span of history needed to train
MIN_TRAIN_ROWS = 150
MAX_HORIZON = 90          # forecast days stored (7 / 30 / 90 are views of this)
HISTORY_WINDOW = 60       # days of history kept while forecasting recursively
RANDOM_STATE = 42
