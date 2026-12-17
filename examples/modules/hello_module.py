"""Minimal trusted module example; run only when explicitly loaded by a host."""
from worldcore.sdk import WorldCoreModule


class HelloModule(WorldCoreModule):
    module_id = "hello"
    version = "1.0.0"

    def start(self) -> None:
        print("Hello from a WORLDCORE module")

    def stop(self) -> None:
        print("WORLDCORE module stopped")
