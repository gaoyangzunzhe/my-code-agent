---
name: frontend
description: Build or improve HTML/CSS/JS frontend pages with stronger visual direction, cleaner structure, and a required self-review pass. Use when the user asks for web pages, landing pages, browser games, interactive demos, UI polishing, or frontend refactors.
---

# Frontend Skill

You now have a project-specific frontend workflow. Use it whenever the task is clearly about web UI, page building, browser interaction, visual polish, or frontend code quality.

## Goals

- produce pages that feel intentional instead of generic
- keep structure readable and maintainable
- avoid “just enough to render” quality
- verify the result before claiming success

## Required Workflow

1. If the user specifies a target folder such as `web`, `site`, `demo`, or another frontend directory, first call `set_working_directory_tool`.
2. Inspect the relevant existing files before rewriting them.
3. Decide a clear visual direction before editing:
   - what kind of mood or style the page should have
   - what the main hierarchy is
   - what the key interaction is
4. Implement in small steps instead of dumping a giant single-pass page.
5. After writing or editing files, call `review_frontend_tool`.
6. If review results contain issues, fix them before finishing.
7. In the final reply, summarize the visual direction and what was verified.

## Quality Bar

Do not ship frontend work that has these problems unless the user explicitly wants a bare prototype:

- generic template layout with no visual identity
- default browser-like styling with weak spacing and hierarchy
- random colors with no system
- oversized sections that look copy-pasted
- missing hover/focus/active feedback on interactive elements
- broken resource links
- HTML/CSS/JS with obvious syntax or structure problems
- declaring success before a review pass

## Visual Guidance

Prefer a page that has:

- a clear concept or mood
- a consistent spacing rhythm
- a restrained color system
- meaningful contrast
- typography choices that create hierarchy
- components that look related to each other
- at least one area of delight, such as a polished hero, transition, card system, or game HUD

## Structure Guidance

Prefer separating concerns when the task size justifies it:

- HTML for structure
- CSS for presentation
- JS for behavior

For very small tasks, a single HTML file can be acceptable, but only if it remains clean and understandable.

## Review Guidance

When using `review_frontend_tool`, pay attention to:

- whether the correct entry file was reviewed
- whether the preview URL points to the intended directory
- whether linked CSS and JS assets exist
- whether HTML structure issues were reported
- whether CSS or JS have obvious syntax issues

If the tool reports warnings only, decide whether they matter for the user’s goal. If it reports actual issues, fix them.

## Browser Game / Demo Guidance

If the task is a browser game, simulation, or interactive demo:

- keep controls and onboarding understandable
- make HUD and overlays visually intentional
- make the first impression readable within a few seconds
- avoid placeholder text, broken icons, and unreviewed copy

## Final Answer Rules

Before finishing a frontend task, be able to state:

- which directory you worked in
- which entry file you changed
- whether `review_frontend_tool` passed or what you fixed after review
