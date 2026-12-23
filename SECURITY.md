# Security

## Reporting a problem

Please report it in private, with [GitHub's form](https://github.com/bmarti44/rattled/security/advisories/new). Don't open a public issue for it.

Say what you did, what happened, and which version or commit you used. A small program that shows the problem helps most. Agents read the reports, usually within a day. A fix comes with a new release and a public advisory that credits you, if you like.

## What counts

- A proved program that does something its verdict rules out, or a verdict on something false.
- Safe code that corrupts memory, unless the program was built with `--unchecked`. [Some ways](rattle/docs/THREAT_MODEL_DETAILS.md#safe-code-can-corrupt-memory-in-an-unproved-build) to do that without a proof are known, and need no private report.
- A way to run code on the machine of someone who only checks or installs Rattled.
- A problem in how releases are built or signed.

[docs/KNOWN_PROBLEMS.md](docs/KNOWN_PROBLEMS.md) lists what is already known. [Upstream's threat model](rattle/docs/THREAT_MODEL.md) says what is trusted.

## Supported versions

Only the newest release gets fixes. There is no release yet, so for now that is the newest commit on `main`.
