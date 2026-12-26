"""Structured Web Development catalogue and safe local toolchain discovery.

Discovery is read-only: this module never installs packages, starts services,
runs compilers, executes project code, or exposes absolute executable paths.
"""
from __future__ import annotations

import shutil
from typing import Any


WEB_DEVELOPMENT_TREE: tuple[dict[str, Any], ...] = (
    {
        "id": "frontend",
        "name": "Front End",
        "description": "User interfaces, browser behavior, accessibility and responsive layouts.",
        "groups": (
            {
                "id": "frontend-languages",
                "name": "Languages",
                "items": (
                    {"id": "html5", "name": "HTML5", "kind": "language", "tools": (), "features": ("semantic markup", "forms", "document structure")},
                    {"id": "css3", "name": "CSS3", "kind": "language", "tools": (), "features": ("responsive layout", "design tokens", "animations")},
                    {"id": "javascript", "name": "JavaScript", "kind": "language", "tools": ("node", "nodejs"), "features": ("browser behavior", "modules", "async programming")},
                    {"id": "typescript", "name": "TypeScript", "kind": "language", "tools": ("tsc",), "features": ("static typing", "interfaces", "type checking")},
                ),
            },
            {
                "id": "frontend-frameworks",
                "name": "Frameworks",
                "items": (
                    {"id": "react", "name": "React", "kind": "framework", "tools": ("npm",), "features": ("component UI", "state management", "hooks")},
                    {"id": "vue", "name": "Vue", "kind": "framework", "tools": ("npm",), "features": ("reactive UI", "single-file components", "composition API")},
                    {"id": "nextjs", "name": "Next.js", "kind": "framework", "tools": ("node", "npm"), "features": ("routing", "server rendering", "full-stack React")},
                ),
            },
            {
                "id": "frontend-libraries",
                "name": "Libraries and UI systems",
                "items": (
                    {"id": "shadcn-ui", "name": "shadcn/ui", "kind": "ui-library", "tools": ("npx",), "features": ("accessible components", "project-owned components", "theme customization")},
                    {"id": "tailwind-css", "name": "Tailwind CSS", "kind": "css-framework", "tools": ("npm",), "features": ("utility-first styling", "responsive variants", "design tokens")},
                    {"id": "bootstrap", "name": "Bootstrap", "kind": "css-framework", "tools": ("npm",), "features": ("grid system", "components", "responsive utilities")},
                ),
            },
        ),
    },
    {
        "id": "backend",
        "name": "Back End",
        "description": "Application services, business logic, persistence and integration interfaces.",
        "groups": (
            {
                "id": "backend-languages",
                "name": "Languages and runtimes",
                "items": (
                    {"id": "nodejs", "name": "Node.js", "kind": "runtime", "tools": ("node", "npm"), "features": ("event-driven services", "HTTP services", "package ecosystem")},
                    {"id": "python", "name": "Python", "kind": "language", "tools": ("python3", "python"), "features": ("API services", "automation", "data processing")},
                    {"id": "php", "name": "PHP", "kind": "language", "tools": ("php", "composer"), "features": ("web applications", "server rendering", "package management")},
                    {"id": "typescript-backend", "name": "TypeScript", "kind": "language", "tools": ("tsc", "node"), "features": ("typed services", "shared contracts", "compiled JavaScript")},
                    {"id": "java", "name": "Java", "kind": "language", "tools": ("java", "javac"), "features": ("JVM services", "enterprise applications", "typed APIs")},
                ),
            },
            {
                "id": "databases",
                "name": "Databases",
                "items": (
                    {"id": "mysql", "name": "MySQL", "kind": "relational-database", "tools": ("mysql",), "features": ("relational storage", "SQL queries", "transactions")},
                    {"id": "mongodb", "name": "MongoDB", "kind": "document-database", "tools": ("mongosh",), "features": ("document storage", "indexes", "aggregation")},
                    {"id": "postgresql", "name": "PostgreSQL", "kind": "relational-database", "tools": ("psql",), "features": ("relational storage", "JSONB", "transactions")},
                ),
            },
            {
                "id": "apis",
                "name": "API interfaces",
                "items": (
                    {"id": "rest", "name": "REST", "kind": "api-style", "tools": (), "features": ("HTTP resources", "standard methods", "OpenAPI contracts")},
                    {"id": "graphql", "name": "GraphQL", "kind": "api-style", "tools": (), "features": ("typed schema", "client-selected fields", "queries and mutations")},
                ),
            },
        ),
    },
    {
        "id": "engineering",
        "name": "Engineering and delivery",
        "description": "Cross-cutting capabilities required to build, verify and operate web systems.",
        "groups": (
            {
                "id": "engineering-quality",
                "name": "Quality and security",
                "items": (
                    {"id": "testing", "name": "Automated testing", "kind": "engineering-capability", "tools": (), "features": ("unit tests", "integration tests", "regression tests")},
                    {"id": "accessibility", "name": "Accessibility", "kind": "engineering-capability", "tools": (), "features": ("keyboard navigation", "semantic interfaces", "contrast checks")},
                    {"id": "security", "name": "Application security", "kind": "engineering-capability", "tools": (), "features": ("input validation", "authentication", "authorization", "dependency review")},
                    {"id": "observability", "name": "Observability", "kind": "engineering-capability", "tools": (), "features": ("structured logs", "health checks", "metrics")},
                ),
            },
            {
                "id": "engineering-delivery",
                "name": "Build and delivery",
                "items": (
                    {"id": "build", "name": "Build and packaging", "kind": "engineering-capability", "tools": (), "features": ("reproducible builds", "dependency locking", "artifact validation")},
                    {"id": "deployment", "name": "Deployment", "kind": "engineering-capability", "tools": (), "features": ("environment configuration", "release validation", "rollback planning")},
                    {"id": "documentation", "name": "Technical documentation", "kind": "engineering-capability", "tools": (), "features": ("architecture records", "API documentation", "operator guides")},
                ),
            },
        ),
    },
)


def get_web_development_catalogue() -> list[dict[str, Any]]:
    """Return a detached, JSON-compatible hierarchical feature tree."""
    return [
        {
            "id": section["id"],
            "name": section["name"],
            "description": section["description"],
            "groups": [
                {
                    "id": group["id"],
                    "name": group["name"],
                    "items": [
                        {
                            "id": item["id"],
                            "name": item["name"],
                            "kind": item["kind"],
                            "tools": list(item["tools"]),
                            "features": list(item["features"]),
                        }
                        for item in group["items"]
                    ],
                }
                for group in section["groups"]
            ],
        }
        for section in WEB_DEVELOPMENT_TREE
    ]


def inspect_web_development_toolchains() -> list[dict[str, Any]]:
    """Check declared local command availability without executing any command."""
    results: list[dict[str, Any]] = []
    for section in WEB_DEVELOPMENT_TREE:
        for group in section["groups"]:
            for item in group["items"]:
                commands = list(item["tools"])
                available = [command for command in commands if shutil.which(command)]
                results.append(
                    {
                        "section": section["id"],
                        "group": group["id"],
                        "item": item["id"],
                        "name": item["name"],
                        "available_tools": available,
                        "status": (
                            "available" if available else
                            "not_applicable" if not commands else "not_installed"
                        ),
                    }
                )
    return results


def get_web_development_snapshot() -> dict[str, Any]:
    """Return catalogue, local discovery summary and explicit safety guarantees."""
    catalogue = get_web_development_catalogue()
    toolchains = inspect_web_development_toolchains()
    entries = [item for section in catalogue for group in section["groups"] for item in group["items"]]
    return {
        "service": "worldcore.web_development",
        "version": "1.0.0",
        "catalogue": catalogue,
        "summary": {
            "sections": len(catalogue),
            "groups": sum(len(section["groups"]) for section in catalogue),
            "items": len(entries),
            "toolchain_items_available": sum(item["status"] == "available" for item in toolchains),
            "toolchain_items_missing": sum(item["status"] == "not_installed" for item in toolchains),
        },
        "toolchains": toolchains,
        "safety": {
            "installs_packages": False,
            "downloads_runtimes": False,
            "executes_compilers": False,
            "executes_user_code": False,
            "starts_database_services": False,
            "exposes_absolute_paths": False,
        },
    }
