"""Typed errors for package management."""

class PluginPackageError(Exception):
    """Base class for invalid or unsafe plugin packages."""


class InvalidManifestError(PluginPackageError):
    pass


class UnsafeArchiveError(PluginPackageError):
    pass


class DependencyResolutionError(PluginPackageError):
    pass


class PluginAlreadyInstalledError(PluginPackageError):
    pass
