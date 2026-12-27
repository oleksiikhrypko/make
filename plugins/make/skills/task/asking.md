# A step that asks

This file says how the one who does a step writes a set of questions, and what it does with the answers. It holds for each step. For the steps with an agent, that is the agent. How the main session shows the set and takes the answers is in `<skill>/showing.md`: an agent does not read that file. `C` is the folder of the set: `<ctx>` for a step.

The user did not read spec.md, plan.md, a review or the code. The user can be a person who does not know this task. So the set explains itself. A set is all the questions of one stop.

Run each command below alone in its Bash call, with its full path in the first place. A shell variable or a second command in the call brings a permission prompt.

1. **Write `C/questions.md`** in the form below. With an `asks:` line in the State block the set is there already: take it as it is, and go on with what is still open. When a question of that set has the mark `permission`, do "A permission" first.
2. **Check and keep it.**
   - Run `<scripts>/ask.sh check "C"`. It prints one line for each problem. Correct them, until it prints nothing.
   - Then run `<scripts>/step.sh asks "C" "<step>"`. It keeps a copy of the set. It also prints each saved answer that it dropped, because its question changed or is a permission. The user must read about each one, with the reason: in an agent, under `For the user:`. For a permission, the text of the question tells it. When the command ends with an error, correct the cause that it names, and run it again. Ask nothing before that.
3. **Stop.** An agent ends its turn with `STEP ASKS`, whoever answers. The main session shows its own set as `<skill>/showing.md` says.

## The language

All that the user reads about the questions is in the page language: the set, the page, and each line for the user. Some scripts print a line for the user in English: translate it. The page language is the `**Page language**` line of task.md. With no such line, it is the language of the user's last message, also when the task text has a different language. An agent does not see that message: its brief names the language. All other files stay in English. In each language, use short sentences and plain words.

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
- `← question 2`, with the word in the page language, stands at the end of a step that question 2 is about. The steps have no numbers;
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

## A permission

Only an answer to its own question permits a push, a PR, a deletion or an installation. A comment such as "and push it" permits nothing. Do not act on it, also when a project rule permits a push to a different place: the user did not say what goes where.

- **An agent runs no permitted command.** The yes on the card is for the main session, which runs the command. So after the answer, do what `<skill>/agent.md` says under "A command outside the task".
- **A comment that asks for such an action** is no answer. First do "After the answers" for the other answers. When the step needs the action, the main session asks the user for it: an agent ends with `STEP RUNS: <command>`. The main session writes a new set with this one question, marked `permission`. A page never asks a permission.
- **In a later call.** An answer to a permission counts only in the call in which the user gave it. All other answers stay. So when a set from an earlier call has a question with `permission`, do not take its old text:
  - Look again, as the step file says. The branch can have other commits now.
  - Write this question again, with what you see now. Do not change the other questions, so that their answers stay. Then do items 2 and 3.
  - When the words of this call answer this question (`/make:task 1A`), look again too. When the text of the question is still true, the answer counts: go on with the step, and run no `asks`. Else the user agreed to something else: write the question again, and ask it.

## Messages before the answers

The main session can write to an agent that waits:
- **"The user chose the page"**, or that the user did not understand the page: call the Skill tool with `make:show`, and do its part "In a step agent". You draw, because you asked the questions.
- **"Check this option at the code and add it to question <number>"**: this is no answer.
  - Look at the code: does the option work, does it keep the requirements, and what does it cost?
  - When it holds, add it to the question with the next letter. The letters of the other options stay. Say in the option what the check showed. With four options there, take out the one that keeps the requirements least.
  - Write the recommendation of that question again: the `✔` can move.
  - When it does not hold, or when you cannot check it, do not add it. Say why in your message.
  - Do item 2 again, and end with `STEP ASKS`.
- **Words of the user**: `<skill>/agent.md` says what to do. When they change a question, write it again and do item 2. Then end with `STEP ASKS`.

## After the answers

The answers come as a message, and they stand in `C/answers.md`. "The main session's answer by recommendation" is an answer too, but never a permission.

1. The user must read one time what was taken: one line for each question, in words and not only as a letter. For a step agent, the main session tells it before it sends the answers. So an agent does not tell them again. Under `For the user:`, it says only how it understood own words. In start and pr, `used` (item 4) prints these lines for you. Do not ask "is this correct?".
2. Write each answer into the file that owns it, as the step file says (rule 12).
3. **The comment.** The option "Nothing, go on" of the last card, in the page language, is no comment: say nothing about it. Else read each sentence of the comment:
   - a requirement goes into the requirements of the task: the Requirements of spec.md, or its Open questions before the decision;
   - a clarification goes to the answer that it is about;
   - a question gets its answer, in the page language: in an agent under `For the user:`.

   Say in one line how you understood the comment and where you wrote it, beside the lines of item 1. Then go on. Stop and ask only when the comment contradicts an answer, changes the decision, or asks something that the work needs first. A comment is no answer to a numbered question. So do not ask again because it matches no option.
4. When the answers stand in their files, run `<scripts>/ask.sh used "C"`, and do what its first line says. Then go on with the step. With a permission in the set, first do what it permits: after `used` it counts no more. In an agent, that is the `STEP RUNS:` and its output.

The page or another explanation can still be on its way when no question of the page is open any more. Then stop the copy or the reader that still works with TaskStop. Say no more about it.

## With no python3

`step.sh asks` prints `no page: <why>`. The commands `check` and `used` then print the reason and do nothing. Check the form yourself. The main session shows the set by hand. When the answers stand in their files, add the line `- used: <YYYY-MM-DD HH:MM>` to `C/answers.md`. In a later call, a permission does not count: do "A permission".
