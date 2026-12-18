# WORLD BUSINESS OS — Projects and Tasks Acceptance

Target branch: `worldcore-development`.

The project/task implementation provides organization-scoped projects, project-linked tasks, task status transitions, assignee references, ISO calendar due dates, optimistic version checks, and append-only activity events.

## External acceptance — not executed

- [ ] Organization A cannot list, create tasks under, or read Organization B projects.
- [ ] A member can create projects and tasks; a viewer can only read.
- [ ] Project due dates cannot precede start dates.
- [ ] Task due dates accept only canonical ISO `YYYY-MM-DD` dates.
- [ ] Tasks can be filtered by project and lifecycle status.
- [ ] Task updates require the current optimistic version; stale writes return a conflict.
- [ ] Invalid task statuses and empty updates are rejected.
- [ ] Task and project activity events are tenant-filtered and append-only.
- [ ] Project/task API contracts are verified against the frontend.
- [ ] Accessibility, keyboard navigation, responsive behavior and API authorization are externally reviewed.
- [ ] Notification delivery, calendar synchronization and dependency scheduling are separately integrated before production claims.

No test, build, browser, security scan or GitHub Actions workflow was run while preparing this acceptance package.
