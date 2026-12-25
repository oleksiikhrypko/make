# A step that asks

This file holds the whole rule for a question to the user. It holds for each step. `C` is the folder of the set: `<ctx>` for a step.

The user did not read spec.md, plan.md, a review or the code. The user can be a person who does not know this task. So the set explains itself. A set is all the questions of one stop.

In auto mode, two share this work. The step agent does items 1 and 2, and it ends with `STEP ASKS`. The main session does all that the user sees: item 3, the card, the cards, the answers and item 1 of "After the answers". Then the step agent does items 2 to 4 of it. Auto mode of SKILL.md, item 3.6, says who answers, who does `make:show`, and how a line of the step agent reaches the user.

Run each command below alone in its Bash call, with its full path in the first place. A shell variable or a second command in the call brings a permission prompt.

1. **Write `C/questions.md`** in the form below. With an `asks:` line in the State block the set is there already: take it as it is, and go to item 3. When a question of that set has the mark `permission`, do "A permission in a later call" first.
2. **Check and keep it.**
   - Run `<scripts>/ask.sh check "C"`. It prints one line for each problem. Correct them, until it prints nothing.
   - Then run `<scripts>/step.sh asks "C" "<step>"`. It keeps a copy of the set. It also prints each saved answer that it dropped, because its question changed or is a permission. Tell the user about each one, with the reason, at the start of the next message that ends a turn. For a permission, the text that `chat` and `cards` print tells it. When it ends with an error, correct the cause that it names, and run it again. Show nothing before that.
3. **Show it.** Run `<scripts>/ask.sh chat "C"`. Its first line says what to do now:
   - **End the turn with the text**: do "The set in the chat";
   - **The user chose the page, and it is not ready**: no card comes. See if an agent works on the page in this conversation now: the copy or the reader of `make:show`, or in auto mode the step agent.
     - One of them works: no message says that it ended after you launched it or wrote to it the last time. Launch nothing.
     - None works, for example because the user closed the conversation and opened it again: Claude Code then says that the agent stopped. This is no failure of the copy. Call the Skill tool with `make:show`, and go on from the item of its steps where the work stopped: from item 2 when the copy gave no report. In auto mode, a step agent that stopped is no agent any more: draw the page yourself from item 2, as item 3.6 of SKILL.md says.
     - No page comes: the second copy failed too (item 7 of `make:show`), or the step agent said so. Launch nothing.

     Then do "The set in the chat", with one line more under the text: the page is on its way, and the user can answer here now. When no page comes, the message says that in place of this line, and that the user can write the answers or "wizard";
   - **Ask the cards at once**: do "The cards", or with no AskUserQuestion the end of "The card". A short set and one last open question have no scheme and no choice before them. Text before a card can be lost. So a short question itself holds all that its answer needs, for example each command that a yes permits;
   - **Write the set in the new form**: the file comes from an earlier version. Write the same questions in the form below, each with its old number. When the old text has not enough facts for the form, read the files of the task. Then do items 2 and 3;
   - **Write `asking/words.json`**: translate the words that it prints. Keep each name in braces, such as `{count}`. `code` is the code of the language, for example `de`. An entry with `one` and `other` can also have `few` and `many`, when the language needs them. When the file is there already, a second line says what is wrong in it;
   - **The user did not understand**: the request is in `C/asking/explain`. When the copy, the reader or the step agent works on this request already, launch nothing and send nothing. Else do what "The user pressed "Not clear?"" under "When the answers come" says. In both cases, end the turn with the text of `chat` under its first line;
   - **Each question has an answer**: ask nothing. Do "After the answers". A permission counts only when the user gave it in this call: else do "A permission in a later call".

## The language

All that the user reads about the questions is in the page language: the set, the cards, the page, and each line that you write in the chat. Some scripts print a line for the user in English: translate it. The page language is the `**Page language**` line of task.md. With no such line, it is the language of the user's last message, also when the task text has a different language. All other files stay in English. In each language, use short sentences and plain words.

## The form of questions.md

This example is a complete set. These marks are the same in each language: the first line `# Questions: <step>`, the name `**Page language**`, `✔`, the code spans, the word `permission`, the quote.

````markdown
# Questions: build 2

**Page language**: English

Readers of a city library book a book in the app, so that nobody takes it before them. The library keeps a booked book for three days.

```text
A reader books a book in the app
→ The library puts it on the shelf for booked books
→ The reader gets a message: "3 days"               ← question 2
✗ After 72 hours the booking ends                   ← question 1
  ├─ the reader came: takes the book
  └─ the library was closed: the book is gone
```

## 1. How do we count the three days?

`Days` Now it is 72 hours, and a day when the library is closed counts too.

### A. Open days only ✔

The reader gets three days on which the library is open. The app must read the calendar of the library.

```text
Friday: the book is ready
→ Saturday 1 → Monday 2 → Tuesday 3

Risk: a wrong calendar gives a wrong day
Change later: easy, one rule
```

### B. Four days in a row

One number changes. Each book stays on the shelf one day longer.

> A: the reader gets what the message promises. With no change, a reader loses a day each weekend.

## 2. What does the message say about the time?

`Message` Now it says "3 days", and the reader does not know which day is the last one (a finding of the review, r4 #1).

### A. The last day ✔

The reader sees "until Tuesday". The text needs the date from question 1.

### B. The number of days

The text stays as it is. Readers go on to call the library.

> A: the reader does not count. With no change, the calls stay. Easy to change later.

## 3. What else should we take into account?
````

**The text before the scheme** says in two or three sentences who uses the product, what for, and what the product does.

**The scheme** is the first `text` block. It shows how the thing works for the user of the product:
- three to seven steps, one step in a line, in the words of that user, with no name from the code. A line has a maximum of 75 characters;
- `→` stands before each step after the first one. `✗` takes its place at the one step where it breaks or changes. A fork has `├─` and `└─`;
- `← question 2` stands at the end of a step that question 2 is about. The steps have no numbers;
- with no process in the set, the form is the same. Write who acts, then the places as a fork, and `✗` where they differ;
- a short set has no scheme: one to three questions that two or three sentences explain whole ("squash 10 commits into one?"). This also holds when an earlier set has a scheme;
- when a set of this task is in `C/questions/`, take the text and the steps of the newest one that has a scheme. Move only the marks. Change a step only when a question has no place in the scheme.

**A question** has these parts, in this order:
- its number and its title, a full question;
- a tab label in a code span, of at most 12 characters. A second code span `permission` marks a question whose answer permits a push, a PR, a deletion or an installation;
- one or two sentences: what is wrong now, or what stands now;
- two to four options. `✔` marks the recommended one;
- the quote: the recommendation with its reason, and what stays if nothing is done. When the recommended option has no box, the quote also says how easy a later change is. Else its box says it, and the page shows both.

**An option** has these parts:
- a label of at most five words;
- one or two sentences: what it changes for the user of the product, and what it costs. They are enough for a decision with nothing else;
- a box, the first `text` block: what this answer gives on one example, the risk, and how easy a later change is. At most 12 lines of 45 characters. A short question needs no box. Each line is whole: a sentence does not go on in the next line, because a card in a terminal shows the lines as one text.

**The last item** is "What else should we take into account?" in the page language. It has the next number and no options.

**Content first.** Explain each term at its first use. A reference stands in brackets after its content, and never in its place. Such references are `r4 #1`, `R13`, `PR 12`, `app/cart.py:12` and the name of a file of the task. Write a line of code with its path from the workspace, also when your input gives only the name of the file: a click on the page then opens it. When your input gives only a reference, read what it names, and write that.

## The set in the chat

End your turn with the text that `chat` printed under its first line, word for word. The report of the step stands before it, when the step has one, in a maximum of ten lines. Call no tool after this message: text before a tool call can be lost. The user does not open questions.md. So do not write "see questions.md" in place of the text.

Write nothing after the text: no `Next:` line and no other question. Only a line about the page can stand there (item 3).

## The card

When a step of the auto run waits, no card comes before the deadline: the last line of the text says what the user can write. "Wizard", "page", "explain" and the answers then come as plain words, and you do the same as for the card.

When the turn ends, a hook asks you for the card "how will you answer". Ask with exactly the card that the hook gives. Start no `make:show` before the answer. The answers are:
- **Page with an explanation**: call the Skill tool with `make:show`, and do what it says. Tell the user in one line that the page is on its way, and that they can answer here now.
- **Explain it in the chat** stands in place of the page when only questions with `permission` are open, because a page does not ask them. Do the same as for a request to explain, below.
- **Wizard in the chat**: do "The cards".
- **Only question N**: do "The cards" with `--only N`. Answer the other questions by the recommendation.
- **Other** has the words of the user. Do what they say:
  - answers, for example "1B, the rest by the recommendation": save them (below), and ask only what is still open;
  - a request to explain: explain it in the chat, with a different example. Then run the same `ask.sh chat` again;
  - "later": end the step. Save nothing and ask nothing. Say that the questions wait, and that `/make:task` shows them again.

A session with no AskUserQuestion has no cards, and the user answers in words:
- After the text of `chat`, write the same message again, with the choice as its last line.
- When `chat` says to ask the cards at once, or the user chose the wizard, no text has all that the answers need. Run the command `ask.sh cards` that `chat` names, or that of "The cards". End your turn with its content as text: each question with its number, each option with its sentences, the recommended one, and the last item.

## The cards

This is the wizard. It starts no copy, no reader and no `make:show`.

1. Run `<scripts>/ask.sh cards "C"`. It prints the calls of AskUserQuestion with the open questions and the last item. Make the first call, with exactly that input.
2. After each call, save its answers at once (below). Then make the next call. Item 5 has the one exception. Write no text between a card and the command that saves its answers.
3. **"I do not understand"** in Other is no answer: do not save it. The same question comes again in the next call. Put the new explanation into the `question` text of that card: a different example, smaller steps, plain words. Do not write it in the chat: text before a card can be lost.
4. **"A page is needed"** on the last card: save the answers of this call too, and then call the Skill tool with `make:show`.
   - With an answer to each question, the step still waits. The page asks the questions again, with the saved answers as its choices, until the user presses its button or answers in the chat.
   - A page asks no permission. So when only a question with `permission` is still open after this save, do not call `make:show`. Explain it as item 3 says, and ask it again. The `question` text also says that a page asks no permission.
5. **"Explain it in the chat"** stands on the last card in place of the page when the cards ask only permissions. Do not save the answers of this call: the user wants to understand first what they permit. Explain each permission of this call as item 3 says, and make the call again. The `question` text of the first card also says that the answers did not count.
6. When the user closes a card with no answer, end the step as for "later". The saved answers stay.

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

- Write only the lines that you have. Start each further line of own words with two spaces: a line that starts with `2:` is a new answer. `rest: recommended` is there only when the user said so. `comment:` stands last, and it takes all the text after it, also a line `rest: recommended`. In place of `comment:`, you can write the number of the last item. It takes the text after it too, but a line that is only `rest: recommended` ends it. Write only one of the two.
- The command prints the questions that are still open. Ask only those, in the same way. An answer stays saved when the user stops in the middle.
- When no question of the page is open any more, the page or another explanation can still be on its way. Then the one who draws it stops the copy or the reader that still works, and says no more about it. This also holds after the button of the page.

**A permission.** Only an answer to its own question permits a push, a PR, a deletion or an installation. A comment such as "and push it" permits nothing. Do not act on it, also when a project rule permits a push to a different place: the user did not say what goes where. First do "After the answers" for the other answers. Then write a new set with this one question, marked `permission`, and ask it by items 1 to 3, before the step goes on. A page never asks a permission.

**A permission in a later call.** An answer to a permission counts only in the call in which the user gave it. All other answers stay. The scripts see a new session, a new set and the start of another step. They do not see a new call of the same session. A call starts with `/make:task`. A plain reply in the same conversation belongs to the call that asked, also after "later". So when a set from an earlier call has a question with `permission`, the step does not show its old text:
- Look again, as the step file says, for example item 1 of pr.md. The branch can have other commits now.
- Write this question again, with what you see now. Do not change the other questions, so that their answers stay. Then do items 2 and 3.
- When the words of this call answer this question (`/make:task 1A`), save them first. Then look again too. When the text of the question is still true, the answer counts: go on with the step, and run no `asks`. Else the user agreed to something else: write the question again, and ask it.

In auto mode the step agent does this, so launch the step again.

## When the answers come

A background hook waits for a finished page and for a deadline. It wakes the session with a message that starts with `make, task <task>, step <step>:`. The message is from a script, and not from the user. But the answers in `C/answers.md` are the answers of the user. Do not ask "is this correct?".

First, look at the conversation:
- **It does not know the task**, for example after `/clear`: start no work, and read no file of the task. Write the one line that the message gives. The next `/make:task` goes on from the saved answers.
- **It knows the task, and `/make:task` did not run for this task in it**, for example after a typed `/make:show`: it knows no rule of the step, and only the user can start `/make:task`. Here you show, explain, draw and save the answers. No answer and no deadline moves the step, also when the answers come in the chat. So say in the page language what the user chose, and that the user types `/make:task` to go on. Do not do "After the answers", answer no question yourself, and do nothing that a permission permits.
- **It knows the task and not the question**, for example after a compaction: read `C/questions.md` and `C/answers.md`, and the step file of the step. Go on from the files.

Then do what the message says:
- **The user pressed the button on the page**: the answers are saved. Read `C/answers.md`. When no question of the page is open any more, stop an explanation that is still on its way (An answer). Then do "After the answers". A question that the message names as not saved because its text changed is still open: do items 2 and 3 for the set as it is now. A question with `permission` is also still open: ask it as "A permission" says.
- **The deadline is over**: get the State block again. The answers that are saved stay as they are. When the message says that each question has an answer, do "After the answers". Else two parts of Auto mode in SKILL.md (item 3.6) say what to do:
  - With an open question that has `permission`, do "Only the user", and answer nothing yet.
  - Else you answer the open questions, as "You answer" says.

  When the message also says that **make cannot see what is still open**, first remove the reason that it gives, as the last item of this list says. The saved answers of the user stay as they are.
- **The page did not answer**, or **make did not open the page**: say one time, in one line, that the page did not open by itself. Add the reason, when the message has one. Give its path as a link. Then explain the questions in the chat, with the text of `<scripts>/ask.sh chat "C"` at the end of the turn. The page works at any time when the user opens it by hand.
- **The user pressed "Not clear?"**: the request is in `C/asking/explain`. Its first line says if it is about one question or about the whole page. Call the Skill tool with `make:show`: it explains again on the same page. In auto mode, item 3.6 of SKILL.md says who does it. The questions, their numbers and the options do not change, and each answer stays. End your turn: the page takes answers while the new explanation is on its way.
- **make cannot wait for the answers**: an error stayed for half a minute, and the message has its reason. The page can take no answers now, and make does not look at the set.
  1. Run `<scripts>/ask.sh chat "C"`. When it fails too, `C/questions.md`, `C/answers.md` or `C/options` can be wrong: find the file with the error, and correct it. `C/questions/` has the copies of `C/questions.md`: the newest one is the set. In `C/answers.md`, keep each answer of the user, and write none that the user did not give. Then run `chat` again.
  2. When you cannot remove the reason, for example a full disk, write the text for the chat yourself, as "With no python3" says.
  3. Say in one line, in plain words, what was wrong. When you corrected an answer of the user, show how it reads now. When the reason is still there, say what the user can do about it. End the turn with the text of the set.

  This message comes one time. The hook tries again after each turn, and the page works again when the reason is gone.

## After the answers

1. Write one line for each question: what you took, in words and not only as a letter. Do it at once, before you read or change a file. Text before a tool call can be lost. So the next message that ends a turn starts with the same lines, also when an agent still works in the background: `used` (item 4) prints them. Do not ask "is this correct?".
2. Write each answer into the file that owns it, as the step file says (rule 12).
3. **The comment.** Read each of its sentences:
   - a requirement goes into the requirements of the task: the Requirements of spec.md, or its Open questions before the decision;
   - a clarification goes to the answer that it is about;
   - a question gets its answer in the chat.

   Say in one line how you understood the comment and where you wrote it, also in the message of item 1. Then go on. Stop and ask only when the comment contradicts an answer, changes the decision, or asks something that the work needs first. A comment is no answer to a numbered question. So do not ask again because it matches no option.
4. When the answers stand in their files, run `<scripts>/ask.sh used "C"`, and do what its first line says. Then go on with the step. With a permission in the set, first do what it permits: after `used` it counts no more.

## With no python3

`step.sh asks` prints `no page: <why>`. The commands `check`, `chat`, `cards`, `answer` and `used` then print the reason and do nothing. No hook comes. Do their work by hand:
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

  When the answers stand in their files, add the line `- used: <YYYY-MM-DD HH:MM>`. In a later call, a permission does not count: do "A permission in a later call".
