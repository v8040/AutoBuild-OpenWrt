# OpenWrt configuration

## Config path convention

Configs use a layered fragment system driven by `configs/manifest.yaml`:

```text
configs/
├── manifest.yaml              # Single source of truth: devices, fragments, branches, build matrix
├── fragments/                 # Reusable config blocks
│   ├── common.conf            # Shared tail block (all builds)
│   ├── router-base.conf       # Router rootfs/wpad/USB
│   ├── apps-full.conf         # Full-featured LUCI apps
│   ├── apps-light.conf        # Medium LUCI apps
│   ├── apps-nano.conf         # Minimal LUCI apps for low-memory devices
│   ├── rootfs-base.conf       # RootFS partition scheme & wireless drivers
│   └── mt798x.conf            # MT798x driver & property configs
├── devices/                   # Device-specific overrides (branch-independent)
│   ├── ax3000t.conf
│   ├── d2.conf
│   ├── r1cl.conf
│   ├── r1cm.conf
│   ├── rm2100.conf
│   ├── rootfs.conf
│   └── ax3000t-mt798x.conf
├── openwrt-depends         # OpenWrt build dependencies
└── armbian-depends          # Armbian build dependencies
```

### How it works

- **`configs/manifest.yaml`** defines devices, their fragment inheritance, branch metadata, and the build matrix
- **`scripts/build_plan.py`** is the single source of build plan generation: validates manifest, fragments, devices, scripts and filters, assembles configs, resolves upstream commits and cache keys, and emits the Discover matrix for build and prewarm modes
- **`scripts/assemble_config.py <manifest> <branch> <device> <out>`** is a thin CLI wrapper around the shared assembly function in `build_plan.py`
- Both scripts use `yq` to convert YAML to JSON; `pyyaml` is installed via `python3-yaml` in `configs/openwrt-depends`
- Discover generates all metadata and derived flags; `build.yml` only executes mechanical OpenWrt build steps and does not read the manifest

### Assembly priority (low → high)

```text
fragments (inherits list) → branch config → branch_overrides → device config
```

Branch-specific device overrides (`branch_overrides` in manifest) apply only to the specific (branch, device) pair. Device configs are branch-independent — branch differences are declared in the manifest, not in device files

### Device `board` alias

A device entry may set `board: <name>` to use a different board name than the device key.
`build_plan.py` resolves incoming board filters through the alias to the internal device key,
and stores both `device_key` and `board_alias` in the plan.
Example: `ax3000t-mt798x` has `board: ax3000t` — different fragments for the
MT798x branch while sharing the same physical board name

### To add a device

1. Create `configs/devices/<name>.conf` with target lines and device overrides
2. Add device entry to `manifest.yaml` (under `devices` with inherits + config)
3. Add the device to the branch list(s) in the `matrix` section

### To add a package to all builds

Edit the relevant fragment in `configs/fragments/`

`source_branch` is one of: `immortalwrt`, `lede`, `immortalwrt-mt798x`. The `branches` section in `configs/manifest.yaml` is the **single source of truth** for repo URLs and branch names — `build_plan.py` reads them in Discover and passes resolved values in each plan, so no duplicated hardcoded mappings exist:

| source_branch      | repo (in manifest.yaml)    | branch (in manifest.yaml) |
| ------------------ | -------------------------- | ------------------------- |
| immortalwrt        | immortalwrt/immortalwrt    | master                    |
| lede               | coolsnowwolf/lede          | master                    |
| immortalwrt-mt798x | hanwckf/immortalwrt-mt798x | openwrt-21.02             |

To add a new source branch, declare it in `branches` and `matrix` sections of `configs/manifest.yaml` — no additional code changes needed

## `functions.sh` utilities

- `info <msg>` / `success <msg>` / `warning <msg>` / `error <msg>` — colored log output with tput/ANSI fallback for consistent CI logging. Adopted by ALL scripts including preset scripts
- `optional_step <cmd> [args...]` — run an optional helper with warning-continue semantics when strict shell options are enabled
- `sparse_clone <branch> <repo-url> <path>...` — sparse-clone one or more directories from a repo in one clone AND fix relative Makefile include paths against the current build tree. Uses 6 fixed sed rules plus `normalize_lang_mk`, which resolves rust/golang mk includes (`rust-package.mk`/`rust-values.mk`/`rust-host-build.mk`/`golang-package.mk`/`golang-host-build.mk`/`golang-values.mk`) against the current tree (`include/` first, then `feeds/packages/lang/<lang>/`), warning and leaving the line untouched when neither exists. The `../`-level luci.mk rule was intentionally excluded to avoid partial-match collisions with `../../luci.mk`
- `set_argon_bg` — copy `images/bg1.jpg` into the Argon theme `background/` directory and overwrite legacy `img/bg1.jpg` when present
- `patch_apk_version` — wrap OpenWrt `scripts/apk-version.sh` with `scripts/apk-version-compat.sh` (backup kept as `scripts/apk-version.upstream`) so legacy suffixes rejected by APK are normalized before upstream conversion
- `rm_pkg <pattern>` — find and remove packages matching pattern
- `rm_dep <pattern>` — strip matching dependency references from all Makefiles
- `sub_name <search> <replace>` — replace display text in luci `.htm/.js/.json/.lua/.po` files
