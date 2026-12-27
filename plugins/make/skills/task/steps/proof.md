# proof

Prove the change on a real run of the project, or list the earlier runs. proof runs only when the user asks for it. It is never the `next:` step. Only its own wait for the answer of stage 3 (rule 16) makes it `next:`, until the user answers. It changes no code: a failed requirement becomes a row for fix.

Each run is a folder, `<ctx>/proofs/<YYYY-MM-DD_HH-MM-SS>/`, with `summary.md` and `data/` (rule 12). Stages and the files that close each: 3 `<ctx>/questions.md`; 4 the run folder and its `data/` files; 5 `<ctx>/proofs/<YYYY-MM-DD_HH-MM-SS>/summary.md`; 6 the rows in `<ctx>/review/triage.md`. Stages 1 and 2 write no file.

A question that this step waits on goes to `<ctx>/questions.md`, with an `asks` line in the log (rule 16). On `asks: proof`, the note is the answer to stage 3: go on at stage 4 with the recipe of questions.md. When questions.md says that the run waits for a tool, look for the tool first. With the tool, go on at stage 4. Without it, ask again: offer the run without screenshots, and no install. On `interrupted: proof`, the newest run folder with no summary.md stays as it is. Start again at stage 2, with a new question.

**The lookup.** Words that only ask about earlier runs (`when did proof last run`): run `<scripts>/proofs.sh "<ctx>"`, put its lines into the report as they are, and end with `STEP DONE`.

The lookup and the stops of stage 1 make no file. Their only log line is the `next` line of rule 3, A run with nothing to do now.

1. **After a build phase.** In the State block, look for a phase line whose two numbers are the same, for example `3 of 3 done`. Without one, say that proof runs after at least one build phase is done. End with `STEP STOPPED: no build phase is done`. Then look for the lines below in the State block. With one of them, end with `STEP STOPPED: <its step> goes first`.
   - an `interrupted:` or `asks:` line of a step other than proof: the `started` line of proof clears that line, and stage 3 writes questions.md again. One exception: a pr-check with no `agent:` line. The user stopped it, so proof goes first. The report says that pr-check goes on from its file when the user asks for it. When `reports/pr-check.md` has a `## Failure <n>` with no commit, the files that `git -C <repo> status --short` shows can be its half-done repair. Then name them under `For the user:`, and say that this run had them in the code;
   - a `review:` line that says that a round was started or is started: proof and that round can take the same round number;
   - a `comments:` line: proof and that round can take the same round number.

   Else follow rule 3: `<scripts>/step.sh started "<ctx>" proof`.
2. **The recipe.** Take the recipe from the first of these sources that has one:
   1. the `## Recipe` of the newest summary.md that proofs.sh lists;
   2. the memory notes of the indexes that `<scripts>/memory.sh "<workspace>" "<the project folder: line, if there is one>" "<each repo folder>"` prints. Read each index. Open only the notes whose index lines name a run, a local environment, a test setup or a check;
   3. the CLAUDE.md and AGENTS.md of the workspace and of each repo;
   4. a recorded run or verify recipe of the project: `.claude/skills/run-*/SKILL.md` or `.claude/skills/verify/SKILL.md`, in the workspace or in a repo. Read it, and do not start it (rule 1).

   With no recipe, the question also asks how to run the project. summary.md keeps the answer, and the memory does not change.

   A recipe with a control run gets one. For example, a note can tell you to run the released version and the new version on the same input, and to compare the output.

   Do not use the full test suite of the project as a proof. Pick the requirements of spec.md that the run can show, each with the value that the run must show.

   **A screenshot tool.** When the change has a UI, look for a tool that takes screenshots, in the tool list and with ToolSearch (`take_screenshot`). Examples are `mcp__plugin_playwright_playwright__browser_take_screenshot` and `mcp__plugin_chrome-devtools-mcp_chrome-devtools__take_screenshot`. With such a tool, offer nothing. With none, run `<scripts>/plugin.sh state playwright chrome-devtools-mcp`. The question of stage 3 then also offers one of the two plugins:
   - When one of them is `on`, the question says that the plugin is on and gives this session no tool, and it offers no install.
   - With `not checked:`, or with a no for these plugins in the `plugins:` line, offer no install. The question gives the reason.
   - `playwright` needs node 20 or newer and a browser. `chrome-devtools-mcp` needs Chrome and node `^20.19.0 || ^22.12.0 || >=23`. Say so in the question.
   - The install is for all projects of the user. Show the command: `claude plugin install <plugin>@claude-plugins-official`. With a `catalog:` line, also show `claude plugin marketplace add anthropics/claude-plugins-official`: one yes covers both. For `off`, show `claude plugin enable <plugin>@claude-plugins-official` in place of the install.
3. **One question.** Show the recipe and its source, the commands and the environment. Also show what the run touches and the requirements of spec.md that the run checks. What the run touches: files, databases, shared environments and remote services. Ask as rule 16 says, once. In questions.md the recipe stands before the first question, in a `bash` block, with its source, what the run touches and the requirements. The question itself also names each command and what the run touches. An install of a plugin is a question of its own, marked `permission`.

   On no, make no run folder and no row. Run `<scripts>/step.sh done "<ctx>" proof "not run: the user said no"`, and report.

   The yes covers only the commands that the question showed. A command that the question did not show needs a new question (rule 4).

   The answer on a plugin of stage 2, when the user wants the run:
   - On yes to a plugin, the main session installs it, because an agent does not (agent.md, A command outside the task):
     - **The command.** End with `STEP RUNS: <scripts>/plugin.sh add <plugin>`, and say above it that the yes of the user to this question is there. Go on with its output.
     - **questions.md.** Take the question about the plugin out of it. If it stays, the next run asks for the installation again: a permission does not hold for a second `asks`. The other questions keep their numbers and their words, so their answers stay. Write before the first question that the run waits for a session with the tool. Then do item 2 of `<ask>` again. Do not tell the user about a `dropped:` line for the question about the plugin: its answer did its work.
     - **The tool.** Look for it with ToolSearch. When it is there, go on at stage 4. Else log no done, and run `<scripts>/step.sh agent "<ctx>" proof none`, because this agent ends and a new one goes on. Then end with `STEP STOPPED: the run waits for the tool of <plugin>`. Under `For the user:` say that a new session or `/reload-plugins` gives the tool, and that `/make:task` then goes on with the run.
     - **`FAILED` in the output.** Put the error text into the report, and go on as after a no. The entry is then `<plugin>: install failed (<date>)`.
   - On no to the plugin, write `playwright, chrome-devtools-mcp: no (<date>)` to the `**Plugins**` line of task.md, and do the run. With no such line, add `- **Plugins**: <the entry>` before `**Created**`. With an entry on it, add `; ` and the new entry at its end.
4. **The run.** Make the run folder:

   ```bash
   stamp=$(date '+%Y-%m-%d_%H-%M-%S')
   mkdir -p "<ctx>/proofs/$stamp/data"
   echo "$stamp"
   ```

   Keep the stamp: a shell variable does not survive to the next Bash call (rule 5).
   - For each repo, write down `git -C <repo> rev-parse --short HEAD` and `git -C <repo> status --porcelain`, for the summary.
   - Run each command of the recipe, the control run too, with its output in `data/<n>-<a short name>.log`, for example `data/1-build.log`.
   - When the change has a UI and the session has a screenshot tool, use that tool. For each requirement that the UI shows, save a screenshot to `data/`. Without a screenshot tool, summary.md names each requirement that the UI shows and that has no screenshot.
   - For each requirement, write down the value that the run showed, with the data file that holds it.

   A run that cannot start (VPN off, docker down) ends as `not run` with the reason, and gives no row.
5. **The summary.** Write `<ctx>/proofs/<YYYY-MM-DD_HH-MM-SS>/summary.md` in this form:

   ```markdown
   # Proof: <task> <YYYY-MM-DD HH:MM:SS>

   - **Result**: passed | failed | not run
   - **Commit**: <repo> <short HEAD>, <n> uncommitted files; <repo> ...
   - **Where**: <local, docker, a test environment, and the host>

   ## Recipe
   <the source: a path, or "the user's answer">
   <the commands, one per line; the control run, if any>

   ## Requirements
   | Requirement | Result | Seen |
   |---|---|---|
   | R2 | passed | <the seen value> |

   ## Data
   - `data/1-<name>.log`: <what it holds>

   ## Uncommitted
   <per repo, the `git status --porcelain` lines, or none>
   ```

   The Result of a requirement is `passed`, `failed` or `not proven`. The Result of the run is `failed` when a requirement failed, `not run` when the run could not start, and else `passed`. With a `not run` result, `## Requirements` gives the reason in place of the table.
6. **A failed requirement.** Each failed requirement becomes a row for fix. Run `mkdir -p "<ctx>/review"` first: proof can run before the first review round makes that folder. Append to `<ctx>/review/triage.md` (a new file starts with `# Review triage`) with `cat >>`, and do not read the file (rule 14):
   - a heading `## <date> <time> (round <n>, proof)`, where `<n>` is one more than `grep -c '^## 20' "<ctx>/review/triage.md"` prints, or 1 when triage.md does not exist;
   - the table header `| # | file:line (symbol) | reviewer | claim | verdict | route | decision | evidence | fix |` and its separator line;
   - one row per failed requirement, with these cells (a `|` inside a cell is written `\|`):
     - the number of the row in this round, from 1;
     - the file:line of the code that the requirement rests on. On code, the brackets of the place hold only function names, with commas between them, for example `api/rates.py:8 (load, Rates.get)`;
     - the reviewer `proof run`;
     - the claim `<R#> failed: <what the run showed>`;
     - the verdict `high`;
     - the route `patch` when the smallest fix is trivial and adds no public surface, else `plan`;
     - an empty decision;
     - the evidence: the path of summary.md and the seen value;
     - the fix: the smallest fix in one line.

   A `passed` or `not run` result gives no row.
7. **End.** Run `<scripts>/step.sh done "<ctx>" proof "<result>: proofs/<YYYY-MM-DD_HH-MM-SS>/summary.md"`. After a row, `next:` is fix when no build phase is open and a review round is done (R13).

   Report the run folder, the result of each requirement with the seen value, and the rows for fix. `Not checked:` (rule 3) names, for example, a requirement that the run did not show, or a command of the recipe that did not run.
