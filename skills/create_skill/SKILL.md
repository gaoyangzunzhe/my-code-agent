---
name: create-skill
description: Create or update a skill for this project. Use when the user wants to add a new skill, define skill format, write SKILL.md, or understand how skills should be organized under the local skills directory.
---

# Create Skill

You now have expertise in creating skills for this project.

## Goal

Create a new reusable skill under the local `skills/` directory, following the format already used by this project.

## Required Format

Each skill uses this structure:

```text
skills/
  <skill_name>/
    SKILL.md
```

The required file is `SKILL.md`.

## SKILL.md Format

Each `SKILL.md` must contain:

1. YAML frontmatter at the top
2. Markdown body below

Example:

```md
---
name: example-skill
description: Short description of what the skill does and when it should be used.
---

# Example Skill

Skill instructions go here.
```

## Frontmatter Rules

Frontmatter should follow these rules:

- include `name`
- include `description`
- keep `name` short and stable
- use `description` to explain both:
  - what the skill does
  - when the model should use it

### Naming Rules

- skill directory name should be simple and stable
- prefer lowercase letters with hyphen or underscore style kept consistent with the project
- `name` in frontmatter should be human-readable but still concise

## Description Rules

The `description` is important because it helps the agent decide whether to use the skill.

A good description should mention:

- the task type
- the file type or domain if relevant
- the trigger condition

Bad example:

```md
description: Handle files
```

Better example:

```md
description: Process .docx files and generate scripts or workflows for reading and editing Word documents. Use when the user asks to work with .docx files.
```

## Body Writing Rules

The Markdown body should tell the model how to use the skill.

Recommended contents:

- what the skill is for
- common use cases
- suggested workflow
- important rules or constraints
- references to dependencies or fallback approaches

## How To Create A New Skill

Follow this process:

1. Decide the skill purpose.
2. Decide the skill directory name.
3. Create `skills/<skill_name>/SKILL.md`.
4. Write frontmatter with `name` and `description`.
5. Write the Markdown body with practical instructions.
6. Make sure the description clearly says when the skill should be used.
7. Check that the skill fits the current project conventions.

## Project-Specific Notes

This project currently scans skills from:

```text
skills/*/SKILL.md
```

So when creating a new skill:

- do not use the old `skill.json + README.md` format
- use `SKILL.md` directly
- keep the skill self-contained unless extra resources are really needed

## When Extra Files Are Acceptable

The current project mainly expects `SKILL.md`.

If a skill becomes more complex, extra folders can be added later, such as:

- `references/`
- `scripts/`
- `assets/`

But only add them when the skill truly needs them.

## Quality Checklist

Before finishing a skill, verify:

- the directory is under `skills/`
- `SKILL.md` exists
- frontmatter is present
- `name` exists
- `description` exists
- description clearly states when to use the skill
- body gives practical guidance
- format matches existing project skills

## Current Example

Current example skill in this project:

- `skills/docx/SKILL.md`

Use it as a style reference when creating new skills.
