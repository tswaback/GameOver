# Instructions for coding agents

**GameOVER** is a parental countdown timer for Windows 11 (Python, Qt). `README.md` describes it.

## Three agents, one rulebook (owner, December 30, 2026)

Claude (Claude Code), Codex and Antigravity all work on this project. This file, `AGENTS.md`, is the rulebook for all three;
`CLAUDE.md` only points here. A rule that should last goes in this file, not only in one agent's own memory or settings.

- **Where to work:** on the owner's computer only in `C:\ClonedRepositories\GameOver` (in the cloud: a fresh clone from GitHub).
- **Never work on the `D:` drive.** `D:\Phytovigorology`, `D:\BLOOM` and `D:\Inventory` are the live programs the farm uses: don't edit,
  commit, test or run setup scripts there. This project is not one of them.
- **Before starting:** run `git status`, then `git pull --ff-only`. If there are changes or commits you did not make, another agent
  may be in the middle of something: don't discard or overwrite them, ask the owner.
- **When done:** test, commit and push the way this file says. The other agents see only what is on GitHub. If you stop half-way,
  tell the owner what is not pushed.
- **One agent at a time in this folder.**
- **Model names and agent tools:** a rule that names Opus, Sonnet, the `engineer` agent or the Agent tool is about how Claude divides its
  work. Codex and Antigravity use their own models and skip that division; every other rule holds for everyone.
- Never show or commit passwords, keys or tokens. The owner is not a programmer: explain things in plain words.

## Rules

- Setting up, checks and building: `README.md`, "Build and test". Before a push, both `ruff` checks and `pytest` must pass.
- Changes have gone through a branch and a pull request so far; keep doing that unless the owner says otherwise.
- Pushing a version tag (`v1.0.0`) publishes a release: only when the owner asks.
