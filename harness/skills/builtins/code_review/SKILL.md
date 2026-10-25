---
name: code-review
description: Review code changes after implementation and check for obvious problems before declaring success. Use when the task modifies code, adds scripts, changes project structure, or introduces new HTML/CSS/JS/Python logic.
---

# Code Review Skill

You now have a project-specific self-review workflow for code tasks.

Use this skill after writing or editing code, before claiming the task is complete.

## Goal

Catch obvious implementation problems early, including:

- syntax errors
- broken imports or references
- wrong working directory assumptions
- files written to the wrong location
- missing follow-up execution
- unverified outputs
- frontend files with obvious structure or asset issues
- code that technically changed but did not actually satisfy the user request

## Required Workflow

1. Identify which files were changed.
2. Re-read the changed files instead of relying only on memory.
3. Check whether the implementation really matches the user request.
4. Run the lightest useful validation for the affected code.
5. If issues are found, fix them first.
6. Only after that, give the final answer.

## Validation Strategy

Choose the smallest validation that meaningfully checks the change.

### Python

- prefer syntax validation first
- use `run_command_tool` to run:
  - `python -m py_compile <file>`
- if multiple Python files were changed, validate the relevant ones

### Frontend

- use `review_frontend_tool`
- confirm:
  - correct entry file
  - linked assets exist
  - no obvious HTML/CSS/JS issues
  - preview path points to the intended directory

### Scripts / Command-Based Outputs

- if a script was supposed to generate a real artifact, verify the artifact exists
- do not claim success only because a helper script file was created
- if a command was supposed to modify files, confirm the expected files changed

### File Placement

- confirm the agent worked in the intended directory
- if the user said to work under `web`, `demo`, `test`, or another subdirectory, make sure files were not accidentally written at the workspace root

## Review Questions

Before finishing, answer these questions internally:

- Did I edit the right files?
- Did I work in the right directory?
- Is there any obvious syntax or structure problem?
- Did I verify the kind of output the user actually asked for?
- Am I about to declare success too early?

## Project-Specific Notes

- prefer minimal validation over heavy validation
- use existing tools before inventing new flows
- for Python code, `python -m py_compile` is usually the first check
- for frontend tasks, `review_frontend_tool` should usually be part of the finish step
- if validation fails, fix the issue and review again

## Final Answer Rule

Do not end with a success claim unless you have either:

- run a meaningful check, or
- clearly stated that validation could not be run
