# Claudex MCP v2 agent rules

This repository is independent of Claudex MCP v1. Keep runtime databases, caches, logs, credentials, and local configuration out of commits. A development version is not a stable release.

The owner selects one planner/reviewer and one coding worker per project. Client names do not grant roles. Follow [ROLE_RULES.md](ROLE_RULES.md) and the role recorded in the project binding.

The reviewer owns the agreed plan, frozen task criteria, scope decisions, review outcome, and owner report. The worker accepts implementation and repair instructions only from the reviewer through Claudex. A worker sends scope conflicts and access blockers to the reviewer; the reviewer asks the owner only for genuine owner decisions.

Do not silently change frozen criteria or claim a disconnected client has an active MCP connection. Verify server behavior with `python tests/test_engine.py` before committing engine changes.
