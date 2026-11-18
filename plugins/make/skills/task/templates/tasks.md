# Tasks: [TITLE]

**Input**: `spec.md` (the requirements) and `plan.md` (the design)

**Tests**: REQUIRED. Every phase starts with its failing test tasks. Each test task states what it asserts, the command, and the failure it must show before the implementation exists: the new behavior missing, or for a bug fix the bug itself. A compile or setup error is not that failure: when a test needs a new field, parameter or function, the test task first adds only that signature.

**Organization**: One phase per increment that can be tested on its own, in the order of spec.md's requirements; a Foundational phase only for prerequisites several increments need. No setup, docs, polish, refactoring, performance or hardening tasks unless spec.md requires them.

## Format: `- [ ] [ID] [P?] [R#] Description`

- **[P]**: can run in parallel (different files, no dependency on an open task)
- **[R#]**: the requirement of spec.md the task serves (R1, R2, ...)
- Paths are relative to the workspace: `<repo>/<path>`

## Commands

- Single test: [command]
- Package tests: [command]
- Build and format: [what the repo's CLAUDE.md asks for]

---

## Phase 1: [Title] (R1) MVP

**Goal**: [what this increment delivers]

**Independent Test**: [how to check this increment on its own]

### Tests for phase 1 (write first; they must fail)

- [ ] T001 [P] [R1] [Test in <repo>/<path>: what it asserts; the existing test or fake it extends]. Run `[command]`; expected failure: [the missing behavior or the bug's wrong result]

### Implementation for phase 1

- [ ] T002 [R1] [The minimum change in <repo>/<path>] so that T001 passes; run T001's command: pass. Depends on T001.

**Checkpoint**: [what holds now; the existing tests that still pass]

---

[More phases in the same shape: `## Phase 2: [Title] (R2)`]

## Dependencies & Execution Order

- [Phase order and the dependencies between tasks, one line each]

## Notes

- Tests follow the repo's existing test pattern; no new harness.
- Each test fails for its stated reason before its implementation is written.
