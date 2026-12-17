# Security policy

The [Phase 27 candidate](docs/PHASE27_RESULTS.md) limits a turn to one approved operation and stops before provider access on ambiguous input. No authentication decision, tool result or transaction is served from the prediction cache. Local tests include loss of the commit acknowledgment and refusal of duplicate JSON fields. A second confirmation step remains out of scope for fictional simulations. Do not adapt this flow for real payments without separate confirmation and reconciliation.

Report suspected issues through GitHub private vulnerability reporting when available. Share the affected revision, affected component and impact. Keep credentials, bearer tokens and private data out of public issues. Use only your own authorized disposable environment for testing. The public demo uses fictional accounts and simulated refunds.

The [threat model](docs/THREAT_MODEL.md) describes trust boundaries, controls and scope. Evaluation results cover the measured suite. They do not constitute certification.
