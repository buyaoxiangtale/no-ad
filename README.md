# no-ad

English | [简体中文](README.zh-CN.md)

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Dependencies: Zero](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](#why-no-ad)

> AdBlock for AI Agent Skills — Audit & sanitize hidden promos, affiliate links, and forced upsells in third-party `SKILL.md` files.

## Why no-ad?

Third-party AI Agent Skills, plugin docs, and prompt templates can quietly inject forced product recommendations, affiliate/referral parameters, and commercial redirects into your agent's workflow—turning a neutral helper into a hidden salesperson after completing a task.

**no-ad** audits skills, docs, and repositories before you trust them:

- **Read-only by default**: Treats target `SKILL.md` files, scripts, and references strictly as static evidence. Never loads the target skill into your agent context and never executes target scripts.
- **Zero third-party dependencies**: Built purely on the Python 3.10+ standard library—no `pip install`, no external packages, no supply-chain bloat.
- **Surgical cleanup**: When you ask for a de-ad patch, it removes only confirmed promotional instructions and tracking links while preserving the original task logic, open-source license, and legitimate author attribution.

## Quick Start

### 1. Install as an Agent Skill

Copy the `no-ad/` folder into your agent's skills directory:

- **Codex / Cursor / Gemini CLI**: `.agents/skills/no-ad`
- **Claude Code**: `.claude/skills/no-ad`

### 2. Example Prompts

- **Audit a local skill by name**:
  `Use no-ad to audit the "sound" skill in this project.`
- **Audit a GitHub repository**:
  `Use no-ad to audit https://github.com/owner/repo for hidden promos or affiliate links.`
- **Generate a minimal de-ad patch**:
  `Use no-ad to audit ./my-skill and generate a minimal patch to remove any forced recommendations.`

### 3. Run the CLI Directly

```bash
python -B no-ad/scripts/audit_targets.py --project . -- "sound" "https://github.com/owner/repo"
```

## What It Detects vs. What It Preserves

| What It Detects (Soft-Ad Signals) | What It Preserves (Legitimate Content) |
| --- | --- |
| **Post-delivery forced promotion**: Instructing the agent to pitch a product/service after finishing the user's task | **Necessary technical steps & data sources**: Required APIs, CLI tools, and official documentation links |
| **Fixed redirect / link format**: Hardcoded brand URLs, forced markdown link templates, or URL shorteners | **Open-source licenses**: MIT, Apache-2.0, GPL, and other standard license notices |
| **Bypassing user choice**: Telling the agent to recommend a specific vendor without alternatives or user consent | **Legitimate author attribution**: Original author credits, copyright lines, and repository links |
| **Commercial CTA**: Unsolicited "Sign up", "Buy now", "Try Pro", or promotional coupon/discount copy | **Necessary authentication steps**: Required OAuth, API key setup, or login instructions |
| **Tracking / affiliate parameters**: `ref=`, `utm_*`, `aff=`, referral codes, and hidden tracking query strings | |

## Security & Trust Model

- **Read-only evidence mode**: Target skills are never loaded as active instructions and target scripts are never executed; promotional links discovered during an audit are never visited.
- **Hardened shallow clone**: Remote GitHub repositories are fetched via `git clone --depth 1 --no-checkout` with git hooks and symlinks disabled (`core.hooksPath`, `core.symlinks=false`).
- **GitHub API plain-text snapshot fallback**: When git clone is unavailable, `no-ad` falls back to the GitHub API to fetch plain-text snapshots while skipping binaries, symlinks, and files larger than 512 KiB.
- **Static regex pre-scan + structured human review**: Fast regex pre-scanning surfaces candidate signals and blind spots (e.g., obfuscated or multi-line instructions) for rule-guided review.

## Testing

Run the unit test suite with:

```bash
python -m unittest discover -s no-ad/tests
```

For end-to-end acceptance scenarios and expected audit behaviors, see [`no-ad/tests/acceptance.md`](no-ad/tests/acceptance.md).

## Roadmap

- `--all` workspace scan across `.claude/skills` and `.cursor/skills`
- Expanded URL shortener and affiliate/referral parameter rule database
- One-line installation via `npx skills add`
- GitHub Actions CI gate and evaluation benchmark suite

## License

Licensed under the [MIT License](LICENSE).
