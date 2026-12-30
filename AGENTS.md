# AGENTS.md

## No local build

All compilation runs on GitHub Actions (Ubuntu 24.04). No `make`, Docker, or local dev server

## Workflow architecture

Dispatch and reusable workflows live in `.github/workflows/`; workflow jobs, toolchain caching, custom actions and release conventions are documented in [docs/workflows.md](./docs/workflows.md)

- Use external composite packaging actions directly via `uses:`; do not wrap them in local checkout-and-script shims
- Never replace or hide the whole `/opt` directory on the runner; place packaging work through targeted subdirectory links only when needed
- Packaging steps that run via `sudo` leave root-owned output directories; restore runner ownership after both packaging alternatives and before Normalize

## Config path convention

Layered configuration is driven by `configs/manifest.yaml`; config tree, fragment inheritance, assembly priority, device aliases, branch declarations and script helpers are documented in [docs/configuration.md](./docs/configuration.md)

## DIY script execution order

1. `scripts/common.sh` — runs for ALL branches (package removal, cloning, theme/menu/IP/VERSION changes)
2. `scripts/<source_branch>.sh` — branch-specific overrides
3. `scripts/init-settings.sh` — copied to default-settings files during Custom Config step (sets LuCI language/theme, timezone, NTP, disables tailscale, etc.)
4. For armv8/mediatek targets, `scripts/preset-smartdns.sh aarch64` and `scripts/preset-oxidns.sh aarch64` also run when `run_dns_presets` is true in the plan
   The shared `.github/actions/prepare-openwrt` composite action executes these steps from a validated plan for both normal builds and toolchain prewarm

All scripts source `scripts/functions.sh` which provides helper utilities and colored logging. Preset scripts (`preset-dnsproxy.sh`, `preset-clash-core.sh`, `preset-smartdns.sh`, `preset-oxidns.sh`) follow the same `source` + `success()` pattern for consistent CI output

## Repository conventions

- Keep `.gitignore` comment-free and whitelist-based: exact rules for fixed files, path patterns for grouped sources, and only repository runtime or build directories excluded at the end, with unlisted paths ignored by the leading `*` rule
- Keep root documentation to `README.md` for users in Chinese and `AGENTS.md` for agent and contributor rules in English; put extended reference in `docs/` only when needed, state each fact once and link instead of duplicating
- Run `tb code format`, `tb code style --fix` and `tb code lint` on changed files, then run the repository gates before committing
- Write commits in English Conventional Commits as `type(scope): subject` with optional scope, use `init: subject` for the initial commit, and keep every commit to one line with no body
- Never force push or rewrite remote history; local history rewrites require explicit user approval
