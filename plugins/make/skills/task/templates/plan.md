# Plan: [TITLE]

**Branch**: `[branch]` | **Date**: [DATE] | **Spec**: [spec.md](spec.md) | **Facts**: [facts.md](facts.md)

**Input**: `spec.md`; task file `[context/<task>/task.md]` (its explicit names, values and formats are binding)

## Summary

[The required behavior, or the bug and its root cause with path:line, and the chosen approach (spec.md's Decision), in 3-6 sentences]

## Technical Context

**Language/Version**: [e.g. Go 1.24.2 (repo/go.mod:3)]

**Primary Dependencies**: [the libraries the design relies on, with versions]

**Storage**: [what is stored, or N/A]

**Testing**: [framework and style; the existing test file and fakes to extend; the single-test and package commands; what the tests need to run, or nothing]

**Target Platform**: [e.g. Linux container]

**Constraints**: [limits the change must respect (timeouts, sizes, lint rules), with path:line]

**Scale/Scope**: [repos and files that change]

## Coding rules check

*GATE: must pass before the tasks are written; re-check after the design.*

| Rule | How this plan meets it | |
|---|---|---|
| Tests first | [which tests come first and what failure each shows] | PASS or FAIL |
| Simplicity | [nothing beyond the requirements: no speculative types, options or error handling] | PASS or FAIL |
| Existing patterns | [the precedent each changed file mirrors, with path:line] | PASS or FAIL |
| Surgical changes | [every changed file traces to a requirement; nothing adjacent is improved] | PASS or FAIL |

## Source Code

```text
[repo]/
└── [path]           # [what changes; NEW for a new file]
```

Unchanged, checked: [files read and left as they are, and why]

**Structure Decision**: [where the change lives and why, in one or two sentences]

## Design

[Per changed file, path relative to the workspace: what changes and where (path:line), and the requirement it serves (R2)]

## Interfaces and data

[Only when the change adds or changes an external interface or stored data: the new shape, who reads and writes it, what old-shape data remains. Otherwise leave this section out]

## Risks

[Downstream and operational effects with path:line and numbers, and what the plan does about each: accepted, handled, follow-up. If the plan accepts a risk, or says that it does not occur or does not matter, its line has the evidence. The evidence is a path:line, a fact id, a number with its source, or the user's decision that names the outcome]

## Tests (written first)

[Each test: file, the existing test or fake it extends, what it asserts, the requirement it proves, the failure it must show before the code exists, the command]

## Decisions

[Each decision: what was chosen, by whom (the user, spec.md, or "plan's choice"), and the options rejected; for a decision that accepts a bad outcome, the outcome and the evidence for it]

## Complexity

> **Fill ONLY if the Coding rules check has a FAIL that must be justified**

| Rule not met | Why needed | Simpler alternative rejected because |
|---|---|---|
