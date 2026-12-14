"""Include the same bundled environment regressions in repository discovery."""
import importlib.util
from pathlib import Path

source = Path(__file__).resolve().parents[1] / "scripts/tests/test_layered_environment.py"
spec = importlib.util.spec_from_file_location("bundled_environment_tests", source)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
LayeredEnvironmentTests = module.LayeredEnvironmentTests
