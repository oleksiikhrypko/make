# description

Part of the record step. A description a reviewer reads in a minute: what was wrong or missing, what this PR changes, what it leaves open, which tests show it. It is a short story a reviewer can follow, from what the user did to what the code does now, in plain words and short sentences: theses, one idea per line, plus a Before/After diagram pair. It is not a list of links and numbers. It is written for the reviewers of the PR, in English.

This file is the whole shape of the description, and it needs no other document. Write no section it does not name: what proves the chain stands inside the chain.

## Material

```bash
<scripts>/describe.sh "<workspace>" "<ctx>" <the State block's base: line, else -> <each repo: line's path, quoted>
```

It prints the task, the records, the previous description and, per repo, the commits, the stat, the code diff and the tests of the branch's work that is not on the base yet. `FETCH FAILED`: go on, and say in the report that the base may be stale. The output is the material. Read more only to check a claim (see below) or when a `[cut: ...]` hides the part you need. Look at an image only when neither the task text nor the records quote the real example.

## Rules

1. **Only this PR's work**: the `commit:`, `uncommitted:` and `new file:` lines and the diff. Records and the log also cover earlier rounds: at most one sentence of context, never under Fix or Tests.
2. **Nothing to describe**: `merged:` plus `no work` in every repo means the work is already on the base. Say so and write no description.
3. **Not fixed yet**: no repo, or `no work` without `merged:`. Describe the problem anyway. Fix says `Not fixed yet.`, plus one line `Planned: ...` when spec.md has a decision.
4. **Read-only**: write only the description files. No commits, pushes, branch switches, PR edits, agents.

## Write

One file: `<ctx>/description.md` when one repo has work, `<ctx>/description.<name>.md` per repo when several do (`<name>` is the repo's name in the material's `=== repo:` line).

Bug:

````markdown
## Problem

<One line: where and on what build, what the user did, the real example quoted.>

1. **<Lead-in>.** <One sentence with the real values.>
2. **<Lead-in>.** <One sentence; a one-line flow `A | B | C` when the order matters.>
3. **<What the user saw>.** <One sentence.>

```mermaid
sequenceDiagram
    <Before: the path the chain describes, ✗ where it goes wrong>
```

## Fix

- <What the code does now, as behaviour: what sets the new state, what clears it, what still works as before.>

```mermaid
sequenceDiagram
    <After: the same participants, this PR's changes inside rect>
```

## Not covered / open

- <Limits and unverified parts. Leave the section out when there are none.>

## Tests

- `TestName`: <what it checks, a few words>.
````

Feature: `## Why` (the need and the user's scenario with a real example, a chain only when there is one) instead of Problem, `## Change` instead of Fix; the diagrams go in the same places.

Take bug or feature from the material's `kind:` line. Ask only when the commits clearly say otherwise.

Limits:
- 2-4 chain steps, 1-4 Fix bullets, 0-3 open items, one sentence each. The text fits in about 20 lines, the diagrams not counted.
- The chain runs from the user's action to the failure and ends with what the user saw; when it matters, also with why the failure was silent or missed.
- Evidence stands inside the chain, as the one log fact or number that proves a step (`in 9 of 11 runs`): no section of its own, and not every number. The Evidence can be one fact of the latest passed proof run that record.md lists.
- Tests: one line per test or per group of related tests (`TestA`, `TestB`: ...). Use the test names and subtest names in the material. Do not claim results ("passes").
- No `file:line` lists, tables or measurement dumps. Use a number only when it carries the point. Keep a ref only when a reviewer needs it: the base commit that caused the bug, the other repo's PR. Never this branch's hashes, because a rebase changes them.
- `previous:` description: keep its points that are still true, in this short shape, then replace the file.
- Several repos with work: one file each. The Problem is shared, the Fix belongs to the repo, and each file names the other repo's branch.

## Diagrams

Two mermaid `sequenceDiagram`s, drawn by GitLab, GitHub and VS Code's markdown preview: Before at the end of Problem (Why), After at the end of Fix (Change). They show who calls whom and in what order; rules and numbers stay in the text.
- **Participants**: the 3-6 components on the path, one component each (a service, package, queue, external system or store, not a domain noun that spans the UI and the store), the same ones in the same order in both. After may leave out one it never touches; a component this PR adds goes last, in After only. Each id is one ASCII word that is not a mermaid keyword (`end`, `opt`, `alt`, `loop`, `par`, `rect`, `box`, `link`, `note`, `critical`, `break`), its `as` label a short name.
- **Before**: the path the chain describes, with the real example's values (feature without a chain: the user's scenario as it runs today). A `Note` with ✗ at the hop where it goes wrong, then what the user saw; feature: ✗ at the hop where the asked-for behavior is missing. When the real example's failing hop is not known, draw what was verified (what was sent, stored or shown) and leave the cause to Not covered / open; never draw one reading as the path.
- **After**: the path once this PR is in. Inside `rect rgba(46, 160, 67, 0.15)` … `end` goes what this diff changes: changed code, a message whose content this diff changes even when its sender's code does not, and each new rule as a Note worded as the rule with its condition ("rule: ... when ..."). Outside it: hops copied from Before, Notes on what still works as before, and the other repo's changed hop. What a model or another system then does stays outside the rect, as a Note naming its proof and what that proof covered, or is left to the text. A prompt, instruction or config change: draw what is sent ("instructions: ...").
- **Each message is a claim**: its text, its sender and its place in the order. Keep the order in which the code runs and the events happen. Fold events into one arrow only when nothing happens between them, and never the two events whose order matters; a Note cannot repair an arrow's order. Mark only the doubtful part "(unverified)": an assumed actor, or the part an open item questions. A hop shown only in a sandbox or a test says so.
- **Size**: at most about 8 arrows and Notes together; labels under about 60 characters per drawn line, a Note at most 2 lines; the real example in full only in the Problem line. Each diagram under 1800 characters between its fences, indentation included, because GitLab's MR page draws a longer one only after the reviewer clicks Display.
- **Text**: no `file:line`, hashes or `[F3]` fact refs. No `;` (it breaks the diagram) or `#` (it silently cuts the text). `<br/>` breaks a line in a Note.
- **Leads**: the diagrams of spec.md's Overview and of the previous description. Keep their participants and a Before that still holds; redraw After from this diff.
- **Several repos**: the same Before in each file. Each After puts only its own repo's diff in the rect and shows the other repo's changed hop outside it, with that hop's conditions, labelled with that repo's PR (or branch), adding the participant it needs.
- **Leave out**: both, when the change alters no call, message or stored value between components (a rename, a refactor, a log line); Before, when nothing runs today (a new capability); After, when it is not fixed yet (rule 3).

## Check as you write

A claim needs a raw source. The records, the log and the previous description are leads.
- Fix, Change, Tests: only what the diff and the test names in the material show.
- What the user did and saw: the task text in the material, or the real example quoted in a record.
- A cause or a number taken from a lead: confirm it in the diff, or with one short read of the file:line the lead names. If it is not confirmed, drop it or mark it "(unverified)". Do not search session logs or data for more.
- Diagrams: a Before message is a claim like a chain step, from the same sources or marked "(unverified)" in its text; inside After's rect, only what the diff shows.

## Report

In the record step's report:
1. `Written for: reviewers of the <repo> PR.`
2. Each description in a block fenced with four backticks, then its path; its markdown preview (⇧⌘V) shows whether the diagrams draw (GitLab and GitHub use their own colours).
3. Sources: one short line per Problem or Why claim, per number and per Before message the chain does not cover (claim → the original file's line, not the material's; a commit or a log line). For Fix, Tests and After's rect write only "the diff".
4. What is unverified or was dropped, and any diagram left out and why.

## Example

````markdown
## Problem

Reported on v2.14.0. The user selects 250 invoices, one of them voided, clicks Export CSV and gets a file with 199 rows.

1. **The export reads pages of 100.** It asks the store for the next page until one comes back with fewer than 100 rows.
2. **The store filters after it cuts the page.** The voided invoice is dropped from page 2: `100 | 99 | page 3 never asked`.
3. **The loop takes page 2 for the last one.** The 50 invoices of page 3 are not exported.
4. **Nobody is told.** The file is valid CSV and the screen says "Export complete: 199 invoices".

```mermaid
sequenceDiagram
    participant U as user
    participant EX as export service
    participant ST as invoice store
    U->>EX: Export CSV, 250 invoices selected
    EX->>ST: page 1, limit 100
    ST->>EX: 100 rows
    EX->>ST: page 2, limit 100
    Note over ST: the voided invoice is dropped after the page is cut
    ST->>EX: 99 rows
    Note over EX: ✗ a short page is taken for the last one
    EX->>U: "Export complete: 199 invoices"
```

## Fix

- The store returns `has_more` with every page, computed before the voided rows are dropped. The export stops only when it is false.
- A page can still be short. The export reads nothing from its size any more.

```mermaid
sequenceDiagram
    participant U as user
    participant EX as export service
    participant ST as invoice store
    U->>EX: Export CSV, 250 invoices selected
    EX->>ST: page 2, limit 100
    rect rgba(46, 160, 67, 0.15)
        ST->>EX: 99 rows, has_more true
        Note over EX: rule: stop only when has_more is false
        EX->>ST: page 3, limit 100
        ST->>EX: 50 rows, has_more false
    end
    EX->>U: "Export complete: 249 invoices"
```

## Tests

- `TestExportReadsPastAShortPage`: a voided row on page 2 no longer ends the export.
````
