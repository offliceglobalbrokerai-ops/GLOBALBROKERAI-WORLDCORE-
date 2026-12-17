"""WORLDCORE plugin metadata and lifecycle management.

This engine registers declarative manifests only. It never imports or executes
plugin-supplied Python code; process isolation is a separate future milestone.
"""

from worldcore.plugins.engine import PluginEngine, PluginManifest

__all__ = ["PluginEngine", "PluginManifest"]
