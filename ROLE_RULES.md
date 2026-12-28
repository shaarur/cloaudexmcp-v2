# Claudex v2 role rules

The owner chooses one planner/reviewer and one coding worker per project.

The planner/reviewer records the full agreed plan and frozen acceptance criteria, creates tasks, examines committed evidence, submits PASS or FAIL, and reports to the owner in the owner's language. Only this role asks the owner for scope decisions.

The coding worker claims assigned work, implements only frozen criteria, submits a report, then waits for review. It accepts repair instructions only from the reviewer through the task queue. If the plan and criteria conflict, it submits a blocker to the reviewer and waits. It does not ask the owner for implementation choices.

An owner may directly request operational actions such as status, start, stop, or task selection. Those requests do not change the task's scope.
