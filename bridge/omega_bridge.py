import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRIDGE = ROOT / "bridge"

COMMANDS = {
    "CHECK_PYTHON": ["python", "--version"],
    "CHECK_NODE": ["node", "--version"],
    "CHECK_GIT": ["git", "--version"],
    "BUILD_FRONTEND": ["npm", "run", "build"],
}

def execute(request):
    task_id = request["id"]
    action = request["action"]

    if action not in COMMANDS:
        raise ValueError("Nepovolena operace")

    if not isinstance(task_id, str) or not task_id.isalnum():
        raise ValueError("Neplatne ID")

    cwd = ROOT / "frontend" if action == "BUILD_FRONTEND" else ROOT

    start = time.monotonic()

    try:
        result = subprocess.run(
            COMMANDS[action],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=300,
            stdin=subprocess.DEVNULL,
        )
        code = result.returncode
        output = (result.stdout + result.stderr)[-12000:]
    except (OSError, subprocess.TimeoutExpired) as exc:
        code = -1
        output = str(exc)

    report = {
        "id": task_id,
        "action": action,
        "exit_code": code,
        "duration_seconds": round(time.monotonic() - start, 3),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "output": output,
    }

    path = BRIDGE / "results" / f"{task_id}.json"
    path.write_text(json.dumps(report, indent=2))

    print(json.dumps(report, indent=2))

def main():
    for path in sorted((BRIDGE / "requests").glob("*.json")):
        try:
            request = json.loads(path.read_text())
            if path.stem != request["id"]:
                raise ValueError("ID nesouhlasi")
            if (BRIDGE / "results" / path.name).exists():
                continue
            execute(request)
        except (ValueError, KeyError, TypeError) as exc:
            print(f"Chyba pozadavku {path.name}: {exc}")

if __name__ == "__main__":
    main()
