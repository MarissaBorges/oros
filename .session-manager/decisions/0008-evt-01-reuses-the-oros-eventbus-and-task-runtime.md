# ADR-0008: EVT-01 reuses the OROS EventBus and task runtime

- Status: accepted
- Date: 2026-12-18
- Deciders: Session Manager / User
- Related tasks: OROS-20261218-001

## Context
Audit found a persistent idempotent EventBus and SQLite migration/repository infrastructure, but no due-time scheduler; the current task runtime is the shared background dispatch loop.

## Decision
Persist trigger definitions in SQLite migration v028, publish activation and suppression records through the existing EventBus, and evaluate schedules as throttled callbacks on BackgroundExecutionRuntime.

## Alternatives considered
- A new event bus or scheduler would duplicate existing runtime responsibilities; a standalone JSON store would bypass versioned SQLite persistence.

## Consequences
- Positive: EVT-01 shares persistent event publication and the existing background dispatch loop; no separate bus, scheduler, or storage lifecycle is introduced.
- Negative: Scheduled triggers are evaluated with one-second precision, and activation emission still has no module executor in EVT-01.
- Follow-up: Prove actual logind lock/unlock signals and live microphone recognition before closing EVT-01; do not start EVT-02 before that gate.

## Evidence and references
- [EVT-01 audit and test evidence](../../docs/OROS_EVENTS_EVT01_AUDIT.md)
