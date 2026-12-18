import os
import sys
import tempfile
from pathlib import Path

# Make the app modules (mutator, runner, fixer, ...) importable from tests/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Keep test runs out of the real stats.json.
os.environ["BLITZ_STATS_PATH"] = str(Path(tempfile.mkdtemp(prefix="blitz-stats-")) / "stats.json")

# Tests run unsandboxed unless a test asks for Docker explicitly.
os.environ.setdefault("BLITZ_SANDBOX", "off")
os.environ.setdefault("BLITZ_STREAM", "0")   # test fakes return plain (non-streamed) completions
