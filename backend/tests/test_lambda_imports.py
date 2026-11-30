import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def test_lambda_handler_imports_without_web_dependencies():
    """The Lambda zip ships only core dependencies; block the API extras and import it."""
    blocked = ["fastapi", "starlette", "uvicorn", "multipart", "alembic"]
    code = (
        "import sys\n"
        + "".join(f"sys.modules[{name!r}] = None\n" for name in blocked)
        + "import app.lambda_handler\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
