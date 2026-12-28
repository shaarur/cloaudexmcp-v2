# Claudex dashboard data audit — 2026-12-28

## Scope and observed state

Inspected the v2 SQLite snapshot builder, authenticated HTTP API, browser polling code, Windows daemon, and the old v1 dashboard read path. No production task records were changed. Browser checks used an isolated temporary v2 database with two Git projects.

At inspection time, the running **v1 dashboard** on port 8766 returned `source=sqlite-ro`, **9 projects, 15 tasks, 0 read errors**. The running **v2 dashboard** on port 8768 used `%LOCALAPPDATA%/ClaudexMCP/v2/queue.sqlite3`; that database did not yet exist, so it had no linked v2 projects or tasks. V2 deliberately does not import v1 records. Therefore seeing old tasks on port 8766 and an empty v2 dashboard is expected until the owner creates a v2 project binding and task.

## Verified findings

| Finding | Impact | Action |
| --- | --- | --- |
| V1 cache signature records only WAL file size, not its modification time or content | A WAL write that keeps the same size leaves the signature unchanged, so the cached dashboard can show old data. A temporary-file reproduction returned identical signatures after changing same-size WAL bytes. | **Not changed in v1** because v2 was created to preserve the old repository. Requires an explicit v1 maintenance decision. |
| V2 totals counted all historical tasks, including tasks of unlinked projects | Summary numbers could disagree with the visible project rows; one project with two passed tasks showed two completed. | Fixed: count the current task state once per linked project. |
| V2 polling ran database schema/WAL setup on every read | Unnecessary write-capable work during frequent polling could contend with task updates. | Fixed: dashboard snapshots use a read-only SQLite connection. |
| Browser refreshes could complete out of order | An older response could overwrite newer task status. | Fixed: response generation check ignores superseded fetches. |
| Browser retained old totals or project count after a fetch failure | Owner could mistake stale numbers for live data. | Fixed: clear stale counts and show connection error. |
| V2 storage source was not visible | Owner could not tell which database a dashboard was reading. | Fixed: Advanced view shows the authenticated database path; empty state says v1 data is separate. |
| V2 relink reused plan version 1 while old plan revisions were preserved | Linking could fail after unlinking a completed project, so the project would not reappear on the dashboard. | Fixed: relink advances from the highest preserved plan version. |

## Verification

- API integration tests cover `0 projects → READY → IN_PROGRESS → READY_FOR_REVIEW → PASSED → unlinked → relinked`, checking live totals after each write.
- Engine tests cover multiple passed tasks under one project and removal of a project link.
- Browser check on a temporary database showed two projects, then automatically changed `coding` from 0 to 1 after a worker claim. Mobile Advanced view showed the data source. Stopping the test server changed the connection status and cleared stale totals.
- Dashboard JavaScript syntax and Python compilation passed.

## Remaining boundaries

The v1 cache defect remains in the old repository. V2 has no production project data until the owner links a project; this audit does not copy old tasks. The dashboard shows queue and lease state, not proof that an AI chat process is alive. Other agent hosts and automatic session resume remain separate gates in `PLAN-V2-NEXT.md`.
