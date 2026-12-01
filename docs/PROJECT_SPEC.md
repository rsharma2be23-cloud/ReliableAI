# ReliableAI Project Specification

## Purpose

ReliableAI is an engineering project for exploring dependable AI-assisted customer support: model-based intent classification, controlled agent workflows, and measurable reliability.

## Planned scope

The eventual platform is expected to include:

- A machine-learning customer-support intent classifier served through FastAPI.
- An LLM agent with restricted, explicit tool calling.
- Simulated order and refund workflows.
- Reliability controls including loop detection, safe retries, and idempotency.
- Automated model and agent evaluation.
- A React and TypeScript frontend.
- PostgreSQL, Docker, CI/CD, and a cloud deployment path.

## Phase 1 scope

Establish a maintainable monorepo, Python package and dependency configuration, a minimal FastAPI health/readiness API, one health test, a frontend scaffold, and architecture documentation.

## Requirements

- Keep API setup separate from route definitions.
- Maintain distinct package boundaries for API, ML, agent, tools, policies, evaluation, and database code.
- Keep configuration examples secret-free.
- Keep documentation aligned with the implemented repository.

## Non-goals for Phase 1

No classifier, model artifacts, agent behavior, business tools, reliability policy implementation, database schema/connectivity, frontend product features, Docker or deployment configuration, or production-readiness claims are included.
