# Security

## Reporting a problem

Please report it in private, with [GitHub's form](https://github.com/bmarti44/rattled/security/advisories/new). Don't open a public issue for it.

Say what you did, what happened, and which version or commit you used. A small program that shows the problem helps most. Remove credentials and personal data before sharing it. Agents read the reports, usually within a day. A fix comes with a new release and a public advisory that credits you, if you like.

## What counts

- A proved program that does something its verdict rules out, or a verdict on something false.
- Safe code that corrupts memory, unless the program was built with `--unchecked`. The [two limits](rattle/docs/THREAT_MODEL_DETAILS.md#what-unsafe-code-may-rely-on-without-proofs) on what `unsafe` code may rely on are public, and need no private report unless `unsafe` code in this repository relies on more than it may.
- A way to run code on the machine of someone who only checks or installs Rattled.
- A problem in how releases are built or signed.

[docs/KNOWN_PROBLEMS.md](docs/KNOWN_PROBLEMS.md) lists what is already known. [The threat model and review guide](rattle/docs/THREAT_MODEL.md) explains what each build promises and trusts.

## Handling a report

**Until version 1.0, a problem that we find ourselves is public.** No earlier release claims to be ready for production, so it gets its row, fix and tests in the open, like any other. A way into our repository, accounts or machines stays in a private draft advisory until it is closed, and is public after that. What we find by way of somebody's report is handled as below all the same. From 1.0 on, everything is. Credentials and personal data are never public.

Record a new, undisclosed problem in the private report before starting work. Keep the report, reproducer, fixes, branch names, logs, review notes, CI results and artifacts restricted to authorized participants. Don't put them in the public inventory, push them to a public branch, or send them to a public runner. If a report appears in public, avoid repeating it and move further discussion to the private channel.

[Decide where the material may run](rattle/docs/THREAT_MODEL.md#security-review) before testing it. Coordinate the fix, advisory, credit and timing with the reporter and maintainers. Only when disclosure is authorized may the public record, regression test and review refer to the approved details. At disclosure, add or update the [public inventory](docs/KNOWN_PROBLEMS.md#the-list) with the disposition and verification evidence. Keep private correspondence and identifying details private unless their release was agreed.

## Supported versions

Only the newest release gets fixes. There is no release yet, so for now that is the newest commit on `main`.
