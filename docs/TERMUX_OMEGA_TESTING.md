# OMEGA tests in Termux

This local runner uses no GitHub Actions, cloud runner or paid AI API.

## Preparation

Run in Termux: pkg update; pkg install -y python clang rust openssl libffi pkg-config make

Rust and Clang are only needed if pip must compile cryptography because no compatible wheel is available.

## Run focused tests

From the repository root run: bash scripts/termux_omega_test.sh

The script creates .venv-omega, installs pytest and cryptography into that isolated environment, compiles the OMEGA package and runs tests/test_omega_genesis.py. It does not modify the main project virtual environment.

## Coverage

- OMEGA leadership boundary and no direct privileged execution API.
- Deny-by-default capability checks and protected operations.
- Ed25519 signatures, expiry, change binding, two distinct trust domains and fail-closed rejection.
- Hash-chain audit integrity, checkpoint matching, tamper detection and refusal to append to a corrupted chain.
- SQLite capability revocation.
- Mechanism registry dependency and duplicate checks.

A passing targeted suite is not a full repository pass, Android kernel-isolation proof, penetration-test certificate or G50 benchmark. The audit chain detects tampering relative to its stored chain; its checkpoint must be stored independently to detect full-file replacement by a privileged attacker.

The full repository suite, after all project dependencies are installed, is: python -m pytest -q

Do not run GitHub Actions. Preserve exact terminal output when reporting results.
