"""Read-only catalogue of programming-language families and local toolchains.

This module inventories tool availability. It never installs, executes, or downloads
third-party toolchains.
"""
from __future__ import annotations

import shutil
from typing import Any

LANGUAGE_GROUPS: tuple[dict[str, Any], ...] = (
    {
        "id": "c-family",
        "name": "C Family (Systems)",
        "languages": (
            {"name": "C", "tools": ("cc", "gcc", "clang")},
            {"name": "C++", "tools": ("c++", "g++", "clang++")},
            {"name": "C#", "tools": ("dotnet", "csc")},
            {"name": "Objective-C", "tools": ("clang",)},
            {"name": "Rust", "tools": ("rustc", "cargo")},
        ),
    },
    {
        "id": "web-development",
        "name": "Web Development",
        "languages": (
            {"name": "JavaScript", "tools": ("node", "nodejs")},
            {"name": "TypeScript", "tools": ("tsc",)},
            {"name": "HTML", "tools": ()},
            {"name": "CSS", "tools": ()},
            {"name": "PHP", "tools": ("php",)},
        ),
    },
    {
        "id": "scripting",
        "name": "Scripting Languages",
        "languages": (
            {"name": "Python", "tools": ("python3", "python")},
            {"name": "Ruby", "tools": ("ruby",)},
            {"name": "Perl", "tools": ("perl",)},
            {"name": "Lua", "tools": ("lua",)},
            {"name": "Shell (Bash)", "tools": ("bash",)},
        ),
    },
    {
        "id": "jvm",
        "name": "JVM Languages",
        "languages": (
            {"name": "Java", "tools": ("java", "javac")},
            {"name": "Kotlin", "tools": ("kotlinc",)},
            {"name": "Scala", "tools": ("scala",)},
            {"name": "Groovy", "tools": ("groovy",)},
        ),
    },
    {
        "id": "mobile",
        "name": "Mobile Development",
        "languages": (
            {"name": "Swift", "tools": ("swift",)},
            {"name": "Kotlin (Android)", "tools": ("kotlinc",)},
            {"name": "Dart", "tools": ("dart",)},
        ),
    },
    {
        "id": "modern",
        "name": "Modern Languages",
        "languages": (
            {"name": "Go", "tools": ("go",)},
            {"name": "TypeScript", "tools": ("tsc",)},
            {"name": "Python", "tools": ("python3", "python")},
            {"name": "Ruby", "tools": ("ruby",)},
        ),
    },
)


def get_language_catalogue() -> list[dict[str, Any]]:
    """Return a detached JSON-compatible catalogue."""
    return [
        {
            "id": group["id"],
            "name": group["name"],
            "languages": [
                {"name": language["name"], "tools": list(language["tools"])}
                for language in group["languages"]
            ],
        }
        for group in LANGUAGE_GROUPS
    ]


def inspect_toolchains() -> list[dict[str, Any]]:
    """Report which declared command-line tools are available on this device."""
    results = []
    for group in LANGUAGE_GROUPS:
        for language in group["languages"]:
            found = [
                {"command": command, "path": shutil.which(command)}
                for command in language["tools"]
                if shutil.which(command)
            ]
            results.append(
                {
                    "group": group["id"],
                    "language": language["name"],
                    "tools": list(language["tools"]),
                    "available": found,
                    "status": "available" if found else (
                        "not_applicable" if not language["tools"] else "not_installed"
                    ),
                }
            )
    return results
