---
name: show
description: Draw one web page that explains a problem, a process or a choice to a person who does not know the system - a short intro, a simple diagram, one real example. Offer it in one line at the end of the reply when the user says that an explanation is not clear, asks to explain something in detail or how it works, or has to choose between options that need more than a few sentences. Run it only after the user's yes, or when a step of another skill calls it. After a no, do not offer it again on that topic.
argument-hint: "[what to show]"
allowed-tools: Bash(${CLAUDE_PLUGIN_ROOT}/scripts/resolve.sh *) Bash(${CLAUDE_PLUGIN_ROOT}/scripts/ask.sh *)
---

# make:show

One web page explains what the user picks. When an answer of the user waits, the page also takes the answer. You do not draw, and you do not read the guide: a copy of you does both, so that this conversation stays small.

The user starts it with the slash command. A step starts it when the user chose the page, and `/make:research` for the page of its report. In a conversation, offer a page only in the three cases of the description, in one line, and start it after a yes.

## State

!`${CLAUDE_PLUGIN_ROOT}/scripts/resolve.sh "${CLAUDE_PROJECT_DIR}"`

If the block above has none of `task=`, `NO TASK`, `SEVERAL TASKS` and `NO SUCH TASK`, run `<scripts>/resolve.sh "<the session's folder>"` yourself.

- `<workspace>` is the State block's `workspace=`, or the session's folder with no such line. `<task>` is its `task=`, and `<ctx>` is `<workspace>/` plus its `ctx=` line.
- `<scripts>` is `${CLAUDE_PLUGIN_ROOT}/scripts`, `<guide>` is `${CLAUDE_PLUGIN_ROOT}/skills/show/guide.md`, `<ask>` is `${CLAUDE_PLUGIN_ROOT}/skills/task/asking.md` (how to write a set and use its answers), `<showing>` is `${CLAUDE_PLUGIN_ROOT}/skills/task/showing.md` (how to show it and take the answers), `<language>` is `${CLAUDE_PLUGIN_ROOT}/skills/apply_language_rules/SKILL.md`, `<agents>` is `${CLAUDE_PLUGIN_ROOT}/agents`.
- `NO REPO ON BRANCH` and `NO REPOS` do not matter here: the lines after them still hold.

Run each command alone in its Bash call, with its full path in the first place. The permission for the commands ends with a later message. So when you go on in a later turn, for example after the report of the copy, first call the Skill tool with `make:show` again, with the same words. It says that the skill is there already: go on from your step.

## What to show

**From a step, or after a yes**: the subject is clear. Ask nothing.

**Arguments** say what to show. When they name a task that is not `<task>`, run `<scripts>/resolve.sh "${CLAUDE_PROJECT_DIR}" <that task>` and take its output as the State block. On `NO SUCH TASK`, name the tasks that it lists and ask which. Ask only when the request leaves open what to show, or when the folder of the page exists.

**No arguments**: ask what to show, in one message (AskUserQuestion when the session has it). The choices come from the State block:

| State block | Choice |
|---|---|
| an `asks:` line | the questions that wait |
| a `has:` line for spec.md, and no `spec:` line or `spec: stage 4 is done` | the task's problem and its solution |
| `spec: stage 3 is done (options and questions)` | the task's problem and its options, with no decision yet |
| a `has:` line for plan.md | the plan's own choices: the rows of plan.md's Decisions marked "plan's choice" |
| a `has:` line for a description*.md | the problem and the fix as told for the PR, one choice per `description.<repo>.md` |
| always | something else, which the user describes |

`NO TASK`, or a task with none of these files: only "something else". `SEVERAL TASKS`: run resolve.sh for each task that it lists, and name the task in each choice.

## Does an answer wait?

`D` is the folder of the page, an absolute path.

| | `D` | The page |
|---|---|---|
| A step asked, and its questions wait. Also when the user asks you to explain one of them | `<ctx>` | `questions.html`: explains and takes the answers |
| You wait for a choice of the user in this conversation, with no step. Also when you are not sure | `<workspace>/context/show/<name>` | `index.html`: explains and takes the answers |
| Nobody waits | `<workspace>/context/show/<name>` | `index.html`: only explains |

- **The questions of a step, and `/make:task` did not run for this task in this conversation**, because the user typed `/make:show`: the step is not yours. You show, explain, draw and save the answers, and you take the set as it is. So the last message with the questions says one thing more: `/make:task` goes on with the answers. When a question has the mark `permission`, add that `/make:task` asks it again, because a yes here permits nothing.
- One set of questions has one page. Never make a second page with the same questions.
- For the second row, write `D/questions.md` first, as items 1 and 2 of `<ask>` say, with `<scripts>/ask.sh keep "D"` in place of `step.sh asks`.
- For the third row, `D` has no questions.md.
- `<name>` is `<task>` for the task's problem and its solution. For all else, it is 2 to 4 lowercase ASCII words in English that name the subject, joined by `-`.
- When `context/show/<name>` exists, ask whether to replace its page or to use another name. When it has a questions.md, or after a yes to your offer, take another name and do not ask. Delete nothing.
- **When `/make:research` calls**, `<name>` is the name of the folder of the research. A page that is there gets replaced with no question. A typed `/make:show` about a report is no such call.

The language of the page is that of `<ask>` for a set of questions. For a page that only explains, it is the `**Page language**` line of the task that it is about, else the language of the user's last message. Your messages and the page follow the Rules of `<language>`, also in another language. Read it before the first message.

## The steps

1. **Only with questions**: run `<scripts>/ask.sh choose "D"`. It stops the card "how will you answer".
   - When it says that a page asks no permission, draw nothing. Explain the question in the chat.
   - When it says that the page is there already, do not draw a new one. The user wants another explanation: do "Explain again". Else go to item 6.
   - The questions do not stand in this chat yet, because the user typed `/make:show` or they are yours: run `<scripts>/ask.sh chat "D"`. Its text goes into the last message of this turn. Its first line can say that the page is not ready, or that the user did not understand. Then go on here, because these steps do that work. Ask no card.
2. **Launch the copy** with the Agent tool, `subagent_type: "fork"`, in the background. Fill in this prompt. The copy remembers this conversation, but it must not guess what is important in it:

   > You are the copy that draws the page. First read `<guide>` whole. Then draw by it.
   > - **Explain**: <what, and for whom>.
   > - **The scheme and the questions**: `D/questions.md`. Change nothing in it and add no question. <With no questions: "Nobody waits for an answer, so the page only explains.">
   > - **The intro of the task**: <When a step asks: "read `D/explain.html` first, when it is there from an earlier step. Keep its `intro` and `words`, as item 3 of the guide says." Else leave this line out.>
   > - **Must be on the page**: <the facts that must not get lost and that `questions.md` does not have, above all those that were said only in this conversation, each with its values>.
   > - **Not checked or not known**: <..., or nothing>. The page says so.
   > - **Was not clear before**: <the user's words, or nothing>.
   > - **Write** `D/explain.html`, in <the page language>, in one call. Then run `<scripts>/ask.sh build "D"`, alone in its Bash call. Correct all that it names in one call, and build again.
   >
   > Launch no agent, open no browser, and do not do the steps of make:show. Compare the page with "Must be on the page". Then reply with three lines: `Page: <path>`, `Read first: <the first file that you read>`, `Missing: <the facts that you needed and did not have, or nothing>`. Each of these facts stands on the page as "not known".

3. **End your turn** with the last message, in the page language. Do not wait for the copy:
   - the questions stand in this chat already: one line. The page is on its way: in about five minutes it opens by itself, or a link comes. The user can answer here now, for example "1A, 2B";
   - `chat` gave you a text: that text, word for word, and then the same line. The user does not see the prompt of the copy;
   - no questions: one line that the page is on its way.
4. **The report of the copy came.** When `Missing` names a fact that you know, send it to the copy together with item 5. Launch one agent of the type `make:reader`. Give it only two paths: the page, and `D/reader.md` for its report. End your turn with one line about the page only: it is almost ready, and with questions, the user can answer here too. The user does not know the copy, the reader, their corrections and the files. So no line for the user names them.
5. **The reader is ready.** Do not read its report and do not read the page. Send the copy one message with SendMessage: "Read `D/reader.md`. Correct in `D/explain.html` what the reader did not understand, all in one call, and build again. Reply with the same three lines." There is only one such round. End your turn with the line of item 4.
6. **The copy is ready again.** The user gets one line. What `Missing` names stands on the page as "not known", and it does not come into the chat.
   - With questions: run `<scripts>/ask.sh ready "D"`. Tell the user in one line what it says, in the page language, and end your turn. When it says that the page opens by itself, this occurs at the end of the turn. Else the line has the link. A hook waits for the answers, and the session wakes by itself.
   - With no questions, after a yes to your offer: run `<scripts>/ask.sh open "D"`, and give the path.
   - With no questions, after the slash command: give the path and ask whether to open the page. On a yes, run `<scripts>/ask.sh open "D"`. Never open it without a yes.
   - With no questions, when `/make:research` called: run `<scripts>/ask.sh open "D"` with no question, and give the path.
7. **The copy or the reader fails.** The user waits for the page, so never end in silence.
   - The copy stops with an error, or its reply has no `Page:` line: launch it once more, with the same prompt, and say in one line that the page takes about five minutes more. When only its correction of item 5 fails, the page is there already: go on with item 6.
   - The second copy fails too: tell the user in one line that no page comes, with the reason in plain words. With questions, no card comes now. So the line also says that the user can write the answers or "wizard". Run `<scripts>/ask.sh chat "D"` before you write the line, and end the turn with the text of `chat` under it.
   - The reader stops with an error, or writes no report: launch it once more. With no report again, go on with item 6, and say in its line that nobody checked if the page is clear.

## Explain again

The user pressed "Not clear?" on the page, or asks in the chat about a question whose page is there. While the first page is on its way, explain in the chat, and the page goes on.

1. The request stands in `D/asking/explain`. A request from the chat is not there yet: write the file. Its first line is `question 2` or `the page`. The words of the user stand under it.
2. Send it to the copy with SendMessage: the path of this file, and "Do what the guide says under `When the user did not understand`, in one call, and build again. Reply with the same three lines." When there is no copy now, for example in a new session, launch another one with the prompt above and this request.
3. End your turn with one line: another explanation is on its way. Then do items 4 to 7 of the steps. Their lines speak of this explanation: it is almost ready, and at the end the page has it.
4. When the second copy of item 7 fails too, the old page is still there. So do this in place of what item 7 says:
   - With questions, run `<scripts>/ask.sh ready "D"`. The page then takes a new request.
   - Tell the user in one line that no other explanation came, with the reason.

A page that only explains has no such file. Send the user's words to the copy, and do the same.

## The answers

They come from the page or in the chat. `<showing>` says how to save them and what to do then: "An answer" and "When the answers come". With no step, do also "After the answers" of `<ask>`: this conversation goes on with the answers. With the questions of a step, and no `/make:task` here, it does not go on: "When the answers come" of `<showing>` says what to tell the user, also for answers in the chat.

The page or another explanation can still be on its way when no question of the page is open any more. The last answer comes in the chat, by the button of the page, or from you after a deadline. Then stop the copy or the reader that still works with TaskStop. Do not run `ready`, launch nothing again, and say no more about the page and the explanation. With a part of the answers, the page goes on: it marks them by itself.

## In a step agent

You are an agent that `/make:task` launched for one step. The main session shows the questions, opens the page and takes the answers. You draw, with a copy of yourself, because you asked the questions.

Do items 1, 2, 4, 5 and 7, and run `ready` of item 6. Run no `chat`, write no line for the user on the way, and do not end your turn between the items:
- The launch of the copy and of the reader gives you their report.
- A copy that you continue with SendMessage (item 5, and "Explain again") works in the background, and its reply is lost when you end your turn. So wait for it in a foreground command, as `${CLAUDE_PLUGIN_ROOT}/skills/task/agent.md` says (The wait for a helper).

When the answers come before the page or another explanation is ready, stop both with TaskStop, and go on with the answers.

Then end with `STEP ASKS`. Above it, under `For the user:`, stands one line in the page language. It says what `ready` printed, or that no page comes, as item 7 says. When no other explanation comes (item 4 of "Explain again"), it says this too, with the reason.

## With no copy

The type `fork` can be refused, for example in Claude Code before 2.1.302. Then you draw: read `<guide>` whole first, write `D/explain.html`, and build. The rest stays, also the lines for the user: the reader reads the page, you read `D/reader.md`, and you correct the page one time. With no type `make:reader`, launch `general-purpose` with "Read `<agents>/reader.md` whole and follow it." in front of the two paths, and with the `model` that the header of that file names.

## A page about a task

- spec.md has `## Overview`, its `### Before` and `### After: option <letter>` diagrams, `### Options` with the chosen row marked ✔, `## Problem`, `## Decision` and `## Requirements`. At `**Status**: options` it has no decision: the page says so plainly.
- description.md, or one `description.<repo>.md` per repo, has `## Problem` and `## Fix` for a bug, and `## Why` and `## Change` for a feature. One that says `Not fixed yet.` gives the problem and no fix.
- plan.md has `## Decisions`. Its `By` column says "plan's choice" for the plan's own choices.
- The page shows the problem and the solution, and names each file that it is from. The copy writes only into `D`: `explain.html`, and a drawing of its own.
