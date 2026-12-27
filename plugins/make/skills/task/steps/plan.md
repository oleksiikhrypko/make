# plan

From spec.md to what changes where and in which order. Changes no code. Writes `<ctx>/plan.md` and `<ctx>/tasks.md`; a check agent verifies both at the code.

Stages and the file that closes each (rule 12): 1 `plan.md`; 2 `tasks.md`; 3 `<ctx>/reports/plan-check.md`, closed by its `## Outcome`. On `interrupted: plan` or `asks: plan`, go on from the first one that is missing.

A `redirect:` line that names plan with `redo`: spec.md changed after the plan was written. Rework plan.md and tasks.md for it with Edit, keep the ticks of the tasks whose work the change does not touch, add tasks for what is new, and run stage 3 again; it needs no question (rule 4): the user changed the decision. Otherwise, `plan.md` or `tasks.md` already listed and no `interrupted: plan` or `asks: plan`: ask first (rule 4); on yes, start from the first one the user wants redone.

A question that this step waits on goes to `<ctx>/questions.md`, with an `asks` line in the log (rule 16).

1. **Plan.** You start with nothing but the files: read the task file with its images, `<ctx>/spec.md` and `<ctx>/facts.md`, then `<skill>/templates/plan.md`. The user answered the questions in spec, and spec.md's Open questions holds the answers; for a question still open there, take its default.

   A note of this call that contradicts a fact in facts.md: quote it with its path:line and ask before going on. A note that picks another row of spec.md's Options, or changes a recorded answer or a requirement: the decision changes, which is spec's work. Say so and ask: go back to spec, which reworks the decision and checks it again, or go on here. On "go back", run `<scripts>/step.sh next "<ctx>" spec "<the user's words>"`, then `<scripts>/step.sh done "<ctx>" plan "back to spec: <why, in a few words>"`, and write no plan. On "go on here", update spec.md as step 3 says before anything else.

   Write `<ctx>/plan.md` from the template, every section filled:
   - real paths from these repos, relative to the workspace, each `path:line` taken from facts.md or from lines you printed (rule 7). Read the code a design line names when facts.md does not hold it: its ranges in one `<scripts>/show.sh` call;
   - no new types, helpers or interfaces unless spec.md's Decision needs them. The task file's explicit names, values and formats are binding;
   - a line can accept a bad outcome, say that it does not occur or does not matter, or hide an error behind a fallback. In any section, such a line has its evidence in the line. Evidence is a line of code, a fact, a number with its source, or a decision of the user that names the outcome;
   - Decisions: the user's (the note, and the answers in spec.md's Open questions), spec.md's Decision, and any new one you make: the simplest option, marked "plan's choice";
   - a design that adds or changes an external interface or stored data says so under Interfaces and data; otherwise that section is left out.
2. **Tasks.** Read `<skill>/templates/tasks.md`, and first the existing test files that the tests of plan.md change or extend, in ranges. Write `<ctx>/tasks.md` from the template:
   - TDD: every phase starts with its failing test tasks, before the implementation tasks they cover. Each test task names the test, the existing test or fake it extends, what it asserts, the command, and the failure it must show before the implementation: the new behavior missing, or for a bug the bug itself (T001 is the repro next to the closest existing test). A compile error is not that failure: when a test needs a new field, parameter or function, the test task first adds only that signature;
   - a task that changes an existing test says what happens to each existing case, so that all keep passing with the same strength;
   - every task names its file path relative to the workspace and the requirement it serves (`[R2]`). No setup, tooling, docs, polish, refactoring, performance or hardening tasks unless spec.md requires them. Tests use the repo's existing framework, fakes and layout; no new harness;
   - when the code under test already has a table-driven test, add the new cases as rows of that table, not as new test functions;
   - every test task must fail before its implementation task. A test that would already pass is a guard test: keep it only if it protects behavior the change could break, and mark it "guard (passes before the change)" with the reason;
   - one phase per increment that can be tested on its own, in the order of spec.md's requirements; a Foundational phase only for prerequisites several increments need. Every requirement of spec.md is proven by at least one test task.
3. When plan.md builds another option than spec.md's Decision, or changes a hop of its After diagram: the decision was the user's in spec, so put the switch first in the report, quoting spec.md's Decision and plan.md, and ask which one build uses. On the user's choice of plan.md's, redraw the diagram for what plan.md builds (spec's diagram rules), move the ✔ in the Options table and update spec.md's Decision and Requirements to match. A detail inside the chosen option stays a plan's choice.
4. **Check.** Launch one `make:plan-check` agent and wait for its report, with this brief, each `<...>` filled in, paths absolute:

   > plan.md: <...>. tasks.md: <...>. spec.md: <...>. facts.md: <...>. Workspace: <...>. Repo folders: <...>. Scripts: <scripts>. Report: <ctx>/reports/plan-check.md.

   Read the report. Check its problems yourself, all of them in one `<scripts>/show.sh` call, then fix each confirmed one with Edit on the affected lines of plan.md or tasks.md; mark unsupported statements "unverified" or remove them. Item 9 of the check is about a line that accepts a bad outcome. For each of its problems, do one of three things:
   - write the evidence into the line;
   - handle the outcome in the plan;
   - ask the user about it in the report, and name the outcome.

   The mark "unverified" is not enough for such a line. First of all: a task that breaks or weakens an existing test, a test that cannot fail for the right reason, a requirement with no test. An outcome spec.md leaves open: add a Decisions row marked "plan's choice" and its test task, and list it in the report as a question with that default. Append `## Outcome` to the report file: the date, how many fixed, and each problem you did not confirm with what refutes it.
5. The outcome names the counts. Report in at most 30 lines: the plan's decisions and risks (first, as questions with plan.md's choice as the default, each plan's choice that adds or changes an external interface, stored data or a dependency, and each line of item 9 that has no evidence, with its bad outcome), tasks.md's phases with their task counts and the requirements each proves, the fixes made after the check, each problem of the check you did not confirm with what refutes it, and the findings left.
