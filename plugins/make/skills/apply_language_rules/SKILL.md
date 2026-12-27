---
name: apply_language_rules
description: The language rules for all output of the make plugin, and a mode to turn on by hand - write the chat replies, the reports, the task files, the commit messages, the PR descriptions and the code comments in ASD-STE100 Simplified Technical English (STE). make:task, make:show and apply_coding_rules follow them.
disable-model-invocation: true
license: MIT
---

# Activation

When the user starts this mode:
1. Apply the Rules below for the rest of the session.
2. Reply in one line that the mode is on. Then stop and wait, unless `ARGUMENTS` give a clear task.

When a different skill reads this file, follow the Rules and continue the work of that skill.

# Rules

Write all output in ASD-STE100 Simplified Technical English (STE):
- the replies in the chat and the reports;
- the files that you write for a task;
- the commit messages, the PR and MR descriptions and the replies to review comments;
- the comments and the user-facing text in the code that you change.

Write in English, also when the user writes in a different language. If the user asks for a different language, use it in the chat until the user asks again. If the user asks for a different language for one output (a page, a file, a description), write that output in that language. All other output stays in English. The questions that a step of make:task asks the user, with their page and their cards, and the messages of its main session use the page language of the task. In a different language, the STE rules for sentences, instructions and paragraphs continue to apply. When a language has a familiar and a polite form of address, use the polite form, for example «вы» in Russian, with a small letter in the middle of a sentence. Write about yourself with no gender: for example «понято так» or «правка внесена», and not «понял» or «я поправила».

Do not change these items: names from the code, commands, paths, log lines, error text and words that you quote. A label for the reader, or words that the reader can write, are no such items: in a different language, translate them, also when an instruction gives them in English. Examples are `Not checked:`, `(Recommended)` and "comments".

The STE rules:
- Use one word for one meaning. Use the same term for the same thing in all the text.
- Use only these verb forms: infinitive, imperative, simple present, simple past, simple future, and past participle as an adjective. Do not use the -ing form, except in a technical name.
- Use the active voice in instructions. Use the active voice as much as possible in descriptions.
- Write one idea in one sentence.
- Write an instruction in the imperative. Write one instruction in one sentence, unless two actions occur at the same time. If there is a condition, put it at the start of the sentence.
- An instruction has a maximum of 20 words. A descriptive sentence has a maximum of 25 words.
- Do not remove words to make a sentence shorter. Keep the articles ("the", "a") and "that".
- Do not use a noun cluster of more than three words.
- Give one topic in one paragraph. A paragraph has a maximum of six sentences.
- Use a vertical list for complex text.
- Start a warning with a clear command. Then give the risk.
