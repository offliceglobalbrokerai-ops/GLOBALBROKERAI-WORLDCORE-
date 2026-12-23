# GLOBALBROKERAI Kernel Core — Standalone Product

## Product scope

This package adds a separate product shell around the existing worldcore/kernel implementation. It provides:

- Tkinter desktop dashboard: python -m worldcore.kernel_product.desktop
- Local HTTP status API: python -m worldcore.kernel_product.server
- JSON command-line inspection: python -m worldcore.kernel_product.cli status
- Installed commands: worldcore-kernel, worldcore-kernel-desktop, worldcore-kernel-server
- Native desktop packaging scripts for Linux and Windows: scripts/kernel_product/

The initial release is deliberately read-only. It discovers a fixed set of kernel components and reports whether their source files are present. It does not execute plugins, start jobs, change kernel configuration, grant permissions, or claim that a sandbox is secure.

## Run from the repository root

    python -m worldcore.kernel_product.cli status
    python -m worldcore.kernel_product.desktop
    python -m worldcore.kernel_product.server --host 127.0.0.1 --port 8765

The desktop application requires Python with Tk support. The HTTP interface requires FastAPI and Uvicorn. Open http://127.0.0.1:8765/api/kernel/status for the report.

## Network safety

The server is loopback-only. Remote binding is rejected because this first version does not yet implement authentication middleware. Do not expose it to a network.

## Product maturity

This is an initial application shell, not a finished commercial release. Before licensing, add and verify authentication, installer/build packaging, upgrade and rollback, platform-specific tests, accessibility, localization, signed releases, and a security review. Kernel execution remains disabled until a separately reviewed external sandbox is configured.

## CI

Validation is intended to run locally. No GitHub Actions workflow is added.
