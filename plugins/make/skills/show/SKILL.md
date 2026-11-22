---
name: show
description: Write one web page that explains what you pick - a task's problem and its solution, the open questions of its current step, or anything you describe - to context/show/<name>/index.html, then offer to open it. With no input it asks what to show. Started only by typing the slash command; a plain-text request does not trigger it.
argument-hint: "[what to show]"
disable-model-invocation: true
allowed-tools: Bash(${CLAUDE_PLUGIN_ROOT}/scripts/resolve.sh *)
---

# make:show

One web page that explains what the user picks, designed for that request: visual, and interactive where the content allows. Only the user starts this command, by typing it.

## State

!`${CLAUDE_PLUGIN_ROOT}/scripts/resolve.sh "${CLAUDE_PROJECT_DIR}"`

If the block above has none of `task=`, `NO TASK`, `SEVERAL TASKS` and `NO SUCH TASK`, run `<scripts>/resolve.sh "<the session's folder>"` yourself.

- `<workspace>` is the State block's `workspace=`, `<task>` its `task=`, `<ctx>` is `<workspace>/` plus its `ctx=` line; `<scripts>` is `${CLAUDE_PLUGIN_ROOT}/scripts`; `<language>` is `${CLAUDE_PLUGIN_ROOT}/skills/apply_language_rules/SKILL.md`.
- The `has:` lines name the task's files relative to the workspace: `has: context/make-show/spec.md` is `<workspace>/context/make-show/spec.md`.
- `NO REPO ON BRANCH` and `NO REPOS` do not matter here: the lines after them still hold, and the page reads only the task's files.

## What to show

**Arguments** say what to show. When they name a task that is not `<task>`, run `<scripts>/resolve.sh "${CLAUDE_PROJECT_DIR}" <that task>` and take its output as the State block; on `NO SUCH TASK`, name the tasks it lists and ask which. Ask only when the request leaves open what to show or from which files, or when the page's folder exists.

**No arguments**: ask what to show, in one message (AskUserQuestion when the session has it), and write nothing before the answer. The choices come from the State block:

| State block | Choice |
|---|---|
| a `has:` line for spec.md, and no `spec:` line or `spec: stage 4 is done` | the task's problem and its solution |
| `spec: stage 3 is done (options and questions)` | the task's problem and its options, with no decision yet; its open questions, spec.md's Open questions |
| a `has:` line for plan.md | the plan's own choices: the rows of plan.md's Decisions marked "plan's choice" |
| a `has:` line for a description*.md | the problem and the fix as told for the PR, one choice per `description.<repo>.md` |
| always | something else, which the user describes |

`NO TASK`, or a task with no spec.md and no description*.md: only "something else". `SEVERAL TASKS`: run resolve.sh for each task it lists, and name the task in each choice.

## The page

- **Where**: `<workspace>/context/show/<name>/index.html`. `<name>` is `<task>` for the task's problem and its solution; for anything else, 2-4 lowercase ASCII words that name the request, in English when the request is in another language, joined by `-`. Write makes the missing folders.
- **A folder that exists**: when `<workspace>/context/show/<name>/` is already there, ask whether to replace its `index.html` or to use another name. Replace nothing unasked, and delete nothing.
- **Where make:task keeps what**, in `<ctx>`:
  - spec.md: `## Overview` (What the user sees, Why, What we change), its `### Before` and `### After: option <letter>` diagrams, `### Options` with the chosen row marked ✔, `## Problem`, `## Decision`, `## Requirements`, `## Open questions`. At `**Status**: options` it has no decision and no After diagram yet.
  - description.md, or one `description.<repo>.md` per repo: `## Problem` and `## Fix` for a bug, `## Why` and `## Change` for a feature, then `## Not covered / open`.
  - plan.md: `## Decisions`, whose `By` column says "plan's choice" for the plan's own choices.
- **A page about a task** shows the problem (what the user sees, why, and the chain with its failing or missing hop) and the solution (the decision and the chain after it). At `**Status**: options` it shows the problem and the options and says plainly that no decision is taken. A description that says `Not fixed yet.` gives the problem and no fix; one with no Before diagram starts from the change.
- **Explain, do not copy**: summarize, and quote only short lines. Keep the page's visible text under half the size of the main file it explains (spec.md for a spec): choose what explains the request, and leave the rest out.
- **Form**: designed for the request. Visual, and interactive where the content allows. Examples, not a layout: a chain to step through hop by hop with the failing hop marked; the options side by side with the chosen one marked; one card per open question with what each answer changes.
- **One file**: our HTML, CSS, JS and images go inline, images as SVG or `data:` URIs. No other local file, and no local `src` or `href`. Only a library loads over the network, by a `<script src>` or `<link href>` to a known CDN, at an exact version (`name@x.y.z`, never a range or `latest`).
- **Language**: the page and your messages follow the Rules of `<language>`; read it before the first message. `<html lang>` says the page's language.
- **Claims**: only what the files you read say. Mark "unverified" a claim those files mark so, and one you could not check. A Sources part names each file read, relative to the workspace.
- **Nothing else is written**: no file in a task's folder, and no make:task script runs but resolve.sh.

## After writing

Print the page's absolute path and ask whether to open it. On yes, `open <path>` on macOS, `xdg-open <path>` on Linux. Never open it unasked.
