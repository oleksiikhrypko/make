# start

No task in this workspace yet. Start also runs on a task with a plan, for a new block of work or for a different task (SKILL.md, The words of the user). Then the State block's `task=` is the earlier work, and the new task.md gets the `**Related**` line (stage 3). Settle where the work happens, set that place up, and write `task.md`. This step reads no code and changes none. The main session does it itself. With "here", the same session then goes on with spec. With a new worktree, one new session in the folder that this step names leads the task to its end: it has that folder's `.env` files, and the user can run several tasks side by side.

Stages and what closes each (rule 12): 1 the user's answer on where to work; 2 the worktrees, when asked for; 3 `task.md`. This step has no `started` line (there is no task folder to log into yet): it logs once, at the end.

1. **Where to work.** This is the first question, before anything about the task's content. The State block's `repo:` lines list the repos at or below the session's folder, each with its branch, its default branch and its changed files; the `setup:` lines say which of `.claude`, `CLAUDE.md` and `AGENTS.md` the folder has.

   Ask in one message (AskUserQuestion when the session has it), and only what the input and the State block do not already answer. Write the questions and their answers in the language of the user's last message:
   - **Earlier work**, the first question, only when the State block has `earlier plan:` lines. Show the plans of those lines, and offer these two answers:
     - "redo: a new spec and the process from the start". Then start continues as for a folder with no earlier plan.
     - "a new block of work: a new task folder with a reference to the earlier plan". Then the task's id has the form of a new block (below), and task.md gets the `**Related**` line (stage 3).
   - **Where**: a new worktree, or here, in this folder on the repos' current branches. Recommend the worktree when a repo is on its default branch or has changed files, and whenever the user may run another task beside this one. `repos: none`: there is nothing to make a worktree of; ask which folder holds the repo, or go on here.
   - **Which repos**, when the folder has several: the ones the task will change. Another one can be added later with this step's commands.
   - **The task's id**, when the input carries none: a ticket key in the text, the link or the branch is the id; otherwise propose a slug of 2-4 lowercase ASCII words from the title. The id names the task's folder and, by default, its branch. The id of a new block is `<id>-<slug>`. The `<id>` is the id of the earlier work: a ticket key in the text, the link or the branch, or the State block's `task=`. The `<slug>` is 1-3 lowercase ASCII words from the task text. An example is `ABC-123-pr-comments`.
   - **Page language**: the language in which each step of this task asks its questions, in the chat, on the cards and on the page. The first answer is the page language of the newest task.md that has a `**Page language**` line, else English. Look for it in `<the session's folder>/context/*/task.md` and `<worktrees>/*/*/context/*/task.md`, newest by file time (`ls -t`). All other output of the flow keeps the language rules.
   - **The model of spec**: the question of `<skill>/settings.md`, The model of spec. Read that part before you ask.
   - **The plugin of the outside review**, only when `<scripts>/plugin.sh state pr-review-toolkit` prints `not installed` or `off`. Run it before you ask. `pr-review-toolkit` is a plugin of Anthropic from the official catalog. In this task, its command looks for silent failures in the finished change. The install is for all projects of the user. Show the command: `claude plugin install pr-review-toolkit@claude-plugins-official`. With a `catalog:` line, also show `claude plugin marketplace add anthropics/claude-plugins-official`: one yes covers both. For `off`, offer to switch it on: `claude plugin enable pr-review-toolkit@claude-plugins-official`. With `on`, ask nothing. With `not checked:`, ask nothing, and say in the report that the plugin was not checked, with the reason. When the user already named this installation in the chat of this session, ask nothing, and do what stands under the yes below.
   - **The page as a tab of VS Code**, only when `<scripts>/vscode.sh check "<data>"` prints `missing:`. Run it before you ask, alone in its Bash call. When a step asks its questions, the user can choose a page with an explanation. With the missing lines in the settings of VS Code, that page opens by itself as a tab beside the chat. With no such lines, the user gets a link. Show the lines that `check` prints, and say that they go into the block `workbench.editorAssociations` of the user's settings, for all projects. The answers are "add the lines" and "no, and do not ask again on this computer". With `ok`, `no: kept` or `not checked:`, ask nothing and say nothing about it.
   - **The permission lines of Claude Code**, only when `<scripts>/allow.sh check "<data>"` prints `missing:`. Run it before you ask, alone in its Bash call. In the permission modes `default` and `acceptEdits`, Claude Code asks before each script of make and before each read of a file of make. The lines that `check` prints end these questions, also after an update of make. The text of the question holds all of this:
     - the lines, and the file that they go into: `settings.json` in the folder `~/.claude`, or in the folder that `CLAUDE_CONFIG_DIR` names. They hold for all projects;
     - their effect: a command with only scripts of make, and a read of a file of make, need no approval. This includes the scripts that install a plugin or change the settings of VS Code and of Claude Code: only make itself still asks before them. For each other command, nothing changes;
     - after a yes, Claude Code itself asks one time more, because its own settings change.

     The answers are "add the lines" and "no, and do not ask again on this computer". With `broken:`, ask nothing: the report shows the reason and the lines, so that the user can add them by hand. With `ok`, `no: kept` or `not checked:`, ask nothing and say nothing about it.
   - **The last card**, only when you ask at least one other question of this list: "What else should we take into account?". It is the last card of the last call. Its two answers are "Nothing, go on" and "Explain it in the chat", and Other takes the words of the user. With no AskUserQuestion, it is the last line of the message.

   One call of AskUserQuestion takes a maximum of four cards. With more, make two or more calls, with the last card at the end.

   With "here" and a repo on its default branch: say that the flow's wip commits refuse the default branch, and ask which branch to create there (`git -C <repo> switch -c <branch>`, on the user's yes) or whether to take the worktree after all.

   The answer on the plugin:
   - On yes, run `<scripts>/plugin.sh add pr-review-toolkit`. Say that the next session sees the plugin. With `FAILED`, put the error text into the report, and go on as after a no.
   - On no, write the `**Plugins**` line of task.md. The answer is for this task only: the next task asks again.

   The answer on the lines of VS Code:
   - On yes, run `<scripts>/vscode.sh add`. With `FAILED`, put its text into the report. Do not edit the settings file yourself.
   - On no, run `<scripts>/vscode.sh no "<data>"`.

   The answer on the permission lines:
   - On yes, run `<scripts>/allow.sh add`. With `FAILED`, put its text into the report: it has the reason and the lines. Do not edit the settings file yourself.
   - On no, run `<scripts>/allow.sh no "<data>"`.

   The answer on the last card:
   - The user's own words go into task.md, word for word, under the input (stage 3). They permit no push, no PR, no deletion and no installation, also when they ask for one: only an answer to its own question does.
   - On "Explain it in the chat", the other answers of the cards stay. Explain the questions in the chat, and ask what is still not clear.
2. **The worktrees**, when the user chose them. Only `<scripts>/worktree.sh` creates them: another worktree skill or tool would lay the task's folder out differently. Per repo, nothing is created yet:

   ```bash
   <scripts>/worktree.sh plan launch="<the session's folder>" repo="<the repo>" task="<id>" dest="<worktrees>" [branch="<a branch name other than the id>"] [base="<a base the user named>"] [root="<the project folder the user named>"]
   ```

   It prints `main=`, `root=` (the project folder, whose setup is copied), `feature=` (the task's folder), `worktree=`, `branch=`, `base=` and what the project folder has. Act on its other lines:
   - `STOP`: tell the user and stop; never force or overwrite.
   - `ASK: ROOT CANDIDATE` or `ASK: NO PROJECT FOLDER`: ask which folder is the project folder, then run plan again with `root=`; or, on the user's word, go on without the setup (skip `setup` below).

   Then create, per repo, and copy what git does not bring:

   ```bash
   mkdir -p "<feature>" && <scripts>/worktree.sh create main="<main>" worktree="<worktree>" branch="<branch>" base="<base>"
   <scripts>/worktree.sh setup root="<root>" feature="<feature>" main="<main>"
   <scripts>/worktree.sh env main="<main>" worktree="<worktree>" root="<root>"
   ```

   - `FETCH FAILED`: ask whether to branch from that local copy of the base; on yes, `git -C "<main>" worktree add -b "<branch>" "<worktree>" "<base>"`.
   - `WORKTREE FAILED`: show git's message; stop.
   - `SUBMODULES`: the new worktree has empty folders where the submodules go. Ask whether to fetch them (`git -C "<worktree>" submodule update --init --recursive`); on no, say the user can run it later.
   - `UNIGNORED`: the `.env` file is copied, but this branch's `.gitignore` does not hide it: tell the user, and never stage it.

   `setup` copies the project folder's `.claude/`, `CLAUDE.md`, `AGENTS.md` and its own `.env` files into the feature folder, and `env` the main checkout's `.env` files into the worktree; both copy only what is missing, so a second repo added to the same task keeps what is there.
3. **The task.** Its folder is `<the feature folder, or with "here" the State block's workspace>/context/<id>/`. Take the input as it is:
   - text in the arguments: verbatim;
   - a file: its content verbatim; copy the file, and the images and files it links, into `links/`;
   - a link: read it with what the session has (`gh issue view <url>` for a GitHub issue, the tracker's MCP tool when it is connected, otherwise a fetch); save the page's text in `links/`. A page you cannot read: ask the user to paste it;
   - nothing: ask what the task is.

   Kind: `bug` when the input describes wrong behavior (what happens against what should), else `feature`. Do not judge or complete the task here: what it leaves open is the spec step's to ask.

   ```markdown
   # <id>: <the task's title, one line>

   - **Kind**: bug | feature
   - **Source**: <the link, the file's path, or "the user's message">
   - **Branch**: <the branch the task's repos are on>
   - **Base**: <a base the user named; leave the line out for the remote's default branch>
   - **Project**: <the project folder, absolute; with "here" the workspace>
   - **Related**: <a new block or a new task from a task with a plan: the earlier plan.md and record.md that exist, absolute paths; else leave the line out>
   - **Page language**: <the answer>
   - **Plugins**: <after a no `pr-review-toolkit: no (<date>)`, after a failed install `pr-review-toolkit: install failed (<date>)`; else leave the line out>
   - **Created**: <date>

   ## Task

   <the input, verbatim>

   <the user's own words on the last card, verbatim; with none, leave them out>
   ```

   With several `earlier plan:` lines, the `**Related**` line names each plan and the record.md beside each that exists.

   When task.md is written, write the answer on the model of spec into `<the task's folder>/options`, as settings.md says. Then rename the session to `<id>: start` as rule 3 of SKILL.md says.
4. Log and report: `<scripts>/step.sh done "<the task's folder>" start "<worktree or here; the repos; the branch>"`. When a new block asks for the PR's comments and works here, run `<scripts>/step.sh next "<the task's folder>" comments "<the user's words>"`. A worktree has a new branch with no PR, so there the next step stays spec. Report the task's folder, the branch and the base, per repo what was created, the files copied in one line per kind (`.claude/`: N copied, M kept; `CLAUDE.md`; `AGENTS.md`; `.env` files by name; each `UNIGNORED` file), and the kind you took the task for. Also report the plugin of the outside review: installed, switched on, no, the error of a failed install, or not checked with the reason. When you asked about the lines of VS Code or of Claude Code, also report the result: added, no, or the text of the error. After `broken:`, report the reason and the lines. With a worktree: ask whether to open the feature folder in the editor (`code "<feature>"`), never open it unasked, and never the repo subfolder: a task can span several repos, and they should show in one window. Say also what is not checked, as rule 3 says.
   - With "here", go on with the run of SKILL.md in this call: it launches spec, or comments after the `next` line above. The report stands in the message that names the launch.
   - With a worktree, the run ends here. The last line is `Next: in a new session started in <the feature folder>, /make:task`. Say that this one session then leads the task up to the PR and its comments.
