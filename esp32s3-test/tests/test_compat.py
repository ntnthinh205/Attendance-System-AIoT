"""Keep the documented legacy discovery command running the canonical test suite."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def load_tests(loader, tests, pattern):
    return loader.discover(str(ROOT / 'tests'), pattern=pattern or 'test*.py', top_level_dir=str(ROOT))
