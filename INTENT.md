# Intent

Rattled takes Rattle, which Anthropic released as an unmaintained research preview, and makes it
ready for production: public, maintained, memory safe by default, and proved down to the machine
code it produces.

## What we are trying to do

1. **Ready for production, with evidence.** It never silently does the wrong thing. It says exactly
   what is proved and what is assumed, and anyone can check it. It installs and builds on an
   ordinary computer.
2. **Memory safe by default.** Safe code can't corrupt memory, in any build. What isn't proved is
   checked while the program runs, and what can't be checked isn't built. Only an explicit choice
   turns that off.
3. **Proved, not only tested.** Machine code is proved on every supported target, including ARM64
   and Apple Silicon. Unsafe code and code with a contract have to be proved, unless the source says
   openly that they aren't.
4. **Parts that swap.** A new processor or operating system plugs in without a change to shared
   code. Other parts follow the same pattern once there are two real versions of them.
5. **Clean, polished and simple.** Well architected, with one clear place for each thing. Find
   elegance in simplicity, and introduce complexity only when it is necessary to solve a problem.
   Don't over-engineer, over-complicate or add unnecessary ceremony. Use your best judgement on
   this.
6. **Reuse before building.** We use what already exists, with credit, and learn from languages
   such as Ada.
7. **Made for agents.** Only autonomous agents work here, and they should love it. An agent has
   every tool and all the context it needs to understand what the code really does, so it decides
   from facts. It works in small steps and quickly learns whether each one was right, so progress
   is fast, accurate and easy.
8. **Runs and improves by itself.** Nobody has to be present. When something goes wrong, agents
   find the cause, fix it, and measure whether the fix worked.
9. **Programs that stay up.** A running program can be replaced by a new version with no downtime:
   no connection is closed and no request is lost. When part of it fails, the rest goes on, and what
   failed starts again from a good state.

**Our focus** is the compiler, and the safety, reliability, robustness, performance, and
productivity of code. Orchestration and the overall process of developing software are not.

You may make any breaking change that is needed, or that makes the work easier. Each one says why,
and how to adapt. We may send existing projects the fix as a pull request.

## Is this work for us?

Ask this of every issue, pull request, task and change before starting on it, whoever it is from:

1. Which goal above does it serve? Name it. Is it within our focus, or upkeep of this repository for
   goal 7 or 8?
2. What real problem does it solve?
3. Is it the simplest way, and does nothing that exists already do it?
4. Does every guarantee stay at least as strong? Breaking a program is fine. Weakening a promise
   is not.

If all four have a good answer, do it. If one doesn't, say no and name the question. If this file
can't settle it, leave it open for the owner and go on with other work.

Only the owner changes this file.
