# Sprint 31 staging package

This directory contains an isolated staging slice for review before integration into the existing WorldCore services.

- No GitHub Actions or CI workflows are added.
- No paid services or external APIs are invoked.
- These modules are not wired into the production application.
- Run the tests locally with: `python -m pytest -q staging/sprint31/tests`
- Review existing service registries, database migrations, tenant authorization and API conventions before moving modules into production packages.

The complete ZIP generated in the ChatGPT workspace is a separate artifact; this staging slice is not a claim that the entire ZIP has been imported.
