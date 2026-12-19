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


## Task dependency and sequencing extension

Implemented in the development branch:
- Tenant-scoped task dependency records, restricted to tasks in the same project.
- Recursive cycle detection rejects dependency graphs that would create a cycle.
- Completing a task is rejected while any prerequisite is not completed.
- Dependency add/remove operations are recorded in the append-only task activity stream.
- Read, create and delete API routes use the existing organization viewer/member authorization levels.

External acceptance — pending:
- [ ] A task cannot depend on itself or a task in another project.
- [ ] A dependency cannot reference another tenant's task.
- [ ] Direct and indirect dependency cycles are rejected.
- [ ] A dependent task cannot be completed until every prerequisite is completed.
- [ ] Removing a dependency is tenant-scoped and audited.
- [ ] Concurrent dependency changes and task completion are reviewed under database transaction isolation.
- [ ] API authorization and frontend dependency visualization are externally verified.

This extension does not yet provide critical-path scheduling, resource capacity planning, Gantt visualization or notifications.


## Specialized frontend workspace extension

Implemented in `frontend/src/ProjectCalendarPanel.tsx`:
- Project list and project creation with ISO date fields.
- Project-scoped task list and task creation.
- Task status updates use optimistic version numbers.
- Task prerequisites can be added and removed through the tenant-scoped dependency API.
- The UI displays prerequisite status and relies on the server to reject completion while prerequisites remain incomplete.
- Project navigation entries for projects and tasks open this specialized workspace.

External acceptance — pending:
- [ ] Create and list projects through an authenticated organization.
- [ ] Create tasks and verify project isolation.
- [ ] Update task status with current version; stale versions are rejected.
- [ ] Add/remove prerequisites and verify the dependency list refreshes.
- [ ] Attempt to complete a task with open prerequisites; UI displays server denial.
- [ ] Verify keyboard navigation, screen-reader labels, mobile layout and role restrictions.
