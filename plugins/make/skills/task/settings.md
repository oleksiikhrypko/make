# The settings of a task

This file is for the main session. The settings of a task are in `<ctx>/options`. Read this file in one of these cases:
- the State block has a `settings: ask before spec:` line, and spec starts;
- the State block has a `settings: ask before the run:` line, and a step after spec needs a value that it names;
- the user gave the answers to the questions of spec, and the State block has that line;
- the user names a setting in words.

pr needs no value. Ask nothing for pr.

Ask only what the line names. Each value that it does not name stays. The questions are in the page language: the `**Page language**` line of task.md, else the language of the last message of the user. The names of the models, the efforts and the steps stay in English. Without AskUserQuestion, ask the same questions in plain text.

## The values

A value of a step is a model and an effort: exactly two lowercase words from these lists.
- The models are sonnet, opus, haiku and fable.
- The efforts are low, medium, high, xhigh and max.

Each step runs with the value of one line. SKILL.md, The run, item 3 says which line.

All the reviewers run on opus. `make:edge-case-hunter`, `make:verification-gap`, `make:spec-coverage`, `make:rollout` and `make:sweep` run at their own effort, high. No setting changes them.

**The question for one value** has four options: the current value first, then three near values.
- The current value is the valid value in `<ctx>/options`, else `opus max` for spec and the Normal value for each other step.
- The near values are the same model one effort up, the same model one effort down, and the same effort on a different model.
- The different model is opus, or sonnet when the current model is opus.
- At an end of the effort list, take the two efforts on the other side.
- "Other" takes any value. When a value from "Other" is not valid, ask that step again.

Write no file before each value is valid.

## The model of spec

Ask one question: the model and the effort of spec. The first option is `opus max`. Say why in its description: spec holds the decision that all the later steps follow. The other options are `opus xhigh`, `opus high` and `sonnet max`.

This question comes together with the questions of start. The answer holds also when the user chooses a new worktree: the session there does not ask again. Keep the answer until task.md is there.

Then write the line `spec: <model> <effort>` into `<ctx>/options`. Keep each other line of the file. With no file, make one with only this line.

## The settings of the run

These questions come at once after the answers of the user to spec, while the agent of spec writes the decision. When spec had no question, they come when spec ends. After them the user can leave. Do not ask if the run is automatic or by hand.

Ask in one AskUserQuestion call:

1. **The models**, when the line names two or more steps. The options are Light, Normal, Heavy and "Edit each value". When the line names one step, ask the question for one value in its place.
2. **The review limit**, when the line names `review_rounds`.
3. **Who answers**, when the line names `decide` or `deadline`. Ask it also with question 1, when `<ctx>/options` has no valid `decide` line or has the line `auto: false`.

A file with the line `auto: false` is from an earlier version. Its values are the current values, and the current values come first.

### The approval

The text of question 1, or of the question for one value in its place, says these two things:
- "Your answer approves each wip commit of the run."
- "After the last review round, the run starts two commands of other plugins one time: `/pr-review-toolkit:review-pr errors` and `/code-review xhigh`."

A wip commit is a save point on the branch of the task. A squash removes it before the PR. The approval covers no push, no PR, no deletion and no installation.

When the user gave all the models in words, question 1 does not come. Then the message that takes the words says these two things (A setting in words, item 3).

### The models

| Set | plan | build | review | fix | record |
|---|---|---|---|---|---|
| Light | opus high | sonnet high | opus high | opus high | opus medium |
| Normal | opus high | opus high | opus xhigh | opus high | opus medium |
| Heavy | opus high | opus high | opus xhigh | opus xhigh | opus medium |

- The description of each set gives its use: a small task, a normal task or a hard task. Say in it that the reviewers run on opus with each set.
- Each set has a `preview` with its five step lines. When the options of AskUserQuestion have no `preview` field, as in a terminal, these lines stand at the end of the `description`.
- A set gives a value only to the steps that the line names. The five lines show the value that each step gets.
- When the current values are valid and are no set, "Edit each value" comes first, and its description shows them.
- On "Edit each value", ask the question for one value for each step that the line names, with a maximum of four questions in one call.
- On an "Other" answer, go on as "Edit each value". When its text names a set, the values of that set are the current values. A valid value with a step takes the place of the current value of that step. A valid value that names no step changes nothing.

### The review limit

The limit is the number of review rounds that run with no question. After that number, the user decides before the fixes that bring one more round, or before the round. 0 asks from the first round on. The limit is a whole number from 0 to 99, digits only. The default is 4. The text of the question says: "After the outside review, the count starts again from zero."

- The question has four options: the current value first, then the current value minus 2, plus 2 and plus 4.
- The current value is a valid `review_rounds` of `<ctx>/options`, else 4.
- Replace a near value outside 0 to 99 with the next value on the other side, in steps of 2. At 0, the options are 0, 2, 4 and 6. At 99, they are 99, 97, 95 and 93.
- "Other" takes any value. When it is not valid, ask the limit again.

### Who answers

The question is who answers the questions of the steps from plan to record. The user always answers the questions of spec, those of a change of the code or a real run of it (proof) that the user asked for in words, and those of each step after record. The review limit also always goes to the user.

- **"Ask me"** writes `decide: ask`. This is the default.
- **"Ask me until a time"** also writes `decide: ask`, and it sets a deadline. Before the deadline the user answers, and after it the main session. The description says: "Until 08:00, or write another time in Other. Then the agent answers by the recommendation."
  - The time is the one that the user names, else 08:00. Do not ask for it when the user names none.
  - A valid time is from 00:00 to 23:59. For a time such as `25:00`, ask the time again.
  - After you write `<ctx>/options`, run `<scripts>/step.sh deadline "<ctx>" <HH:MM>`. It adds the line `deadline: <YYYY-MM-DD HH:MM>`, the next time that the clock shows this time. When it fails, write `decide: ask` and remove each `deadline:` line yourself, because the old lines are still there. Then say why, and say that the run asks the user with no deadline.
- **"By recommendation"** writes `decide: recommendation`: the main session answers by the recommendation. The description names what still stops the run before pr: a late question of spec, the review limit, a question of a change of the code or a real run of it (proof) that the user asked for in words, for example when the change goes against the spec or the plan, a permission, a question with no fit option, and a step that failed two times or changed nothing.

The current value comes first: the answer of a valid `decide` line, else "Ask me". With `decide: ask` and a valid `deadline:` line, it is "Ask me until a time" with the time of that line. An "Other" answer that names a time is "Ask me until a time". For a different "Other" answer, ask this question again.

## The form of `<ctx>/options`

One line for each value, here with the Normal values and the default limit:

```text
spec: opus max
plan: opus high
build: opus high
review: opus xhigh
fix: opus high
record: opus medium
review_rounds: 4
decide: ask
```

- When you asked question 1, write the file whole: the values that stay and the new ones. Write no `auto:` line. When you also asked question 3, write no `deadline:` line: `step.sh` adds the new one. Else the old `deadline:` line stays as it is.
- When you asked less, change only the lines that you asked. An answer to question 3 also removes the old `deadline:` line.
- Then get the State block again. It has no `settings: ask before the run:` line now. If it has one, ask what it names.

## A setting in words

The user can change a setting at any time, for example «ревью на sonnet high», "limit 6" or "ask me from now on".

1. Change only this line of `<ctx>/options`, or add it. Ask nothing. "Ask me from now on" writes `decide: ask` and removes the `deadline:` line. A time, for example "ask me until 23:00", runs `step.sh deadline`, as above: it also turns a `decide:` line into `decide: ask`.
2. When the value is not valid, ask the question for this one value.
3. Say in one line what changed, and for which steps: the line `review` also changes outside and comments. The next launch of the step takes the new value. An agent at work keeps its own.
   When the words gave the last model that was missing for the run, also say the two things of "The approval" in this message: no card says them. Say also that the user can write "stop". Do not ask, and do not wait.
