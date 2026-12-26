# WORLD CORE X — Programming Language Ecosystem

## Purpose

This module turns the six-family programming-language overview supplied for this
work into a machine-readable catalogue and a read-only local toolchain inspection
for WORLD CORE X and Termux.

## Catalogue

| Group | Languages |
|---|---|
| C Family (Systems) | C, C++, C#, Objective-C, Rust |
| Web Development | JavaScript, TypeScript, HTML, CSS, PHP |
| Scripting Languages | Python, Ruby, Perl, Lua, Shell (Bash) |
| JVM Languages | Java, Kotlin, Scala, Groovy |
| Mobile Development | Swift, Kotlin (Android), Dart |
| Modern Languages | Go, TypeScript, Python, Ruby |

Languages intentionally appear in more than one group where the supplied overview
places them in more than one development context.

## Runtime behaviour

- `worldcore.language_ecosystem.get_language_catalogue()` returns detached,
  JSON-compatible catalogue data.
- `inspect_toolchains()` checks command availability with `shutil.which`.
- HTML and CSS are marked `not_applicable` because they do not have a single
  required compiler/runtime command in this inventory.
- Inspection does not execute compiler commands, install packages, download
  runtimes, or change the device.
- Tool presence is not a claim that a language SDK is fully configured.

## CLI

From the repository root:

```bash
python scripts/language_ecosystem.py
python scripts/language_ecosystem.py --json
python scripts/language_ecosystem.py --check
```

## Termux validation

```bash
cd ~/GITHUB-ALL-REPOSITORIES/GLOBALBROKERAI-WORLDCORE-
git fetch origin feature/programming-language-ecosystem-20261226
git worktree add ../WORLDCORE-LANGUAGE-ECOSYSTEM feature/programming-language-ecosystem-20261226
cd ../WORLDCORE-LANGUAGE-ECOSYSTEM
python -m pytest -q tests/test_language_ecosystem.py
python scripts/language_ecosystem.py --check
```

If pytest is not installed in the selected Termux Python environment, install it
in that environment with `python -m pip install pytest`. Do not install every
language toolchain automatically; select only the SDKs required by an actual
project and review their package sources first.

## Integration boundary

This is an additive feature branch based on the open WORLD CORE integration PR
#81 head. It does not merge PR #81, modify `main`, change submodules, or run
GitHub Actions. Existing branches and worktrees are preserved.
