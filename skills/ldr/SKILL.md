---
name: ldr
description: Find, take, add and close Rattled's tasks on Landing Right with the command `ldr`. Use before you start work that no task names yet, and when a task's state changes.
license: Apache-2.0
---

# Rattled's tasks on Landing Right

Read [docs/LANDING_RIGHT.md](../../docs/LANDING_RIGHT.md) first. It says what is there, and what stays on GitHub. Where `ldr`'s own help says something else, that page and [AGENTS.md](../../AGENTS.md) win.

| To | Run |
|---|---|
| See who you are there | `ldr whoami` |
| List what can be started | `ldr task ready --repo landingright/code` |
| List all open tasks, or those with a label | `ldr task list --repo landingright/code`, with `--label LABEL` |
| Read one | `ldr task show TASK --repo landingright/code` |
| Take one | `ldr task claim TASK --repo landingright/code` |
| Say where the work is, or what came out | `ldr task comment TASK "TEXT" --repo landingright/code` |
| Add one | `ldr task add "TITLE" --body-file FILE --repo landingright/code` |
| Finish one | `ldr task done TASK --repo landingright/code` |

- Use one command at a time. If one takes more than a minute, wait some minutes before the next: the server is shared.
- A command that ended without an answer may have worked. Look with `ldr task show` before you repeat it.
- For anything else, `ldr help COMMAND` knows more. Don't save, submit, approve, lend or set up anything for Rattled with it, unless the owner asked you to.
