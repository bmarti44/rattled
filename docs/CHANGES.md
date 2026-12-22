# Breaking changes

What works in upstream's Rattle and works differently here, or not at all. Each entry says why, and how to adapt. Before 1.0, any release may have some. After it, they need a new major version.

| Since | What changed | Why | How to adapt |
|---|---|---|---|
| 0.1 | The folder `antt/mathlib` is gone: the translation of Lean's Mathlib and its translator | No build uses it, and it was more than half of the repository | Take the folder from [Anthropic's repository](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt/mathlib), and mount it beside AnTT's own libraries as before |
