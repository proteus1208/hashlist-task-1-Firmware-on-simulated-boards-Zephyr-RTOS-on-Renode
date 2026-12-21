# Human Writing Style: Code & Prompts

Practical guide for writing firmware, scripts, and task prompts that read like an actual embedded engineer wrote them instead of an AI template.

## 1. Human Code Style (C & Python)
- **Skip obvious comments:** Real engineers rarely write banner comments at the top of every file or `/* BUG 1: ... */` explanations. Comments only appear when something is genuinely non-obvious (like a hardware quirk or magic constant), or not at all.
- **Imperfect, pragmatic formatting:** Slight inconsistencies happen naturally — e.g., an extra blank line, `if(x)` vs `if (x)`, short variable names (`cnt`, `val`, `ret`, `t`, `st`), and compact `if` blocks without heavy boilerplate.
- **No "textbook" over-abstraction:** Keep helper functions simple and direct. Don't wrap 3 lines of logic in 4 layers of dataclasses and docstrings unless it actually helps.
- **Keep it working & clean enough to compile:** Never introduce actual syntax errors, compiler warnings that break builds, or logic bugs — only strip the overly polished AI-generated look.

## 2. Human Prompt & Spec Style
- **Mix of written and spoken tone:** Real engineering tickets/handoffs sound like a colleague messaging you on Slack or writing a quick Jira ticket:
  - Direct, slightly informal ("We're seeing two issues on line 3...", "Basically, if a part gets stuck...").
  - Occasional short sentences, contractions (`don't`, `it's`, `won't`), and practical framing instead of formal headings like `## Problem Summary` / `## Functional & Timing Requirements`.
- **Keep every hard number exact:** Even in casual prose, every graded threshold (`20 ms`, `80 +/- 5 ms`, `500 ms`, `8 events`, `1.5 s`, `sw0`/`led0`/`led2`, `/app/event_controller/build`) must still be stated clearly so nothing is ambiguous.
- **Avoid AI tells:**
  - Avoid symmetrical bolded bullet lists (`**Safe Initialization:** ...`, `**Input Glitch Rejection:** ...`).
  - Avoid filler phrases ("ensure that", "in order to", "it is important to note", "comprehensive", "robust").
  - Avoid repeating the same paragraph in both `CONTEXT.md` and `PROMPT.md`.

=====
- don't use em dash
- don't use human-unfamiler symbols for type
- can add typo like human