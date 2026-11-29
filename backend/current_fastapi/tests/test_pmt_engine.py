"""Le moteur PMT de référence est unique et vit dans le frontend."""
import subprocess
from pathlib import Path

ENGINE_TEST = Path(__file__).resolve().parents[3] / "frontend" / "react" / "src" / "lib" / "pmt" / "engine.test.mjs"


def test_pmt_reference_engine_cases():
    completed = subprocess.run(
        ["node", str(ENGINE_TEST)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
