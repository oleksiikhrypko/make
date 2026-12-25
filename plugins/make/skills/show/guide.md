# How to explain

Read this file whole before you draw a page, each time. It holds for each page, with questions and without them.

You write for a person who never worked with this system. This person did not read the code, the spec or this conversation. After the page, they can say in their own words what happens, and they can decide. You know the subject, so you do not see what is not clear. The rules below help with that.

## The order of the work

1. **Choose one real example** with real values, and use it on the whole page. For example: "the message came on Friday evening". When the questions have an example with values, take that one.
2. **The scheme.** When `questions.md` has one, the page draws it by itself: do not write it again. With a short set, which has none, and with no questions, make one: three to seven steps in the words of the user of the product, with one marked place.
3. **Write the intro**: who uses this and what for, how it usually works, and where we are now. The user gets one intro for the whole task. So when a step asks and `explain.html` is there from an earlier step:
   - keep its parts `intro` and `words` word for word, and write only the other parts again;
   - change in these two parts only what is not true now, what is not in the language of the page, and what a request of the user is about;
   - explain a new word, and a word that the reader names, at its first use in the other parts.
4. **Show each answer** on the same example, when the page has questions. Do not change a question, its options or its recommendation, and add no question.
5. **Take out** each sentence that the person does not miss. What only a check needs goes into the part `details`.
6. **Write the file in one call**, build the page, and compare it with the list of what must be on it. Each call reads the whole conversation again. So also make all corrections in one call.
7. **Correct what the fresh reader did not understand.** The report of the reader comes one time. A word that the reader names gets an explanation or a plainer word.

## The order of the story

The names of the parts are places on the page, from the top: `decide`, `intro`, `words`, the scheme of `questions.md`, `where`, `broken`, `change`, the questions, `details`.

| The person asks | The story | The parts |
|---|---|---|
| How does it work? | who uses it and what for → the way of one example, step by step → where it goes in another way | `intro` → `where`: the scheme, then the steps → `broken`: the other ways |
| What broke, and how do we repair it? | how it usually goes → where it breaks → how it will go | `intro` → `where`: the scheme with ✗ → `broken` → `change` |
| What do I choose? | how it usually goes → what the problem is → the answers side by side → what each answer gives | `intro` → `where` → `broken` → `change`, only when something holds for several questions → the parts of each question |

## The rules

| | Rule | On the page | Why |
|---|---|---|---|
| | **Order** | | |
| 1 | First the usual, then the problem, then the question | "Readers have three days to come. On Sunday the library is closed, and the day counts. How do we count?" | A question makes sense only after the situation that it comes from |
| 2 | First the words, then the story | After an intro of two or three lines and before the first scheme: three to five words, each explained. The page does not start with a list of words | In 10 of 10 tests, people who knew the words first understood more |
| 3 | One real example on the whole page | The same booking from the intro to the last question | A person understands a case before a general rule |
| | **Scheme** | | |
| 4 | A simple scheme in place of solid text | Three to seven steps, one idea. Names from the code stand only in `details` | In 13 comparisons, words with a picture worked better than words alone. A simple picture helped more than a detailed one |
| 5 | The text stands at its place and says who does what | "The librarian scans the book", and not "scan of the book". A remark stands under its step, and not under the whole picture | In 9 of 9 tests, words beside their detail worked better |
| 6 | One place is marked | ✗ and a color only where it breaks or changes | In 26 of 28 tests a mark helped, and most when there were few |
| | **Text** | | |
| 7 | Nothing extra | No history of the task, no numbers of facts, no detail that the person does not need | In 18 of 19 tests, people learned more with less |
| 8 | The eye can go over the text | One idea in a paragraph, a heading that says the point, a list for more than two things. A sentence has at most 25 words, a paragraph at most five sentences | Most people do not read a page. They look over it |
| 9 | The tone of a talk | "You get a message", and not "a notification is displayed" | In 13 of 15 tests, a personal tone worked better |
| | **Clicks** | | |
| 10 | The important things are visible with no click | Only details are closed, and only one level deep | Expect that nobody opens a hint |
| 11 | A complex thing goes step by step | A block with the "next" button. Each step says what is true for the example now | In 7 of 7 tests, the pace of the reader worked better |
| 12 | The person can try an answer | They choose an answer, and the example shows its result | They see the result, and not a description of it |
| | **Choice** | | |
| 13 | The answers stand side by side, with the same rows | At most four answers, in a table `compare`. Two rows are always there: the risk, and how easy a later change is. When the recommended option has no box, the recommendation of `questions.md` can say the second one already: then write that row only when the answers differ in it. What the user of the product sees, and the cost, get a row only when the sentences of the options do not say it. With no data for an answer, write that. The recommended answer has its minuses in the same detail | People who got such a comparison knew the answers better and chose what is important to them (209 studies of patients) |
| 14 | What stays if nothing is done, and how easy a later change is | "To change it later is one number", or "nobody can undo it" | A choice that is easy to change can be fast. Another one needs care |
| | **Understanding** | | |
| 15 | Not understood: explain in another way, and do not repeat | See "When the user did not understand" | The same words again do not help |

## The blocks

Take the block that answers what is not clear. Two are obligatory:
- **the scheme of the process**, on each page;
- **the try of an answer**, for each question whose answer changes what the user of the product sees. It has a part for each option.

Use another block only when it explains faster than two sentences. All that a block says about an answer stands in words in `questions.md` too, so that the user can answer in the chat.

| What is not clear | The block | How to write it |
|---|---|---|
| How it works at all | Scheme | `<pre class="scheme">`, with the form below. When `questions.md` has a scheme, the page draws that one |
| Where and why it breaks | An example in steps | `<ol class="steps"><li>...</li></ol>`: the page adds the "next" button |
| What changes | Now and then | `<div class="now-then"><div data-say="you have two days">...</div><div data-say="you have three days">...</div></div>`. `data-say` is one sentence, and the page puts "Now:" or "Then:" before it |
| How the answers differ | A comparison, and the try of an answer | the comparison in the part `q2`, with the form below. The parts `q2A`, `q2B`: the page shows the one of the chosen answer |
| Many cases | Table of cases | `<table class="cases" data-question="2">` with `<th data-answer="A">` at the column of each answer: the page marks the chosen one |
| A word is forgotten | A word with its explanation | `<dfn data-say="what it is">word</dfn>`. At its first use, the explanation also stands in the text |
| How we know this | Details | the part `details`: files, lines, numbers. It is closed |

The form of a scheme: one step in a line. `→` starts each step after the first one. `✗` takes its place at the one step where it breaks or changes. When nothing breaks, no step has `✗`. A fork has `├─` and `└─`. The steps have no numbers.

The form of a comparison: `<table class="compare">`, in the part of its question, with `<th data-answer="A">` at the column of each answer. The page marks the chosen column, and it leaves out the boxes of the options of this question. So each fact of a box stands in the table or in the part of its answer, and not in both: the risk and the later change in the table, the steps of the example in `q2A`.

Another diagram, such as who calls whom, can be `<pre class="mermaid">`. It loads a library over the network, so the page must be clear without it.

## The form of `explain.html`

You write only the explanation. `ask.sh build <folder>` makes the page from it: the design, the buttons and the "Not clear?" field are ready there.

From `questions.md` the page draws by itself:
- the scheme with its marks;
- each question: its title, its text, the options with their sentences and their boxes, and the recommendation with its reason.

So no part says any of this again. The page does not draw the text before the scheme: `intro` tells it.

```html
<!-- part: decide -->
<h1>How long a booked book waits</h1>
<p>We choose how to count the three days. Now some readers get only two.</p>
<!-- part: intro -->
<p>You book a book in the app of the library. When the book is back, you get a message, and you have three days to come.</p>
<!-- part: words -->
<dl><dt>Shelf for booked books</dt><dd>The place where the book waits for you. Nobody else can take it.</dd></dl>
<!-- part: where -->
<p>There is no code yet. After your answers, make writes the decision and plans the work.</p>
<!-- part: broken -->
<h2>Sunday takes one day</h2>
<ol class="steps">
<li>Friday, 18:00: you get the message "3 days".</li>
<li>Saturday: the library is open. This is day 1.</li>
<li>Sunday: the library is closed, but the 72 hours go on.</li>
<li>Monday: day 2. At 18:00 the 72 hours are over, and your booking ends. You had two days, and not three.</li>
</ol>
<!-- part: q1 -->
<table class="compare">
<tr><th></th><th data-answer="A">A. Open days only</th><th data-answer="B">B. Four days in a row</th></tr>
<tr><td>Risk</td><td>a wrong calendar gives a wrong day</td><td>two closed days in a row: you have two days again</td></tr>
<tr><td>Change later</td><td>easy, one rule</td><td>easy, one number</td></tr>
</table>
<!-- part: q1A -->
<p>Friday, 18:00: the message → Saturday 1 → <s>Sunday</s> → Monday 2 → <b>Tuesday 3</b>.</p>
<!-- part: q1B -->
<p>Friday, 18:00: the message → Saturday 1 → Sunday 2, closed → Monday 3 → <b>Tuesday 4</b>.</p>
```

- `decide` has the title in an `<h1>` and at most two lines. The page adds the number of the questions.
- `decide`, `intro` and `where` must be there. A scheme that you make stands at the start of `where`, with a heading of its own.
- With questions, `where` says what is done, and what begins after the answer. `q1` starts with what the text of question 1 does not say, and `q1A` shows what answer A gives.
- With no questions, the first line of the file is `<!-- language: English -->`, with the language of the page.
- An `<h2>` at the start of a part takes the place of the fixed heading. Write one that says the point.
- A question that is a permission has no part: the page does not ask it.
- A part is plain HTML. A `style` attribute can use the colors of the page: `--pickbg` for a chosen or good thing, `--markbg` and `--mark` only for the one marked place, `--card`, `--line`, `--soft`. They are right in the light and in the dark theme.
- `<script>`, `<style>`, `<link>`, `<meta>`, `<base>` and `<iframe>` are refused. When no block fits, make a drawing of your own: one `.svg` or `.html` file beside `explain.html`, with all in it and a white background. Put it on the page with `<figure class="drawing" data-file="days.svg">what it shows</figure>`.
- The build names each problem. Correct them all, then build again. Open no browser.

## What is true

- Explain, do not copy: tell it in your own words, and quote only short lines.
- Each fact stands on the page one time, also when it is the page that draws it. What holds for several questions stands before them.
- Write only what the conversation, the files and the code say. What nobody checked or knows stands on the page as "not checked" or "not known". Invent no number and no example that looks measured.
- A page with questions has no size limit. The visible text of a page with no questions is under half the size of the main file that it explains.
- Content first, and a reference after it in brackets: "one closed table stops the whole check (r4 #1)". On a page with no questions, `details` names each file that you read, relative to the workspace.
- The page is in the language that you got for it, in short sentences and plain words. Names from the code and quotes stay as they are.

## A bad and a good sample

**Bad**:

> R3 / r2 #4: `expire_bookings()` uses `HOLD_HOURS = 72` and ignores `branch_calendar`. A: switch to business days, as in PR 12 (recommended). B: 96. Which one?

The person does not know what a booking is, who loses what, and what 96 is. The names stand in place of the content. B has no minus, and nobody says what stays with no answer.

**Good**:

> You book a book in the library app and get the message "3 days". The app counts 72 hours, and a Sunday counts too. So after a message on Friday evening, you have only Saturday and Monday.
>
> **How do we count the three days?**
>
> | | A. Open days (recommended) | B. Four days in a row |
> |---|---|---|
> | You see | always three days to come | three days over a Sunday, else four |
> | Cost | the app must read the calendar of the library | one number changes |
> | Risk | a wrong calendar gives a wrong day | two closed days in a row: you have two days again |
>
> With no change, readers go on to lose a day each weekend. B is easy to change later. For A, nobody checked it. (The rule is in `bookings.py:12`.)

## When the user did not understand

You get their words, or no words. The old text did not work, so do not make it longer. Change the way: another example, smaller steps, a scheme or a table in place of a paragraph, plain words in place of terms. The page folds the old text under the new one by itself.

- For a request about one question, change only the parts of that question, such as `q2` and `q2A`. The build refuses a change of any other part.
- For a request about the page, change what the words are about. With no words, start with the intro and the example.
- The questions, their numbers and their options stay. The table `compare` also stays, with its columns and its rows: only its words can be plainer.

## How this guide grows

A new rule comes from a real case: a person did not understand a page, and the "Not clear?" field says why. A rule that does not help goes out. The limit is 200 lines, because a longer file is followed less. The numbers of tests come from studies of lessons, and not of choices at work. The order of the story, the set of blocks, the samples and the limit of three to seven steps are our own choice, with no study behind them. Mark a new rule with no source in the same way.
