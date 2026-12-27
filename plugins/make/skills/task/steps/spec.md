# spec

Changes no code. Helpers gather the facts and check them at the code; you reason on them; the user answers before the decision is worked out. Writes `<ctx>/facts.md` and `<ctx>/spec.md`: the specification the plan is built from.

Five stages, each closed by a file (rule 12). The State block's `spec:` line names the last closed stage; with no such line and no `has:` line for facts.md, start at stage 1.

| Stage | Who | Closed by |
|---|---|---|
| 1 task | you | the questions for the facts agent |
| 2 facts | one facts agent (opus) with two explorers (sonnet) | `facts.md` |
| 3 options | you | spec.md with `**Status**: options` |
| 4 decision | you, with the user's answers | `**Status**: decided, not checked` |
| 5 check | one check agent (opus) | `**Status**: checked <date>` |

From stage 3 on the note of the call is the user's answers, or a new fact. A run that starts at stage 3 or later reads the task, facts.md and spec.md first: it has nothing but the files.

**Words of the user in this step** (a new fact, a picture, a wish for the solution) are material for the spec, at each stage. Write a fact into facts.md as the next `F` item, marked `the user, <date>`, and a requirement into Requirements, or into Open questions before the decision. With no facts.md yet, write it into the Task section of task.md, as `- The user on <date>: <the words>`. When the words change an open question or its options, write the question again. When they change the decision, do stage 4 again, then stage 5.

1. **Task.** The State block shows the task's text when spec has not started; otherwise read the `task file:`. Read the images and files it links and the files of its `**Related**` line; a linked page you read that no file holds: save its text in `<ctx>/links/`. No real example of what the user sees (bug: the wrong result and the expected one; feature: what cannot be done today): ask for it before anything else; any other gap becomes a question in stage 3. Kind: the State block's `kind:`.

   Checkouts can be stale. Run `<scripts>/staleness.sh "<workspace>" "<the project folder: line, if there is one>"` once (no fetch): per repo, its HEAD, how far it is behind origin/HEAD, the newest commit its remote view holds and the last fetch attempt (a `LOCAL` origin means another checkout provides that view). Keep the lines for the facts agent. A changed repo whose remote view is old, or a sibling far behind: a question in the report (fetching needs the user's OK, rule 4).

   The memory can name a way to get data that the code does not hold, such as a proxy or a gateway. Run `<scripts>/memory.sh "<workspace>" "<the project folder: line, if there is one>" "<each repo folder>"` once: it prints a `memory:` line for each memory index of these folders, and of the main checkout of a worktree. Keep the lines for the facts agent and the check agent.

   A task.md with no `**Page language**` line comes from a start step that did not ask for it. Ask once for the page language, with the other questions of this stage. The first answer is the page language of the newest task.md that has a `**Page language**` line, else English. Look for it in `<workspace>/context/*/task.md` and `<worktrees>/*/*/context/*/task.md`, newest by file time (`ls -t`). Write `- **Page language**: <the answer>` into the header of task.md, before `**Created**`.
2. **Facts.** Write the questions the decision will need answered: two groups of 3-6 concrete questions drawn from the task, one group per explorer.

   Feature:
   - **Change site and tests**: the path the task changes, from its entry point to its output; where the change hooks in; where the change alters what is stored or sent, today's code that reads it back (after a rollback, that code meets the new shape); every call site of a constructor or function whose signature would change; the library behavior the design relies on (how a value is parsed, what invalid input does), read in the library's source; how this code is tested: the test file and style, its fakes (and their fields no test uses yet), what a new test must set up, the single-test command.
   - **Boundaries**, in the project folder's other repos and deploy config: follow the changed output to every consumer and the input back to its producer; at each hop the size limits, dedup keys, rate limits, timeouts and redelivery the change can hit, quoted. Where the change alters a shape another deployed reader decodes (field, type or tag, enum value, subject, column): how that reader's code treats the new shape today, and what old-shape data stays after the deploy (stored rows, messages in the stream and their retention); a rolling deploy and a rollback mix both. When the change adds state, a cache, a timer or a subscription: how many instances run the changed code and whether each gets every message or shares a queue group or durable, quoted from deploy config. No repo-wide pattern or convention searches; do not re-read the changed repo.

   Bug:
   - **Failing path**: from the entry point the bug names to where the wrong result appears; where and why it leaves the expected path; root-cause candidates.
   - **Around the path**: the inputs and config that reach it (who writes them, what checks them), its callers and error handling, other consumers of the same input or output in the project folder's repos and deploy config that a fix would affect (when a fix would change a shape they decode, or add state, a cache, a timer or a subscription: the two questions Boundaries asks about that), and the tests on the path: the closest existing test to put a repro next to, its pattern, the single-test command.

   Both kinds, in the group it fits: the rule the code already states about the behavior in question (a test that asserts it, a validation and its message, a doc or a comment), quoted. Where the task does not say what the product means to do, this is the evidence.

   A `report.md` with a `**Research**:` line, as the task or as a file that it links, is a report of /make:research. Its facts are in the `facts.md` that it links. Then:
   - Group A starts with this task, for the facts agent itself and not for an explorer: "Check each fact of <the path of the linked facts.md> again: at its lines in the repo folders as they are now, or with its own command, and no wider one. Its paths are relative to the workspace of the research: make them fit this workspace. Write each fact into the new facts.md with a new number. A fact that holds stays as it is. When only its line changed, correct the line. When it is wrong, write what the lines say now, and that the report says something else."
   - The cause that the report names is a claim, and no fact. Group A also asks whether the code of now shows this cause, and what speaks against it.
   - The other questions ask only what the report and its facts leave open. Before you write a question, look for its answer in both files. Leave out each part that they answer, also a quote of a doc or a test. A group with no open question gets the questions on the fix: the callers, the consumers and the tests.
   - The page of the report (`index.html`) repeats the report. Do not read it, and end the questions of the brief with: "Do not read <the path of index.html>, also not with a command on the whole folder: it repeats the report."

   Launch one `make:facts` agent and wait for its report, with this brief, each `<...>` filled in, paths absolute:

   > Task file: <path>; it links: <images, files, saved pages, the files of its Related line, or nothing>. Kind: <feature or bug>. Workspace: <...>. Repo folders: <...>. Project folder: <... or none>. Go module cache: <... or none>. Staleness: <the staleness.sh lines>. Memory: <the memory.sh lines, or none>. Scripts: <scripts>. Write the facts to <ctx>/facts.md. Questions, group A: <...>. Questions, group B: <...>.

   It returns the path, the counts and what it could not settle. Do not read the explorers' material and do not check the facts yourself: that is the agent's work, and keeping it out of this session is what leaves the session's context for the reasoning.
3. **Options.** Read the task and facts.md whole. The facts are the ground: an `unverified` fact is a guess, and nothing may rest on one without saying so.

   A fact you still miss, to tell two options apart or to settle the root cause:
   - Before you write the options, send each `unverified` fact that an option, a requirement or a question rests on back to the facts agent, with the sources to try. The sources are the memory notes and the CLAUDE.md lines that name a way to get the data. Send them as the last item of this list says: it is one of its two rounds. Only a fact that stays `unverified` after that round reaches spec.md.
   - at most five line ranges: read them yourself in one `<scripts>/show.sh` call, and add each one you rely on to facts.md as the next `F` item, marked `verified (session)`;
   - anything bigger: new questions for the facts agent. Continue it with SendMessage, and wait for its reply in the foreground, as `<skill>/agent.md` says (The wait for a helper). If it is gone, launch it again with the brief above, the new questions in place of the groups, and "round 2: add to the existing facts.md and keep its numbers". At most two more rounds.

   Write `<ctx>/spec.md`, at most about 11 KB when finished. Stage 3 writes the header, the Overview without its After diagram and its Live check line, Problem, Findings and Open questions; stage 4 adds the rest.

   ````markdown
   # Spec: <title>
   **Task**: <task file> | **Kind**: feature or bug | **Date**: <date> | **Facts**: [facts.md](facts.md)
   **Status**: options: waiting for the user's answers
   ## Overview
   - **What the user sees**: the task's real example; bug: the wrong result, feature: what cannot be done today.
   - **Why**: bug: the root cause; feature: where the change hooks in. One sentence.
   - **What we change**: stage 3: `not decided: A or B, see Open questions`. Stage 4: the decision, one sentence.
   - **Still open**: the open questions that could change the decision.
   - **Live check**: stage 4: `yes: <where a person sees the change>` or `no: <why>`.
   ### Before
   ```mermaid
   sequenceDiagram
   ```
   ### After: option <letter>
   ```mermaid
   sequenceDiagram
   ```
   ### Options
   | | What changes, where | Assumes | Cost | Risk |
   |---|---|---|---|---|
   | A | | | | |
   | **B ✔** | the chosen one | | | |
   ## Problem
   Feature: the behavior the task asks for, with its edge cases (zero, empty, invalid and boundary inputs). Bug: expected vs actual, with the task's evidence.
   ## Findings
   The facts are in facts.md, cited as `[F3]`; no path:line stands here that facts.md does not hold. Bug: the root-cause chain hop by hop, each hop with its facts; then the other callers of the root-cause function and whether each gets the wrong value too; then regression or not, with the fact that shows it. Feature: the path the change touches, from its entry point to its output, each hop with its facts.
   ## Decision
   The chosen option of the Overview's table and why; why not the others; what it assumes, each assumption with the fact or the user's answer that backs it.
   ## Requirements
   Numbered, `R1`, `R2`, ...: what must hold once the change is in, seen from outside the code, one behavior each, with its acceptance: given what, when what, then what, with real values. Bug: `R1` is the expected behavior for the task's real example; then what must stay as it is today. Feature: one requirement per behavior the task asks for, the edge cases of Problem among them, in the order of their value to the user.

   **Out of scope**: what this change does not deliver: the parts of the task the decision leaves out, and what the defaults of the open questions exclude.
   ## Risks
   Downstream and operational effects with their facts and numbers (sizes, timeouts, retries, and the instance count when the change adds state), and what the plan does about each.
   ## Tests to write first
   Each test: file, the existing test or fake it extends, what it asserts, the requirement it proves (`R2`), the failure it must show before the code exists, the command. Each requirement, each edge case in Problem and each limit in Risks that the change must handle gets a test input that hits it (a row in the existing table where there is one), so code that handles only the happy path fails. Bug: when another caller of the root-cause function gets the wrong value too, one more failing test through that caller, so a fix in the named caller alone stays red.
   ## Open questions
   Numbered; each with the evidence that bears on it and the default. First the questions whose answer changes the option. An answered one says `Decided on <date> by the user: <answer>`.
   ````

   **Options**: 2-3 ways to do it, one row each. `Assumes` is what must hold for the option to be right and what the code alone cannot tell: who owns a value, which behavior must not change, what the user expects to see, what other teams or systems rely on. Each assumption ends with the fact that states it (`[F7]`: a test, a validation, a doc) or with `not backed`.

   **Questions that change the option**: every `not backed` assumption of an option you would take, and every point where the facts leave two options standing. Write each as a choice the user can make without reading the code: `If <what holds in the product>: A. If <the other>: B.`, then the evidence, the default, and what the default assumes. The other open questions follow, with their defaults.

   **Diagrams** are mermaid `sequenceDiagram`s, which VS Code's markdown preview draws:
   - Participants: the 3-7 components on the path (service, package, queue, external system, store), the same ones in the same order in both diagrams; each id one ASCII word that is not a mermaid keyword (`end`, `opt`, `alt`, `loop`, `par`, `rect`, `box`, `link`, `note`), its `as` label a short name.
   - Messages: the task's real example (the actual value, line or request), only the hops that matter to the change, at most about 12, in the order the code runs, labels under about 60 characters. Each ends with the facts it rests on, `[F3]`, or `(unverified)`.
   - Before: today's path. Bug: a `Note` with ✗ at the hop where it goes wrong and what the user then sees. Feature: a `Note` where the asked-for behavior is missing.
   - After: the decision's path, new and changed hops inside `rect rgba(46, 160, 67, 0.15)` … `end` (readable in light and dark themes). A second After diagram only for an option the user may still pick that changes other hops.
   - No `;` (breaks the diagram) or `#` (silently cuts the text) in any text; `<br/>` breaks a line in a Note.

   The Overview is for a reader who has not read the rest: plain words, nothing the sections below do not say.

   No question changes the option (one option fits the facts, and every assumption it makes is backed): say so and go straight on to stage 4 in this call.

   **The questions to the user.** Otherwise this stage ends as a step that waits (rule 16): `step.sh asks`, and no `step.sh done`. The set in `<ctx>/questions.md` has each question of Open questions, with the same numbers. The answers of a question are its options, and the default is the recommended one. Each answer says what it changes in the solution for the user of the product.

   The report stands before the text of the set, in at most ten lines:
   - the change site or the root cause as file:line, and what stays `unverified`;
   - which option you would take on the defaults and why, in two lines;
   - that spec.md's markdown preview (⇧⌘V) shows the Before diagram and the options;
   - that after the answers come the questions on the settings of the next steps, while you write the decision. This line comes only when the State block has a `settings: ask before the run:` line.

   Put these lines under `For the user:`, in the page language.

   The decision is not written before the user answers.
4. **Decision**, once the user has answered: the message with the answers, `<ctx>/answers.md`, or the note; `defaults` takes every default. While a question has no answer, ask it as `<ask>` says, and stop. With `**Status**: options` and no set of this step in `<ctx>/questions.md`, the file is from an earlier version: write the set from Open questions first. A note that changes an answer or picks another option after the stage is closed (even after the check): do this stage again with it, then stage 5. A question of stage 4 or 5 that this step waits on goes to `<ctx>/questions.md`, with an `asks` line in the log (rule 16).
   - Match each numbered answer to an option of its question. The user's own words under a number are the answer to that question, also when they match no option. Ask again only when you cannot tell what they decide. The comment is no answer to a question: `<ask>` says what to do with it (After the answers).
   - Write each answer into Open questions: `Decided on <date> by the user: <answer>`. Then run `<scripts>/ask.sh used "<ctx>"`. With own words or a comment in the answers, send how you understood them to the user at once, with SendMessage to `main` under the line `For the user:`: stage 5 takes some minutes. An answer that contradicts a fact: quote the fact with its path:line and ask before going on. An answer that needs a fact facts.md lacks: stage 3's rule for a missing fact. An answer that names an option the table lacks: add its row, with what it assumes.
   - Finish spec.md with Edit on its lines, not a rewrite: the ✔ in the Options table, the Overview's What we change and Still open, the After diagram, Decision, Requirements, Risks, Tests to write first. Set `**Status**: decided, not checked`.
   - Write the line `- **Live check**: ` of the Overview: does a person see the change? After the first review, make then offers the user 3 to 5 steps to try by hand. The scripts read this line, so keep its form.
     - `yes: <where>` when a person can see a requirement with own eyes: on a screen, in the output of a command, in a file or a message that a person reads. `<where>` is a few plain words, for example `yes: the booking screen of the app`.
     - `no: <why>` when only other code meets the result, for example `no: only the queue between two services`.
     - When you are not sure, write `yes`: a wrong yes costs one question, and a wrong no costs the check.
   - Requirements say what, never how: no file, function or type names (those are the plan's). Nothing in them goes past the task, the user's answers, the user's comment and the Decision; the task's explicit names, values and formats are binding and stand in them as written.
   - The State block has a `has:` line for plan.md and this stage changed the decision, a requirement or a test: `<scripts>/step.sh next "<ctx>" plan "redo: spec.md changed on <date>: <what, in a few words>"`. The plan step then reworks plan.md and tasks.md.
5. **Check.** Launch one `make:spec-check` agent and wait for its report, with this brief, each `<...>` filled in, paths absolute:

   > spec.md: <...>. facts.md: <...>. Task file: <...>. Workspace: <...>. Repo folders: <...>. Project folder: <... or none>. Go module cache: <... or none>. Memory: <the memory.sh lines, or none>. Scripts: <scripts>. Report: <ctx>/reports/spec-check.md.

   Read the report. Check its problems yourself, all of them in one `<scripts>/show.sh` call, then fix spec.md with Edit on the affected lines only: correct what is wrong, mark unsupported claims "unverified" or remove them, and correct a wrong fact in facts.md too. Recheck Decision, Requirements, Risks and the Overview against the corrections. A correction that overturns the decision: put it first in the report and ask; never switch options silently. Append `## Outcome` to the report file: the date, how many fixed, how many marked unverified, and each problem you did not confirm with the path:line or output that refutes it. Set `**Status**: checked <date>`. When this stage asks a question, keep `**Status**: decided, not checked` until the answer, so that the `spec:` line holds back the later steps (rule 2). On `asks: spec` after a question of this stage, the note is its answer: an answer that keeps the decision goes on as the last two sentences of stage 6 say, with no check again; an answer that changes it does stage 4 again, then this stage with the check.
6. The outcome names the decision and the check's counts. Report in at most 25 lines: the Overview's five lines, the change site or the root cause with file:line, the decision with what it assumes and who backed each assumption, the requirements in a line each, the main risks, the questions still open with their defaults, and the check's result (fixed, marked unverified, not confirmed); then that spec.md's markdown preview (⇧⌘V) shows the Before and After diagrams.

   When stage 5 asked no question, end as rule 3 says.

   When stage 5 asked a question, wait for the answer as a step that waits (rule 16). Do not run `step.sh done`: the answer can change the decision. An answer that changes the decision does stage 4 again, then stage 5. An answer that keeps the decision goes into Open questions, and stage 6 ends as the paragraph "When stage 5 asked no question" says. Before that end, set `**Status**: checked <date>`, and do not run the check again.
