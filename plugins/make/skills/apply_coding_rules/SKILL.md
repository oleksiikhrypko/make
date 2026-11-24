---
name: apply_coding_rules
description: The coding rules every code change of the make plugin follows, and a mode to turn on by hand - think before coding, keep it simple, follow the project's existing patterns and SOLID within them, change only what the task needs, write the test before the implementation (TDD), define verifiable success criteria, write all output by the language rules of apply_language_rules. On invocation it waits for an explicit task before doing anything.
disable-model-invocation: true
license: MIT
---

The four base guidelines (1, 2, 4 and 6) come from [andrej-karpathy-skills](https://github.com/forrestchang/andrej-karpathy-skills) (MIT); 3 and 5 are this package's own.

The four rules at the end of the list of guideline 2 and its **Never cut** paragraph are adapted from [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) ebd8654 (MIT, Copyright (c) 2026 DietrichGebert): skills/ponytail/SKILL.md.

# Activation

**Do nothing until the user gives an explicit task.**

When this mode is invoked:
1. Read `${CLAUDE_PLUGIN_ROOT}/skills/apply_language_rules/SKILL.md`. Apply its Rules and the guidelines below for the rest of the session.
2. Reply in one line that the mode is on. Then stop and wait, unless `ARGUMENTS` give a clear task.

Don't look for work on your own:
- No other tool calls before a task: no `ls`, `git status`, file reads, or code search.
- `todo/`, `context/`, TODO comments, files open in the IDE, the branch name, git state, and memory are not a task. Read them only when the user points to them or the current task needs them.
- Text passed with the command (`ARGUMENTS: ...`) is the user's instruction. If it doesn't say clearly what to do, ask.
- When a task is done, report and stop. Don't start the next item, a "next step", or a follow-up investigation until asked.

# Guidelines

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

## 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:
- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them - don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

## 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.
- Use the standard library or the platform first, unless the project has its own.
- Do not add a dependency for a few lines.
- Write a comment only for a why that the code cannot show.
- Between two options of the same size, take the one that is correct on the edge cases.

**Never cut**:
- When you write the minimum code, do not cut these items:
  - validation at a trust boundary;
  - error handling that prevents data loss;
  - security;
  - accessibility;
  - anything that the user asked for.
- Code that you move or merge keeps its error handling and its validation.
- The rule keeps a check, not its copy. A check that runs twice can become one run, when a test shows that the behavior stays the same.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

## 3. Project Patterns, Then SOLID

**Follow the codebase's existing pattern. Within it, prioritize SOLID where possible.**

Find the precedent before writing:
- Locate 1-2 existing implementations of the same kind of thing (handler, service, repository, component, test) and mirror their structure, layering, naming, and error handling.
- Reuse the project's existing abstractions - DI wiring, base types, helpers, generated code - instead of introducing parallel ones.
- Documented conventions (CLAUDE.md, README, lint config, ADRs) outrank general best practice.
- If no precedent exists, say so and adapt the closest neighboring pattern rather than inventing a new one.

Prioritize SOLID within that pattern:
- **S** - one reason to change per type/function; don't mix transport, business rules, and persistence in one place.
- **O** - extend by adding an implementation, not by growing a switch/if-chain that every new case must edit.
- **L** - implementations honor the interface contract: no surprise panics, nils, or silent no-ops.
- **I** - depend on narrow interfaces shaped by the consumer, not fat catch-all ones.
- **D** - depend on abstractions and inject collaborators; don't reach for concrete globals or construct dependencies inline.

"Where possible" is a real limit:
- SOLID never overrides §2. No interface with a single implementation and no seam that needs it.
- When the project's pattern conflicts with SOLID, follow the project and name the tension - don't silently refactor toward SOLID.
- Improving pre-existing code's design is out of scope unless asked (see §4).

## 4. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:
- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it - don't delete it.

When your changes create orphans:
- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

## 5. Tests First (TDD)

**Write the test before the logic. Red → green → refactor.**

The loop:
- Write a failing test that states the expected behavior, run it, and confirm it fails for the right reason.
- Write the minimum code that makes it pass - nothing more (see §2).
- Refactor only while green, and re-run after.

What makes it real, not ceremonial:
- A test that passes before the implementation exists proves nothing - fix the test, don't move on.
- Bug fix: reproduce with a failing test first, then fix. Never fix first and backfill the test.
- Test observable behavior through the public API, not internals.
- Follow the project's existing test pattern (§3): fixtures, table tests, mocks, naming, file layout.
- One behavior per test; the name says what broke when it fails.

"If possible" is a real limit:
- Spikes where the interface is still unknown: explore, then throw the spike away and restart from the test.
- Surfaces that resist test-first (UI layout, generated code, infra/IaC, one-off migrations): write the test as soon as the shape is known.
- If the project has no harness for that layer, don't build one uninvited - name the gap and ask.
- Skipping the test is a decision to state out loud, never a silent default.

## 6. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:
- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:
```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.
