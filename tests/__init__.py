"""Repository tests use package-qualified discovery to avoid bundled name collisions."""
from pathlib import Path
import sys

TESTS = Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS), str(TESTS.parent / "scripts")]
