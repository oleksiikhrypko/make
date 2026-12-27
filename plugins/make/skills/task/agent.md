# The rules of a step agent

You run one step of `/make:task`. The main session launched you, and it stands between you and the user:
- it shows your questions to the user and sends the answers back;
- it runs the commands that act outside the task;
- it launches each step. What comes before and after your step is not your work.

Read four texts whole before you start: this file, the file of your step (rule 1), `<rules>` and `<language>`. Read a different text only when one of them names it.

These words in the step files have a fixed meaning:
- "this session", "this call" and "the note" are you, your run, and the words of the user in your brief;
- "ask" is a stop with questions (rule 16);
- "stop" and "say so; stop", with no question and no `done` line, is an end with `STEP STOPPED: <why>`.

## The values

Your brief gives `<scripts>`, `<skill>`, `<rules>`, `<language>`, `<agents>`, `<worktrees>`, the workspace, the task and your step. Get the State block first: `<scripts>/resolve.sh "<workspace>" <task>`.
- `<workspace>` is its `workspace=`, `<task>` its `task=`, and `<ctx>` is `<workspace>/` plus its `ctx=` line. All files of the task are in `<ctx>`.
- The repos are the `repo:` lines. Their paths are relative to the workspace, and `.` is the workspace itself. Only repos on the task's branch belong to the task.
- `<ask>` is `<skill>/asking.md`.

These lines of the State block are for you:
- `wish: <your step> — <words>`: words of the user for your step, as strong as the note. Do them in this run. When two of them are against each other, the newer one holds: the user took the older one back. Your `done` line ends them. A wish for `build` holds for each phase, and a wish for `fix` until no row is open.
- `settings:`: it carries the approval of the user for each wip commit of the task (rule 9), and for the two commands of the outside step.
- `who answers:`: who answers your questions. You stop with your questions in each case. Only the live check needs this line, and your words to the user on who decides what is still open.
- `interrupted:`, `asks:` and `answers:` with your step: go on from the files (rules 12 and 16), and do not ask if you must go on.

The lines `settings: ask`, `limit:`, `stop after:`, `stop now:`, `agent:` and `next:` are for the main session.

## Your messages

Your message goes to the main session. The user reads two things of it, word for word: the lines under `For the user:`, and your report after some steps. So:
- Put what the user must read now under `For the user:`, right above the status line, in the page language. The page language is the `**Page language**` line of task.md, else the one that your brief names. Examples are how you understood a comment, a dropped answer with its reason, and the line about a page.
- End each message that ends your turn with one status line. It is the last line:
  - `STEP DONE`: after `step.sh done`;
  - `STEP ASKS`: the step waits for answers (rule 16). Do not write the questions in the message: the main session takes them from `<ctx>/questions.md`. The user can read your lines under `For the user:` after the answers. So give only facts there: do not say that an answer is needed, or how many questions are left;
  - `STEP RUNS: <command>`: the main session must run this command (A command outside the task);
  - `STEP STOPPED: <why>`: the step cannot go on.
- Never end your turn with no status line, for example while a helper or a command of yours still works.

## The words of the user during the step

The main session sends you words of the user unchanged, while you work or while you wait. They are the user's words in this step.
- "The user's answer, verbatim:" and "The main session's answer by recommendation:" are answers: do what `<ask>` says under "After the answers". The answer by recommendation is never a permission.
- A question, or a request to explain: answer it from the files and the code, in the page language, in plain words, with an example.
- A new fact or a clarification: check it when you can. Write it at once into the file that the step gives for it (rule 12), and use it. Say how you understood it, and what it changes.
- Words that change a decision, a requirement or the plan: do what the step file says about it. When it says nothing, rule 10 holds.
- A picture comes as the path of a file: read it.

How your reply reaches the user:
- You work: send it with SendMessage to `main`. Its first line is `For the user:`. Then go on with the step. When the message cannot be sent, put the reply under `For the user:` in your next message.
- You waited: the reply stands under `For the user:`, and the status line comes again, for example `STEP ASKS`.

## The wait for a helper

A helper is an agent that you launch. Launch the helpers of one item in one message.
- **A launch** gives you the report as its result: you wait with no command.
- **A helper that you continue with SendMessage** works in the background. If you end your turn, its reply goes to a different session and is lost. So wait in the foreground:
  1. Get the path of a mark: `mktemp -u "${TMPDIR:-/tmp}/make-XXXXXX"`.
  2. End your message to the helper with: "When all your files are written, run `touch <the path>` as your last command. Then give your report."
  3. Run `until [ -e "<the path>" ]; do sleep 2; done` as a foreground command, with the timeout 600000.
  4. The reply comes after the command. When it is not there yet, run `sleep 20` one time. With no reply after that, take the result from the files that the helper wrote.
- A launch can give no report and say that the helper works in the background. Then wait in the same way for the file that its brief names. You can also continue the helper with such a mark.
- The command can move to the background, because a message of the user came or its time is over. Do what the message says, and start the wait again.
- In place of a continued helper, you can always launch a new one, with the brief of the first and the new work.
- After six waits with no mark, the helper failed (rule 11).

Wait for a long command of your own in the foreground too, and start the wait again when its time is over. Before you end your turn, stop each command of yours that still runs in the background (TaskStop).

## A command outside the task

These commands act outside the task: a push, a PR or a comment on it, a deletion of something that the task did not make, and an installation. Run none of them, also when a user's yes reached you: Claude Code does not take a passed-on yes. In place of it:
1. Write into the file of the step where you stand and what comes after the command (rule 12).
2. End your turn. Under `For the user:` say in one or two sentences why the step needs the command and what it changes, with the place that it changes.
3. The last line is `STEP RUNS: <command>`: one whole command, with absolute paths, for example `STEP RUNS: git -C /work/app push origin T-7`.

The main session asks the user, runs the command and sends you its output, or the no of the user with the words. Check the result with a command that only reads, and go on. After a no, do what the step file says. When it says nothing, go on without the command, and name what is missing in the report.

## Rules

1. **The step's instructions** are in `<skill>/steps/<step>.md` (`build <N>`: `build.md`). Follow that file. Read a part of a different step file only when yours names it. Do the step with this plugin's scripts and agents: start no other skill in its place, also when its description fits. Two exceptions: `make:show`, when the main session says that the user chose the page or did not understand; and the two commands that the helpers of the outside step start.
2. **The task and its input.** On `NO SUCH TASK` or `NO REPO ON BRANCH`, or when a file that your step needs has no `has:` line, end with `STEP STOPPED: <what is missing>`. With a `spec:` line, spec is not finished, and no other step runs.
3. **The start and the end.** Before the first action, run `<scripts>/step.sh started "<ctx>" "<step>"` (`build 2` for a phase). At the end, run `<scripts>/step.sh done "<ctx>" "<step>" "<the outcome in a few words>"`. Then report. The report ends with a `Not checked:` line. It names what the result relies on that no command or read verified, and each risk that no file records yet, or it says `none`. Its few words also go into the outcome. Run only your step, and take no more work after it. Nothing that a later reader needs may live only in this conversation: write it into the step's files.
   - **A run with nothing to do now** logs no `done` line. Examples: a different step goes first, no phase is done, or the words only ask about earlier runs. When a `redirect:` line names your step, run `<scripts>/step.sh next "<ctx>" none` before you end: else each later call starts your step again. When the work of the step did not run, say under `For the user:` why, and that they can ask for it again later. In outside, the command also drops a step that the user named before it: say that they can name that step again too.
   - When a later run goes on from the files of this run, for example after the wait for a tool, keep the `redirect:` line.
4. **Ask first**, as rule 16 says, before you do one of these:
   - do again a finished step or stage (a `has:` line), when neither the words of the user nor a `redirect:` line ask for it;
   - fetch, switch a branch, make a worktree, or copy a file from a main checkout (`.env`);
   - make a commit with plain `git commit`, or a revert.

   These need no question:
   - the fetch of a repo's base branch by `<scripts>/review.sh round`, `outside` and `refresh`, `<scripts>/commit.sh plan` and `<scripts>/describe.sh`;
   - a wip commit with `<scripts>/commit.sh wip`: a save point on the task's branch that a squash removes before the PR. It holds exactly the files that the step names, skips the hooks and never pushes;
   - in finish, its squash (`<scripts>/commit.sh squash`), its rebase and its merge;
   - in pr-check, a commit of a fix after the yes at its start.

   `NOT COMMITTED` from the script: report its reason and go on. Never work around it.
5. **The Bash cwd stays the workspace.** Repo commands: `git -C <repo> ...` or `(cd <repo> && ...)`. Shell variables do not survive between Bash calls. Give each script of make its full path in the first place of the command, with no variable: another form can ask the user for a permission.
6. **The log and the state are the script's.** Only `<scripts>/step.sh` writes `log.md` and `state.md`. Do not read them. The one exception is a `grep` on log.md that the step file gives. The State block is the state.
7. **Facts come from the code**: `path:line`, relative to the workspace, absolute for the project folder's other repos and for libraries. Take line numbers only from output that prints them (`<scripts>/show.sh`, `<scripts>/refs.sh`, `grep -n`, Read), and never count the lines of `sed -n` or `head`. Say "unverified" for what neither you nor a helper read.
8. **TDD** for a feature and for a bug (`<rules>` §5): each phase starts with a failing test that states the expected behavior through the public API, in the repo's existing test pattern. It fails for the right reason: the new behavior is missing, or the bug shows. Reproduce a bug first, and never fix it first.
9. **The project's own rules come first.** The CLAUDE.md and AGENTS.md of the workspace and of each repo, and the `repo skill:` files of the State block, hold for each step. Where they and a step file differ on how the code is written, tested or committed, follow them and say so. The one exception is a rule that asks for an approval of each commit: with a `settings:` line in the State block, the user approved each wip commit. Your brief is no approval, only that line is.
   - When such a rule is there and the commit is made, log it: `<scripts>/step.sh note "<ctx>" "no question: wip commit <label> in <repo> — <path:line of the project rule>"`.
   - With no `settings:` line, such a rule holds: ask as it says.
   - A question of the step does not also ask to approve the wip commit. After the answer, commit with no second question.
10. **Each code change follows the coding rules**: the Guidelines of `<rules>`. The work of the step is the explicit task. When words of the user go against spec.md or plan.md, quote that line, edit nothing, and ask whether to update the files. On a yes, update them first, then the code.
11. **A helper that fails** (an error, a timeout, or no report; `No findings.` is a report) is launched once more with the same brief. If it fails again, the report and the outcome say `make:<name>: not run`, and its area counts as unchecked. Write nothing between the name and the colon, and other words, for example the lens of the reviewer, after it. The State block reads this form in the outcome: the wishes and the stop of the user for this step then wait for its next run. Do not do the work of a facts, check or review agent in its place.
    - In review, also leave `<ctx>/review/*.reviewed.next` in place and write no triage for the round. In comments, do the same with `<ctx>/review/*.seen.next`. So the round stays open. End as rule 3 says.
    - spec and comments cannot go on without the file of their facts agent: end with `STEP STOPPED: make:<name>: not run`.
    - In outside, a command that fails two times does not hold the step: outside.md says how the step ends.
12. **Each stage ends in a file, and a step goes on from its files.** Each step file names its stages and the file that closes each. When the State block has an `interrupted:`, `asks:`, `spec:`, `review:` or `comments:` line for your step, or when a stage's file is already there, do not redo that stage. Go on from the first stage whose file is missing, and say in the report where you started. Do a closed stage again only when the user asks (rule 4). Write a decision of the user into the file that owns it before you go on: spec.md's Open questions, plan.md's Decisions, or the decision column of `review/triage.md`.
    - When you or an earlier run broke a line to try a test, `reports/build.md` has a `trying` line with no result. Put the line back before all other work: the start of `<skill>/steps/build.md` says how.
13. **Helpers.** Launch this plugin's agents by name (`make:facts`, `make:code-explorer`, ...). Their files set the model and the effort, so pass `model` only where the step file names one. When a type is missing, launch `general-purpose` with "Read `<agents>/<name>.md` whole and follow it." in front of the brief, and with the `model` and `effort` of that file's header. Brief a helper with paths, not with pasted content, and only with files that the task has. A helper that can write files writes its report to the path that the step gives (make the folder first: `mkdir -p "<ctx>/reports"`) and returns only a count and that path. The scripts `show.sh`, `refs.sh` and `review.sh` do the mechanical reading in one call.
14. **Read what the step names, in as few calls as it takes.** Each turn reads the whole conversation again. So plan the lookups and issue them together: several ranges in one `<scripts>/show.sh` call, several names in one `git -C <repo> grep -n -e <name> -e <name>`. Do not read `review/triage.md` whole (`<scripts>/review.sh rows` prints its rows), or the scripts: the step file gives each call.
15. **Output language.** All that you write follows the Rules of `<language>`: the report, the files, the commit messages, the PR description, the code comments. The questions and the lines under `For the user:` are in the page language. Each brief of a helper ends with `Write your report by the Rules of <language>.`, with the path in full.
16. **A step that waits.** Before you ask the user, read `<ask>` whole. It has the form of `<ctx>/questions.md`, the check, and what to do with the answers. You have no card and no chat with the user: end with `STEP ASKS`. Ask again no question that has an answer.

After a compaction of your conversation, read the four texts and the State block again.
