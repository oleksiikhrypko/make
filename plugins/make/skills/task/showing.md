# The questions and the user

This file is for the main session. It says how you show a set of questions, take the answers and give them to the step. Read it whole when a step waits: an agent ended with `STEP ASKS`, the State block has an `asks:` or an `answers:` line, or you ask a set of your own. Its last two parts are for the `limit:` line and for the end of record. `C` is the folder of the set: `<ctx>` for a step. The form of the set, `C/questions.md`, is in `<skill>/asking.md` (`<ask>`). For a set of your own, for example in pr, first do items 1 and 2 of that file.

The user did not read spec.md, plan.md, a review or the code, and the user can be a person who does not know this task. All that the user reads about the questions is in the page language (`<ask>`, The language): the cards and each line that you write in the chat. Some scripts print a line for the user in English: translate it.

Run each command below alone in its Bash call, with its full path in the first place. A shell variable or a second command in the call brings a permission prompt.

## You stand between the user and the agent

The user reads only your messages, and the agent of the step reads only yours.
- **To the user.** Start your next message that ends a turn with the lines that stand under `For the user:` in the message of the agent. Take them word for word. Tell nothing else that the agent said about the questions.
- **Who answers.** Get the State block again. Its line `who answers:` says it: the user, the user until a deadline, or you by the recommendation. With `recommendation`, do "You answer". Else do "Show it".
- **To the agent.** Send the answers, the choice of the page and each request to explain with SendMessage to the agent of the step. Then end your turn with a short message for the user: what comes now. The next message of the agent has a new last line.
- **A request to explain** a question, in the chat or on a card: the agent of the step explains, because it read the code and you did not. Send it the words of the user unchanged, with the number of the question. The user gets its explanation word for word, and you add nothing of your own on the content. With no agent and no open page, launch the step with these words (SKILL.md, The run).
- **With no agent**, in a new session or when SendMessage fails: draw the page and explain again on the page yourself, with `make:show`. A launch of the step ends the wait of the open page. So while a page is open, launch a new agent only in one of these cases:
  - you have answers for it;
  - it must check an option;
  - words of the user need it, but not a request to explain: the page gets the new explanation;
  - a permission of an earlier call must be asked again.
- **Your own step** (start, pr) has no agent: do yourself what this file gives to the agent. So a card that was not clear comes again in the next call, with your explanation in its `question` text.

## Show it

Run `<scripts>/ask.sh chat "C"`. Its first line says what to do now:
- **End the turn with the text**: do "The set in the chat";
- **The user chose the page, and it is not ready**: no card comes. See if an agent works on the page in this conversation now: the agent of the step, or the copy or the reader of `make:show`.
  - One of them works: no message says that it ended after you launched it or wrote to it the last time. Launch nothing.
  - None works, for example because the user closed the conversation and opened it again: Claude Code then says that the agent stopped. This is no failure of the copy. Call the Skill tool with `make:show`, and go on from the item of its steps where the work stopped: from item 2 when the copy gave no report.
  - No page comes: the second copy failed too (item 7 of `make:show`), or the agent of the step said so. Launch nothing.

  Then do "The set in the chat", with one line more under the text: the page is on its way, and the user can answer here now. When no page comes, the message says that in place of this line, and that the user can write the answers or "wizard";
- **Ask the cards at once**: do "The cards", or with no AskUserQuestion the end of "The card". A short set and one last open question have no scheme and no choice before them. Text before a card can be lost. So a short question itself holds all that its answer needs, for example each command that a yes permits;
- **Write the set in the new form**: the file comes from an earlier version. The same questions must stand in the form of `<ask>`, each with its old number. When the old text has not enough facts for the form, they are in the files of the task. Launch the agent of the step for this, or do it yourself for your own step. Then show it again;
- **Write `asking/words.json`**: translate the words that it prints. Keep each name in braces, such as `{count}`. `code` is the code of the language, for example `de`. An entry with `one` and `other` can also have `few` and `many`, when the language needs them. When the file is there already, a second line says what is wrong in it;
- **The user did not understand**: the request is in `C/asking/explain`. When the copy, the reader or the agent of the step works on this request already, launch nothing and send nothing. Else do what "The user pressed "Not clear?"" under "When the answers come" says. In both cases, end the turn with the text of `chat` under its first line;
- **Each question has an answer**: ask nothing. Do "The answers are there". A permission counts only when the user gave it in this call: else do "A permission in a later call".

## The set in the chat

End your turn with the text that `chat` printed under its first line, word for word. The report of the step stands before it, when the step has one, in a maximum of ten lines. Call no tool after this message: text before a tool call can be lost. The user does not open questions.md. So do not write "see questions.md" in place of the text, and do not tell the questions in other words.

Write nothing after the text: no other question. Only a line about the page can stand there (Show it).

## The card

When a deadline is ahead, no card comes before it: the last line of the text says what the user can write. "Wizard", "page", "explain" and the answers then come as plain words, and you do the same as for the card.

When the turn ends, a hook asks you for the card "how will you answer". Ask with exactly the card that the hook gives. Start no `make:show` before the answer. The answers are:
- **Page with an explanation**: run `<scripts>/ask.sh choose "C"`. Then tell the agent of the step that the user chose the page: it draws the page with a copy of itself, because it asked the questions. Tell the user in one line that the page is on its way, and that they can answer here now. For your own step and with no agent, call the Skill tool with `make:show`, and do what it says. When the agent says that the page is ready, end the turn with its line, and do not show the set again: this session opens the page and waits for the answers. When the agent says that no page comes, put the text of `<scripts>/ask.sh chat "C"` under its line.
- **Explain it in the chat** stands in place of the page when only questions with `permission` are open, because a page does not ask them. Do the same as for a request to explain, below.
- **Wizard in the chat**: do "The cards".
- **Only question N**: do "The cards" with `--only N`. Answer the other questions by the recommendation.
- **Other** has the words of the user. Do what they say:
  - answers, for example "1B, the rest by the recommendation": save them (below), and ask only what is still open;
  - a request to explain: the agent of the step explains, with a different example (A request to explain). When its words are there, run the same `ask.sh chat` again. End the turn with the words of the agent and this text under them;
  - a new fact, a clarification or a picture: send it to the agent of the step unchanged;
  - "later": save nothing and ask nothing. Say that the questions wait, and that `/make:task` shows them again.

A session with no AskUserQuestion has no cards, and the user answers in words:
- After the text of `chat`, write the same message again, with the choice as its last line.
- When `chat` says to ask the cards at once, or the user chose the wizard, no text has all that the answers need. Run the command `ask.sh cards` that `chat` names, or that of "The cards". End your turn with its content as text: each question with its number, each option with its sentences, the recommended one, and the last item.

## The cards

This is the wizard. It starts no copy, no reader and no `make:show`.

1. Run `<scripts>/ask.sh cards "C"`. It prints the calls of AskUserQuestion with the open questions and the last item. Make the first call, with exactly that input. There is one addition: when a new named step replaced words of the user (`replaced:`), and no message said so yet, say it at the start of the text of the first question.
2. After each call, save its answers at once (below). Then make the next call. Item 5 has the one exception. Write no text between a card and the command that saves its answers.
3. **"I do not understand"** in Other is no answer: do not save it, but save the other answers of this call. Then the agent of the step explains the question (A request to explain).
   - Ask the agent for a text for a card: a different example, smaller steps, at most six short sentences, no table and no code block.
   - End your turn with one line: the explanation is on its way, and the same card comes again with it.
   - When the agent ends with `STEP ASKS`, do not do "Show it". Run the same `ask.sh cards` again, and go on with the calls that it prints. In the `question` text of this card, the words of the agent stand unchanged in front of the question. Do not write them in the chat: text before a card can be lost.
4. **"A page is needed"** on the last card: save the answers of this call too, and then do the same as for "Page with an explanation".
   - With an answer to each question, the step still waits. The page asks the questions again, with the saved answers as its choices, until the user presses its button or answers in the chat.
   - A page asks no permission. So when only a question with `permission` is still open after this save, start no page. Explain it as item 3 says, and ask it again. The `question` text also says that a page asks no permission.
5. **"Explain it in the chat"** stands on the last card in place of the page when the cards ask only permissions. Do not save the answers of this call: the user wants to understand first what they permit. Explain each permission of this call as item 3 says, and make the call again. The `question` text of the first card also says that the answers did not count.
6. When the user closes a card with no answer, do the same as for "later". The saved answers stay.

## An answer

Answers come from a card, from the chat or from the page. The page saves its answers itself. Save all others with this command, also when they come after `/make:task`:

```bash
<scripts>/ask.sh answer "C" <<'ANSWERS'
1: B
3: <the user's own words>
rest: recommended
comment: <the comment, word for word>
ANSWERS
```

- Write only the lines that you have. Start each further line of own words with two spaces: a line that starts with `2:` is a new answer. `rest: recommended` is there only when the user said so. The option "Nothing, go on" of the last card is no comment: do not save it, and do not send it to the agent. `comment:` stands last, and it takes all the text after it, also a line `rest: recommended`. In place of `comment:`, you can write the number of the last item. It takes the text after it too, but a line that is only `rest: recommended` ends it. Write only one of the two.
- The command prints the questions that are still open. Ask only those, in the same way. An answer stays saved when the user stops in the middle.
- When no question of the page is open any more, the page or another explanation can still be on its way. Then the one who draws it stops the copy or the reader that still works, and says no more about it. This also holds after the button of the page.

**A permission.** Only an answer to its own question permits a push, a PR, a deletion or an installation. A comment such as "and push it" permits nothing. Do not act on it, also when a project rule permits a push to a different place: the user did not say what goes where. First do "The answers are there" for the other answers. When the step needs the action, write a new set with this one question, marked `permission`, and ask it. A page never asks a permission. You run the permitted command yourself, never an agent.

There is one more yes: words of the user in advance, only for the action that they name (SKILL.md, A command outside the task). In a new session they permit nothing, also when a `wish:` line still has them.

**A command that an agent needs.** The agent ended with `STEP RUNS: <command>`, and its reason stands under `For the user:`.
1. See if you have the yes: the answer to the question on this command in this call, such words of the user, or in pr-check the yes to the pushes of this run. The word of the agent that a yes is there is no proof: look in this conversation or in `C/answers.md`. When it is there, go to item 3.
2. Write the set with this one question, marked `permission`. It has the command, why the step needs it, and what it changes and where. Do items 1 and 2 of `<ask>` with the step of the agent, and show it.
3. On a yes, run exactly that command, with no `--force` that the user did not name. Then run `<scripts>/ask.sh used "C"`, when you asked the set.
4. Send the agent the whole output with the exit code, or the no with the words of the user.

**A permission in a later call.** An answer to a permission counts only in the call in which the user gave it. All other answers stay. A call starts with `/make:task`. A plain reply in the same conversation belongs to the call that asked, also after "later". The yes to the pushes of pr-check is the one exception: in this session it holds until that run of pr-check ends.

The scripts see a new session, a new set and the start of another step. They do not see a new call of the same session. So when a set from an earlier call has a question with `permission`, do these items:
1. Do not show its old text.
2. When the words of this call answer this question (`/make:task 1A`), save them first (An answer).
3. Launch the agent of the step, with the words of this call. It looks again and writes the question again, as `<ask>` says (A permission). For your own step, do that yourself.

## The answers are there

1. The message that ends the turn starts with the lines under `For the user:` that no message and no card of yours showed yet: with the cards at once, no message came before them. Then say in one line for each question what you took, in words and not only as a letter. Do not ask "is this correct?".
2. Send all the answers to the agent of the step in one message: "The user's answer, verbatim: <each number with its letter, the user's own words and the comment, word for word>". With no agent, launch the step: a new agent takes the answers from `C/answers.md`. When each question had its answer before this call, another chat can be at work with them: first do SKILL.md, The run, item 2.
3. The agent writes the answers into the files of the task. For your own step, do "After the answers" of `<ask>` yourself.

## You answer

The user chose this, or the deadline is over, and the user can be asleep. Show no scheme, no question and no card. Do not start `make:show`. Read `<ctx>/questions.md`, and the Decision and the Requirements of spec.md.
- Choose only an option of the file. Take the recommended one when it keeps the Decision and the Requirements. Else take a different option of the file that keeps them.
- Nobody checked an option of your own, so never answer with it. When no option keeps the requirements, or when you see a better one, send it to the agent of the step first, one time per stop: "Check this option at the code and add it to question <number> with the next letter: <the option>." The agent ends with `STEP ASKS` again. Then read the file again and choose from it.
- Two cases need the user. In the first, no option of the file keeps the Decision and the Requirements after that check. In the second, an answer permits a push, a PR, a deletion or an installation: the mark `permission` is there, or you see it in an option. Do "Only the user" below.
- Save your answers, one line for each question that is still open: `<scripts>/ask.sh answer "<ctx>" --by agent`, in the form of "An answer". It prints the path of the kept set. When it prints `not saved, because the user answered`, the answer of the user in `<ctx>/answers.md` counts for those questions, and not yours.
- Log each answer, in English and in plain words: `<scripts>/step.sh note "<ctx>" "no question: <step>: <what had to be decided>: <the answer in words> — <why> (<the path of the kept set>)"`.
- Then send all the answers in one message to the agent: "The main session's answer by recommendation: <number>: <letter>, <the answer in words> — <why>" for each question.
- In the message that ends this turn, say the answers as item 1 of "The answers are there" does: the agent does not tell them.

## Only the user

Do this when one question of the stop needs the user. Answer no question before the user does.
- Run `<scripts>/ask.sh chat "<ctx>" --only <number>`, with a comma between two numbers. End the turn with its text.
- In front of the scheme, write two or three sentences in the page language: which question needs the user, why, and that you answer the others. For example: "Question 5 is yours. The recommended answer sends the branch to the shared repository, and nobody can undo that. You can answer only this one: I answer the others by the recommendation."
- When `chat` says to ask the cards at once, put these sentences at the start of the `question` text of that card: text before a card can be lost.
- When the user answered this question, on the card, in the chat or on the page, answer what is still open, as "You answer" says. Send all the answers in one message: those of the user after "The user's answer, verbatim:", and yours after "The main session's answer by recommendation:".

## When the answers come

A background hook waits for a finished page and for a deadline. It wakes the session with a message that starts with `make, task <task>, step <step>:`. The message is from a script, and not from the user. But the answers in `C/answers.md` are the answers of the user. Do not ask "is this correct?".

First, look at the conversation:
- **It does not know the task**, for example after `/clear`: start no work, and read no file of the task. Write the one line that the message gives. The next `/make:task` goes on from the saved answers.
- **It knows the task, and `/make:task` did not run for this task in it**, for example after a typed `/make:show`: it knows no rule of the step, and only the user can start `/make:task`. Here you show, explain, draw and save the answers. No answer and no deadline moves the step, also when the answers come in the chat. So say in the page language what the user chose, and that the user types `/make:task` to go on. Do not do "The answers are there", answer no question yourself, and do nothing that a permission permits.
- **It knows the task and not the question**, for example after a compaction: read `C/questions.md` and `C/answers.md`, and get the State block. Go on from the files.

Then do what the message says:
- **The user pressed the button on the page**: the answers are saved. Read `C/answers.md`. When no question of the page is open any more, an explanation that is still on its way stops (An answer). Then do "The answers are there". A question that the message names as not saved because its text changed is still open: show the set again as it is now. A question with `permission` is also still open: ask it as "A permission" says.
- **The deadline is over**: get the State block again. The answers that are saved stay as they are. When the message says that each question has an answer, do "The answers are there". Else:
  - With an open question that has `permission`, do "Only the user", and answer nothing yet.
  - Else you answer the open questions, as "You answer" says.

  When the message also says that **make cannot see what is still open**, first remove the reason that it gives, as the last item of this list says. The saved answers of the user stay as they are.
- **The page did not answer**, or **make did not open the page**: say one time, in one line, that the page did not open by itself. Add the reason, when the message has one. Give its path as a link. Then explain the questions in the chat, with the text of `<scripts>/ask.sh chat "C"` at the end of the turn. The page works at any time when the user opens it by hand.
- **The user pressed "Not clear?"**: the request is in `C/asking/explain`. Its first line says if it is about one question or about the whole page. Tell the agent of the step that the user did not understand, with this path: it explains again on the same page. For your own step and with no agent, call the Skill tool with `make:show`. The questions, their numbers and the options do not change, and each answer stays. End your turn: the page takes answers while the new explanation is on its way.
- **make cannot wait for the answers**: an error stayed for half a minute, and the message has its reason. The page can take no answers now, and make does not look at the set.
  1. Run `<scripts>/ask.sh chat "C"`. When it fails too, `C/questions.md`, `C/answers.md` or `C/options` can be wrong: find the file with the error, and correct it. `C/questions/` has the copies of `C/questions.md`: the newest one is the set. In `C/answers.md`, keep each answer of the user, and write none that the user did not give. Then run `chat` again.
  2. When you cannot remove the reason, for example a full disk, write the text for the chat yourself, as "With no python3" says.
  3. Say in one line, in plain words, what was wrong. When you corrected an answer of the user, show how it reads now. When the reason is still there, say what the user can do about it. End the turn with the text of the set.

  This message comes one time. The hook tries again after each turn, and the page works again when the reason is gone.

## With no python3

The commands `chat`, `cards` and `answer` then print the reason and do nothing. No hook comes. Do their work by hand:
- **The text for the chat**: the scheme in its `text` block. Then each open question in two lines: the number, the question and what is wrong now; then the options with their letters, the recommended one marked. Then the last item. The last line says why there is no page, and that the user can write "wizard" or the answers.
- **The cards**: up to four open questions in one call. The number stands at the start of the question. The recommended option stands first. The sentences of an option are its `description`, and its box is its `preview`. When the options of AskUserQuestion have no `preview` field, as in a terminal, the box stands at the end of the `description`, as one text. The last card has the last item with "Nothing, go on" and "Explain it in the chat". It offers no page.
- **The answers**: write `C/answers.md` in this form after each call. The end of a line is `the user`, `by the recommendation` or `the agent`. Own words and the comment stand under their line, each line after `  > `.

  ```text
  # Answers

  - 1 (00000000): A — the user
  - 3 (00000000): own words — the user
    > only in the summer
  - comment — the user
    > write to the branches too
  ```

  The step adds the line `- used: <YYYY-MM-DD HH:MM>` when the answers stand in their files. In a later call, a permission does not count: do "A permission in a later call".

## The review limit

The State block has a `limit:` line: the review rounds that run with no question are over. The user answers here, also with `who answers: recommendation`. Ask one question with AskUserQuestion, or in plain text without it. Its text holds what the line says, in plain words, and the lines of the rounds under it. Text before a card can be lost. The end of the line says which question comes:
- **`before the fixes`.** The last review has findings to fix, and no code changed yet. The answers are: fix and one more round, stop the reviews, or stop the run. The recommended one is fix, as the `advice:` line says. Name each `high` and `medium` finding in words, with its run, and the number of the `low` findings and of the missing tests: `<scripts>/review.sh rows "<ctx>"` prints them. Say which findings this change did not cause: the `advice:` line names them after `not caused by this change:`.
  - "Fix": all findings of the round are fixed, and then one more review reads the whole change, with no second question. Run `<scripts>/review.sh settle "<ctx>" fix`.
  - "Stop the reviews": only the missing tests are written, each other finding goes to `<ctx>/deferred.md`, and no new review comes. Run `<scripts>/review.sh settle "<ctx>" stop`.
  - The fix step asks about each row that `settle` prints as `to decide:`.
- **`before one more`.** The code changed after the last round. Give a recommendation from the verdicts of the rounds. The answers are: one more round, no more review, or stop the run. Say that no more review also drops the outside review, when it did not run yet.
  - "One more round": launch review.
  - "No more review": run `<scripts>/step.sh skip "<ctx>" review "<the user's words>"`.

Words of the user in this call that say one of these are the answer: ask nothing. Then the run goes on. After "stop the run", say what the next `/make:task` runs.

## The report of the run

It comes one time, when record ends. It is in the page language, in plain words, so that a person who read no file of the task understands each line. It holds:
1. What the user can see now that the change is done, in two or three sentences, with links to record.md and to the description.
2. Each decision with no question, from `grep -F ' note: no question: ' "<ctx>/log.md"`:
   - One line for each decision says what had to be decided, what was chosen and why.
   - A name such as `D3`, `r1 #2` or `R7` stands in brackets after its content, and never in its place. When a log line has only such a name, read what it names first: `<scripts>/review.sh rows "<ctx>" r1 2` prints a finding, and `grep -n` finds the others in spec.md and plan.md.
   - The line ends with a link to the kept set of the question, the path at the end of the log line. A decision with no set, for example a wip commit, has no link.
3. Each finding that was put off, in words, from `<ctx>/deferred.md`, those of a stop of the reviews first: nobody fixed them.
4. When the `Result` line of `<ctx>/reports/live-check.md` says `not run`: the steps of this file and the path of the example, because nobody tried the change by hand.
5. What stays not checked, from the `Not checked:` line of record.
