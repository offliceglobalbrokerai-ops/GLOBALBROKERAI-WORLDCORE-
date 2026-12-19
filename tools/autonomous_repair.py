#!/usr/bin/env python3
"""Local Ollama-powered repair loop. Never commits or pushes changes."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
DEFAULT_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5-coder:7b")


def run(args: list[str], *, timeout: int = 900, check: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=ROOT, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=timeout, check=check)


def ollama_generate(model: str, prompt: str) -> str:
    payload = json.dumps({"model": model, "prompt": prompt, "stream": False,
                          "options": {"temperature": 0.1}}).encode()
    request = urllib.request.Request(OLLAMA_URL.rstrip("/") + "/api/generate",
                                     data=payload, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=900) as response:
            result = json.loads(response.read().decode())
    except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Local Ollama unavailable at {OLLAMA_URL}: {exc}") from exc
    return str(result.get("response", ""))


def failure_count(output: str) -> int:
    match = re.search(r"(\d+) failed(?:,|\s)", output)
    return int(match.group(1)) if match else (0 if " passed" in output and " failed" not in output else 10**6)


def extract_patch(answer: str) -> str:
    match = re.search(r"```diff\s*(.*?)```", answer, re.S)
    patch = match.group(1) if match else answer
    if not patch.lstrip().startswith(("diff --git ", "--- ")):
        raise ValueError("Model did not return a unified diff patch.")
    return patch.strip() + "\n"


def safe_patch(patch: str) -> None:
    paths = re.findall(r"^(?:\+\+\+|---) [ab]/([^\t\n]+)", patch, re.M)
    if not paths:
        raise ValueError("Patch contains no recognizable file paths.")
    for raw in paths:
        path = Path(raw)
        if path.is_absolute() or ".." in path.parts or not (ROOT / path).resolve().is_relative_to(ROOT):
            raise ValueError(f"Patch attempts to modify a path outside the repository: {raw}")
        if raw.startswith((".github/", "staging/")):
            raise ValueError(f"Protected path cannot be modified by autonomous repair: {raw}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Autonomous local test-repair loop using Ollama.")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--max-iterations", type=int, default=3)
    parser.add_argument("--pytest-args", default="-q")
    parser.add_argument("--allow-dirty", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.max_iterations <= 10:
        parser.error("--max-iterations must be between 1 and 10")

    branch = run(["git", "branch", "--show-current"]).stdout.strip()
    if branch in {"main", "master"}:
        print("REFUSED: run on a dedicated repair branch, never main/master.", file=sys.stderr)
        return 2
    status = run(["git", "status", "--porcelain"]).stdout
    if status.strip() and not args.allow_dirty:
        print("REFUSED: working tree is not clean. Commit or stash existing work first.", file=sys.stderr)
        return 2
    if run(["git", "status", "--porcelain"]).returncode:
        return 2

    reports = ROOT / "reports" / "autonomous-repair"
    reports.mkdir(parents=True, exist_ok=True)
    baseline = run([sys.executable, "-m", "pytest", *args.pytest_args.split()], timeout=1800)
    (reports / "baseline.txt").write_text(baseline.stdout, encoding="utf-8")
    current = failure_count(baseline.stdout)
    print(f"Baseline test failures: {current}")
    if baseline.returncode == 0:
        print("All tests already pass; no repair needed.")
        return 0

    for iteration in range(1, args.max_iterations + 1):
        summary = baseline.stdout[-24000:]
        prompt = (
            "You are repairing a Python repository. Analyze the pytest output and propose ONE minimal, "
            "correct source-code fix. Preserve authentication, tenant isolation, validation, sandboxing, "
            "and security boundaries. Never weaken or delete tests, skip tests, hardcode test outcomes, "
            "remove authorization, or add paid services. Output ONLY a unified git diff patch. "
            "Do not modify tests, CI workflows, lockfiles, generated reports, or files under staging/.\n\n"
            f"Repository: {ROOT.name}\nCurrent branch: {branch}\nIteration: {iteration}\n"
            f"Current pytest output (tail):\n{summary}\n"
        )
        answer = ollama_generate(args.model, prompt)
        (reports / f"model-response-{iteration}.txt").write_text(answer, encoding="utf-8")
        try:
            patch = extract_patch(answer)
            safe_patch(patch)
        except (ValueError, OSError) as exc:
            print(f"STOP: rejected model output: {exc}")
            return 3

        patch_file = reports / f"iteration-{iteration}.patch"
        patch_file.write_text(patch, encoding="utf-8")
        check = run(["git", "apply", "--check", str(patch_file)])
        if check.returncode:
            print("STOP: patch does not apply cleanly. No change made.")
            print(check.stdout[-4000:])
            return 3
        apply = run(["git", "apply", str(patch_file)])
        if apply.returncode:
            print("STOP: git apply failed.")
            return 3

        candidate = run([sys.executable, "-m", "pytest", *args.pytest_args.split()], timeout=1800)
        (reports / f"pytest-{iteration}.txt").write_text(candidate.stdout, encoding="utf-8")
        candidate_count = failure_count(candidate.stdout)
        print(f"Iteration {iteration}: {current} -> {candidate_count} failing tests")
        if candidate.returncode == 0:
            print("All tests pass. Changes are retained locally but NOT committed or pushed.")
            print("Run independent security, license, integration and platform checks before release.")
            return 0
        if candidate_count < current:
            current = candidate_count
            baseline = candidate
            print("Improvement retained locally; proceeding to next iteration.")
        else:
            revert = run(["git", "apply", "-R", str(patch_file)])
            if revert.returncode:
                print("CRITICAL: automatic rollback failed. Inspect git diff immediately.")
                return 4
            print("No measurable test improvement; patch rolled back. Stopping safely.")
            return 1

    print(f"Stopped after {args.max_iterations} iterations. Remaining failures: {current}")
    print("Any retained improvements remain local and uncommitted for review.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
