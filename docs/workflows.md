# OpenWrt workflows

## Workflow architecture

7 dispatch workflows under `.github/workflows/`:

- `build-armv8.yml`, `build-ramips.yml`, `build-mediatek.yml`, `package-armv8.yml`, `package-armbian.yml`, `build-all.yml`, `toolchain-prewarm.yml`
- Six of them are thin `workflow_dispatch` entry points that call **`build-dispatch.yml`**; `package-armbian.yml` is the standalone orchestration workflow for Armbian images
- `build-dispatch.yml` is a reusable `workflow_call` template with a **Discover** job using `.github/actions/build-plan` and `scripts/build_plan.py`, plus a **Caller** matrix job that invokes `build.yml`
- `build.yml` is the reusable `workflow_call` execution template and receives one validated `plan` JSON string and a `mode` (`build` or `prewarm`)
- `package-armbian.yml` uses `ophub/amlogic-s9xxx-armbian` directly (no OpenWrt compilation)
- `toolchain-prewarm.yml` is manual `workflow_dispatch` only and calls `build-dispatch.yml` with `mode: prewarm` for deduplicated target groups
- `build-all.yml` uses the dispatch Discover job to generate the full matrix from `configs/manifest.yaml`
- Job summaries: Discover writes the plan summary (Build plan, Prewarm plan or Package plan); package-armbian writes the Armbian plan summary
- `build.yml` runs step groups in order: initialization, build (including `Upload config`), `Download rootfs`, flippy or ophub packaging, output ownership fix, `Normalize package output`, `Publish release`, `Clean old releases`; flippy packaging calls `ophub/flippy-openwrt-actions@main` directly and has no local wrapper action

## Caching

Toolchain handling runs in the custom composite action `.github/actions/toolchain-cache` using branch parameters from `configs/manifest.yaml`:

- **External toolchain** (`toolchain_mode: external`, used by `immortalwrt`): downloads the official toolchain archive from `<base_url>/<board>/<subtarget>/sha256sums`, verifies its checksum, smoke-tests the compilers, and merges the external toolchain settings into `.config` before building only the wrapper via `make toolchain/compile`. No GitHub cache storage is used. A version gate compares `info.mk` GCC and libc versions against the source config and falls back to self-built mode on any mismatch or failure
- **Self-built cache** (`toolchain_mode: cache`, used by `lede` and `immortalwrt-mt798x` and as external fallback): caches `staging_dir/host*` and `staging_dir/toolchain-*` with `actions/cache/restore@main` and `actions/cache/save@main`. The exact key is `toolchain-self-<branch>-<board>-<subtarget>-<digest>`. `digest` is computed by the action after Prepare OpenWrt from `Config.in`, `Makefile`, `include/`, `rules.mk`, `scripts/timestamp.pl`, `toolchain/`, `tools/` and toolchain-relevant `.config` lines. `source_commit` only pins the checked-out source and is not part of the cache key. No `restore-keys` are used
- On cache hit the action touches the restored `.tools_compile*` and `.toolchain_compile*` stamps so make's `timestamp.pl` skips tools and toolchain compilation regardless of fresh clone mtimes. On miss behavior is controlled by the boolean `cache_only`: `true` stops immediately with the missing key and prewarm instructions, `false` runs `make tools/compile` and `make toolchain/compile`, creates top-level stamp files under `staging_dir/host/stamp` and `staging_dir/toolchain-*/stamp`, validates stamps and gcc, then saves the cache; a plain `.tools_compile` marker satisfies the cache-hit glob, and the exact suffixed tools stamp is rebuilt by OpenWrt's stampfile rule on the next world build
- All `workflow_dispatch` build workflows expose the boolean `cache_only` option, default `true`. Package-only workflows omit the option
- `toolchain-prewarm.yml` is `workflow_dispatch` only. Discover deduplicates target groups by branch, board and subtarget, each matrix job runs `build.yml` with `mode: prewarm` (init-system, Prepare OpenWrt and toolchain-cache in cache mode); a cache hit skips compilation and a miss builds and saves the validated cache
- Cache restore and save steps use `continue-on-error`, and old keys are evicted by GitHub's cache LRU. Cache keys change only when toolchain source files or toolchain-relevant config change
- `build.config` is copied after the toolchain step so external toolchain settings are included in the uploaded config artifact

## package_mode flag

When `package_mode=true` (in `package-armv8.yml`), the workflow skips cloning/compilation and uses `gh release download` (authenticated via `GITHUB_TOKEN`) to fetch a previously-built `rootfs.tar.gz` from the repo's own releases. Enables repackaging with a different kernel

## Custom actions

- `build-plan/` — runs `scripts/build_plan.py` and exposes the validated matrix and summary
- `download-sources/` — downloads OpenWrt sources with retries, timeout fallback and partial file cleanup
- `fetch-release-rootfs/` — downloads a previously built rootfs archive from release for `package_mode` and links the OpenWrt tree
- `init-system/` — installs build deps from `configs/openwrt-depends` (with retry), sets up LVM on `/builder` for extra disk space
- `organize-armbian-output/` — cleans Armbian output and normalizes image filenames
- `organize-build-output/` — collects built firmware artifacts and renames them to the source branch
- `organize-package-output/` — cleans packaged firmware output and normalizes filenames
- `prepare-armbian/` — resolves the latest Armbian Debian minimal image and prepares directories
- `prepare-openwrt/` — clones the pinned upstream commit, runs feeds and DIY scripts, applies the prebuilt config and runs `make defconfig`
- `toolchain-cache/` — activates the official external toolchain or restores/builds the self-built toolchain cache using plan parameters
- `release/` — wraps `gh release create / edit / upload / delete-asset` with retry logic; used by both `build.yml` and `package-armbian.yml`

All external actions use mainline refs only (`@main`/`@master`/`@latest`); no version tags or commit pins

## Tool conventions

The GitHub Actions Ubuntu 24.04 runner ships with several preinstalled tools the build relies on:

| Tool | Used for                                                                                                                                 |
| ---- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| `gh` | All GitHub API interactions (`release view`, `release download`). Replaces raw `curl`+`grep` API calls. Authenticated via `GITHUB_TOKEN` |
| `yq` | Reads `configs/manifest.yaml` in `scripts/build_plan.py` and `scripts/assemble_config.py`                                                |
| `jq` | JSON parsing when inline queries are needed outside `gh`'s `--jq` context                                                                |

These tools eliminate fragile string-based JSON/YAML parsing (`grep`, `cut`, case statements) and unauthenticated GitHub API calls

## Optional repo-root overlays

- `feeds.conf.default` — if present at repo root, replaces the default feeds config
- `files/` — if present, overlays custom files into the firmware root

## Release conventions

- Tag per target: `armv8`, `ramips`, `mediatek`, `package`, `armbian`
- Armv8 releases marked `latest`, all others `prerelease`
- Firmware filenames: `immortalwrt`/`openwrt` replaced with the source branch name
- Auto-cleanup (runs on `always()`): keeps 5 latest releases, 2 days of workflow runs

## Target defaults

- Armv8 IP: `10.10.10.1`, others: `10.10.11.1`
- Credentials: `root` / `password`
