"""OMEGA quiet bridge: read-only diagnostics only; no arbitrary commands."""
import json
import re
import subprocess
import time
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
BRANCH = "omega-termux-bridge-v1"
ACTIONS = {"CHECK_NODE": ["node", "--version"], "CHECK_GIT": ["git", "--version"], "CHECK_PYTHON": ["python", "--version"]}
REQUESTS = ROOT / "bridge" / "requests"
RESULTS = ROOT / "bridge" / "results"


def run(args, cwd=ROOT, timeout=45):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)


def first_repo():
    destination = ROOT.parent / "GLOBALBROKERAI-WORLDCORE-first-readonly"
    if not destination.exists():
        result = run(["git", "clone", "--depth", "1", "https://<scrubbed-url-domain>/offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE.git", str(destination)], timeout=120)
        print("First repository clone:", "OK" if result.returncode == 0 else result.stderr[-300:], flush=True)
    else:
        print("First repository already present:", destination, flush=True)


def cycle():
    fetch = run(["git", "fetch", "origin", BRANCH], timeout=90)
    if fetch.returncode:
        print("GitHub fetch failed:", fetch.stderr[-300:], flush=True)
        return
    # Read requests from remote Git tree, without pulling/executing remote source code.
    tree = run(["git", "ls-tree", "-r", "--name-only", "origin/" + BRANCH, "bridge/requests"])
    if tree.returncode:
        return
    RESULTS.mkdir(parents=True, exist_ok=True)
    for name in tree.stdout.splitlines():
        if not name.endswith(".json"):
            continue
        ident = Path(name).stem
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", ident):
            continue
        output_path = RESULTS / (ident + ".json")
        if output_path.exists():
            continue
        blob = run(["git", "show", "origin/" + BRANCH + ":" + name])
        if blob.returncode:
            continue
        try:
            data = json.loads(blob.stdout)
        except ValueError:
            continue
        action = data.get("action")
        if data.get("id") != ident or action not in ACTIONS:
            print("Ignored unsupported request:", ident, flush=True)
            continue
        started = time.monotonic()
        try:
            completed = run(ACTIONS[action], timeout=30)
            code = completed.returncode
            output = (completed.stdout + completed.stderr)[-2000:]
        except (OSError, subprocess.TimeoutExpired) as exc:
            code = -1
            output = type(exc).__name__
        report = {"id": ident, "action": action, "exit_code": code, "duration_seconds": round(time.monotonic()-started, 3), "timestamp": datetime.now(timezone.utc).isoformat(), "output": output}
        output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("Executed:", ident, action, "exit", code, flush=True)
        # Only stage this result. Never stage unrelated user files.
        add = run(["git", "add", "--", str(output_path.relative_to(ROOT))])
        if add.returncode:
            print("Could not stage result", flush=True)
            continue
        commit = run(["git", "commit", "-m", "OMEGA diagnostic result " + ident])
        if commit.returncode:
            print("Could not commit result:", commit.stderr[-200:], flush=True)
            continue
        push = run(["git", "push", "origin", "HEAD:" + BRANCH], timeout=90)
        if push.returncode:
            print("Push failed; result saved locally:", push.stderr[-200:], flush=True)
        else:
            print("Result uploaded:", ident, flush=True)


def main():
    branch = run(["git", "branch", "--show-current"])
    if branch.stdout.strip() != BRANCH:
        raise SystemExit("Wrong branch")
    first_repo()
    print("OMEGA quiet agent started. Polling every 60 seconds; prints only changes/errors. Ctrl+C to stop.", flush=True)
    while True:
        try:
            cycle()
            time.sleep(60)
        except KeyboardInterrupt:
            print("Stopped", flush=True)
            break
        except Exception as exc:
            print("Bridge error:", type(exc).__name__, flush=True)
            time.sleep(60)


if __name__ == "__main__":
    main()
