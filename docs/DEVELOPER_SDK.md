# WORLDCORE Developer SDK

## Purpose

The SDK provides a small, typed contract for developers building modules for
WORLDCORE. It keeps module metadata registration separate from module execution.

## Minimal module

```python
from worldcore.sdk import WorldCoreModule

class HelloModule(WorldCoreModule):
    module_id = "hello"
    version = "1.0.0"

    def start(self) -> None:
        print("module started")

    def stop(self) -> None:
        print("module stopped")
```

## Register and start explicitly

```python
from worldcore.kernel import Kernel
from worldcore.runtime import PluginRuntime
from worldcore.sdk import ModuleRegistration, register_module
from examples.modules.hello_module import HelloModule

kernel = Kernel("data/worldcore.db")
register_module(kernel, ModuleRegistration("hello", "1.0.0"))
kernel.enable_module("hello")
kernel.grant_capability("hello", PluginRuntime.START_CAPABILITY)

runtime = PluginRuntime(kernel)
runtime.start(HelloModule())
```

Stop the module with `runtime.stop("hello")` or `runtime.stop_all()`.

## Security boundary

Only load modules whose code and dependencies you trust. SDK modules execute as
ordinary Python code in the host process and may access the host process's
permissions. The SDK and current in-process PluginRuntime are not a sandbox.
Do not execute untrusted plugin archives. Process/container isolation with
least-privilege operating-system controls is a separate planned workstream.

## Compatibility

The current initial SDK contract consists of `module_id`, `version`,
`start()`, and `stop()`. It is an early API and may change before a stable
1.0 release. Pin the WORLDCORE package version in production applications.
