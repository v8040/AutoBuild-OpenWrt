#!/usr/bin/env python3
"""Generate validated build and toolchain prewarm plans from manifest."""

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


class PlanError(Exception):
    pass


CONFIG_LINE_RE = re.compile(r"^(CONFIG_[A-Za-z0-9_-]+)=(.+)$")
BOARD_RE = re.compile(r"^CONFIG_TARGET_([A-Za-z0-9]+)=y$")
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
LABEL_RE = re.compile(r"^[A-Za-z0-9._-]+$")
DATE_RE = re.compile(r"^\d{2}\.\d{2}\.\d{4}$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")

PLAN_FIELDS = {
    "label": str,
    "source_branch": str,
    "repo_url": str,
    "repo_branch": str,
    "source_commit": str,
    "openwrt_target": str,
    "device_key": str,
    "board_alias": str,
    "kconfig_board": str,
    "kconfig_subtarget": str,
    "toolchain_mode": str,
    "toolchain_base_url": str,
    "cache_only": bool,
    "config_text": str,
    "diy_config": bool,
    "diy_script": str,
    "run_dns_presets": bool,
    "dns_preset_arch": str,
    "openwrt_path": str,
    "run_build": bool,
    "run_flippy": bool,
    "run_ophub": bool,
    "upload_config": bool,
    "upload_release": bool,
    "package_mode": bool,
    "package_method": str,
    "package_board": str,
    "package_kernel": str,
    "package_auto_kernel": bool,
    "download_pattern": str,
    "openwrt_ip": str,
    "output_date": str,
    "release_tag": str,
    "release_latest": bool,
    "release_prerelease": bool,
    "replace_release_artifacts": bool,
    "remove_release_artifacts": bool,
}

MAX_MATRIX_BYTES = 256 * 1024
OPENWRT_PATH = "/builder/openwrt"


def parse_bool(value, name):
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("true", "1", "yes"):
        return True
    if text in ("false", "0", "no", ""):
        return False
    raise PlanError(f"Invalid boolean value for {name}: {value}")


def run_checked(args, error_prefix):
    try:
        result = subprocess.run(args, capture_output=True, text=True)
    except FileNotFoundError as exc:
        raise PlanError(f"{error_prefix}: {exc}") from exc
    if result.returncode != 0:
        detail = (
            result.stderr.strip()
            or result.stdout.strip()
            or f"exit {result.returncode}"
        )
        raise PlanError(f"{error_prefix}: {detail}")
    return result.stdout


def load_manifest(manifest_path):
    if not os.path.isfile(manifest_path):
        raise PlanError(f"Manifest not found: {manifest_path}")
    output = run_checked(
        ["yq", "-o", "json", manifest_path], "Failed to parse manifest"
    )
    try:
        data = json.loads(output)
    except json.JSONDecodeError as exc:
        raise PlanError(f"Invalid manifest JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise PlanError("Manifest root must be a mapping")
    return data


def resolve_device_key(manifest, branch_key, board_name):
    devices = manifest.get("devices", {})
    matrix = manifest.get("matrix", {})
    branch_devices = matrix.get(branch_key, [])
    if board_name in devices and board_name in branch_devices:
        return board_name
    for device_key in branch_devices:
        device = devices.get(device_key, {})
        if device.get("board") == board_name:
            return device_key
    if board_name in devices:
        return board_name
    raise PlanError(
        f"Board '{board_name}' not found in devices or matrix for branch '{branch_key}'"
    )


def resolve_sources(manifest, branch_key, device_key, manifest_dir):
    device = manifest.get("devices", {}).get(device_key)
    if not device:
        raise PlanError(f"Device '{device_key}' not found in manifest")
    branch = manifest.get("branches", {}).get(branch_key)
    if not branch:
        raise PlanError(f"Branch '{branch_key}' not found in manifest")
    fragments_dir = os.path.join(
        manifest_dir, manifest.get("fragments_dir", "fragments")
    )
    fragment_defs = manifest.get("fragments", {})
    sources = []
    for name in device.get("inherits", []):
        frag = fragment_defs.get(name)
        if not frag:
            raise PlanError(
                f"Fragment '{name}' referenced by device '{device_key}' not found in manifest"
            )
        frag_file = os.path.join(fragments_dir, frag["file"])
        if not os.path.isfile(frag_file):
            raise PlanError(f"Fragment file not found: {frag_file}")
        sources.append(frag_file)
    branch_config = branch.get("config")
    if isinstance(branch_config, list):
        sources.append(branch_config)

    branch_overrides = device.get("branch_overrides", {})
    if isinstance(branch_overrides, dict):
        override_lines = branch_overrides.get(branch_key, [])
        if override_lines:
            sources.append(override_lines)
    device_conf = os.path.join(manifest_dir, device["config"])
    if not os.path.isfile(device_conf):
        raise PlanError(f"Device config file not found: {device_conf}")
    sources.append(device_conf)
    return sources


def assemble_sources(sources):
    config = {}
    non_config = []

    for source in sources:
        if isinstance(source, str):
            with open(source, encoding="utf-8") as handle:
                lines = handle.read().splitlines()
        elif isinstance(source, list):
            lines = source
        else:
            continue

        for line in lines:
            if (
                line
                and not line.lstrip().startswith("#")
                and not CONFIG_LINE_RE.match(line)
            ):
                raise PlanError(f"Invalid config line: {line}")
            match = CONFIG_LINE_RE.match(line)
            if match:
                config[match.group(1)] = line
            else:
                non_config.append(line)

    return "\n".join(config.values()) + "\n" + "\n".join(non_config) + "\n"


def assemble_config(manifest_path, branch_key, board_name):
    manifest = load_manifest(manifest_path)
    manifest_dir = os.path.dirname(os.path.abspath(manifest_path))
    device_key = resolve_device_key(manifest, branch_key, board_name)
    sources = resolve_sources(manifest, branch_key, device_key, manifest_dir)
    return assemble_sources(sources)


def extract_kconfig_target(config_text, branch_entry):
    boards = []
    for line in config_text.splitlines():
        match = BOARD_RE.match(line)
        if match:
            boards.append(match.group(1))
    if len(boards) != 1:
        raise PlanError(f"Expected exactly one CONFIG_TARGET_<board>=y, found {boards}")
    board = boards[0]
    target_map = branch_entry.get("target_map") or {}
    if board not in target_map:
        raise PlanError(f"Kconfig board '{board}' is not declared in branch target_map")
    subtargets = []
    pattern = re.compile(rf"^CONFIG_TARGET_{re.escape(board)}_([A-Za-z0-9_]+)=y$")
    for line in config_text.splitlines():
        match = pattern.match(line)
        if not match:
            continue
        subtarget = match.group(1)
        if "_DEVICE_" in subtarget:
            continue
        subtargets.append(subtarget)
    unique_subtargets = sorted(set(subtargets))
    if len(unique_subtargets) != 1:
        raise PlanError(
            f"Expected exactly one subtarget for board '{board}', found {unique_subtargets}"
        )
    return board, unique_subtargets[0], str(target_map[board])


class CommitResolver:
    def __init__(self):
        self.cache = {}

    def __call__(self, repo, branch):
        key = (repo, branch)
        if key in self.cache:
            return self.cache[key]
        url = f"https://github.com/{repo}"
        ref = f"refs/heads/{branch}"
        output = run_checked(
            ["git", "ls-remote", "--heads", url, ref],
            f"Failed to resolve {repo} {ref}",
        )
        commit = ""
        for line in output.splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1] == ref:
                commit = parts[0]
                break
        if not COMMIT_RE.match(commit):
            raise PlanError(f"Unable to resolve commit for {repo} {ref}")
        self.cache[key] = commit
        return commit


def validate_manifest(manifest, manifest_dir, repo_root):
    if not isinstance(manifest.get("branches"), dict) or not manifest["branches"]:
        raise PlanError("Manifest branches section is missing or empty")
    if not isinstance(manifest.get("devices"), dict) or not manifest["devices"]:
        raise PlanError("Manifest devices section is missing or empty")
    if not isinstance(manifest.get("matrix"), dict) or not manifest["matrix"]:
        raise PlanError("Manifest matrix section is missing or empty")
    if not isinstance(manifest.get("fragments"), dict):
        raise PlanError("Manifest fragments section is missing")

    for branch_key, branch in manifest["branches"].items():
        if not isinstance(branch, dict):
            raise PlanError(f"Branch '{branch_key}' must be a mapping")
        repo = branch.get("repo")
        repo_branch = branch.get("repo_branch")
        if not isinstance(repo, str) or not REPO_RE.match(repo):
            raise PlanError(f"Branch '{branch_key}' has invalid repo: {repo}")
        if not isinstance(repo_branch, str) or not repo_branch:
            raise PlanError(f"Branch '{branch_key}' missing repo_branch")
        target_map = branch.get("target_map")
        if not isinstance(target_map, dict) or not target_map:
            raise PlanError(f"Branch '{branch_key}' missing target_map")
        for target in target_map.values():
            if not isinstance(target, str) or not target:
                raise PlanError(
                    f"Branch '{branch_key}' has invalid target value: {target}"
                )
        toolchain = branch.get("toolchain")
        if not isinstance(toolchain, dict):
            raise PlanError(f"Branch '{branch_key}' missing toolchain config")
        mode = toolchain.get("mode")
        if mode not in ("external", "cache"):
            raise PlanError(f"Branch '{branch_key}' has invalid toolchain mode: {mode}")
        base_url = toolchain.get("base_url") or ""
        if mode == "external":
            if not isinstance(base_url, str) or not re.match(r"^https?://", base_url):
                raise PlanError(
                    f"Branch '{branch_key}' external toolchain requires base_url"
                )

    depends_file = str(repo_root / "configs" / "openwrt-depends")
    if not os.path.isfile(depends_file) or os.path.getsize(depends_file) == 0:
        raise PlanError(f"Build dependency file is missing or empty: {depends_file}")

    for branch_key, device_list in manifest["matrix"].items():
        if branch_key not in manifest["branches"]:
            raise PlanError(f"Matrix branch '{branch_key}' not found in branches")
        if not isinstance(device_list, list) or not device_list:
            raise PlanError(f"Matrix for branch '{branch_key}' is empty")
        seen = set()
        aliases = {}
        for device_key in device_list:
            if device_key in seen:
                raise PlanError(
                    f"Duplicate device '{device_key}' in matrix '{branch_key}'"
                )
            seen.add(device_key)
            device = manifest["devices"].get(device_key)
            if not device:
                raise PlanError(f"Matrix device '{device_key}' not found in devices")
            config_rel = device.get("config")
            if not isinstance(config_rel, str) or not config_rel:
                raise PlanError(f"Device '{device_key}' missing config path")
            config_file = os.path.join(manifest_dir, config_rel)
            if not os.path.isfile(config_file):
                raise PlanError(f"Device config file not found: {config_file}")
            alias = device.get("board", device_key)
            if alias in aliases and aliases[alias] != device_key:
                raise PlanError(
                    f"Board alias '{alias}' is ambiguous in branch '{branch_key}': "
                    f"{aliases[alias]} and {device_key}"
                )
            aliases[alias] = device_key
            resolve_sources(manifest, branch_key, device_key, manifest_dir)

    for script in sorted((repo_root / "scripts").glob("*.sh")):
        run_checked(
            ["bash", "-n", str(script)], f"Script syntax check failed: {script}"
        )


def validate_scripts(repo_root, plans):
    required = {"common.sh", "init-settings.sh"}
    presets = {"preset-smartdns.sh", "preset-oxidns.sh"}
    for plan in plans:
        if plan["run_build"] and plan["diy_script"]:
            required.add(os.path.basename(plan["diy_script"]))
        if plan["run_dns_presets"]:
            required.update(presets)
    for name in sorted(required):
        script_path = repo_root / "scripts" / name
        if not script_path.is_file():
            raise PlanError(f"Required script not found: {script_path}")
        run_checked(
            ["bash", "-n", str(script_path)],
            f"Script syntax check failed: {script_path}",
        )


def validate_plan(plan, allowed_targets, repo_root):
    missing = [key for key in PLAN_FIELDS if key not in plan]
    if missing:
        raise PlanError(f"Plan missing fields: {missing}")
    extra = [key for key in plan if key not in PLAN_FIELDS]
    if extra:
        raise PlanError(f"Plan has unexpected fields: {extra}")
    for key, expected_type in PLAN_FIELDS.items():
        value = plan[key]
        if expected_type is bool:
            if not isinstance(value, bool):
                raise PlanError(f"Plan field '{key}' must be boolean")
        elif not isinstance(value, str):
            raise PlanError(f"Plan field '{key}' must be string")
    if not LABEL_RE.match(plan["label"]):
        raise PlanError(f"Plan label contains invalid characters: {plan['label']}")
    if not plan["source_branch"]:
        raise PlanError("Plan source_branch is empty")
    if not re.match(
        r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", plan["repo_url"]
    ):
        raise PlanError(f"Plan repo_url is invalid: {plan['repo_url']}")
    if not plan["repo_branch"]:
        raise PlanError("Plan repo_branch is empty")
    if plan["openwrt_target"] not in allowed_targets:
        raise PlanError(f"Plan openwrt_target is invalid: {plan['openwrt_target']}")
    if plan["toolchain_mode"] not in ("external", "cache"):
        raise PlanError(f"Plan toolchain_mode is invalid: {plan['toolchain_mode']}")
    if plan["toolchain_mode"] == "external" and not re.match(
        r"^https?://", plan["toolchain_base_url"]
    ):
        raise PlanError("External toolchain requires a valid base_url")
    if plan["openwrt_path"] != OPENWRT_PATH:
        raise PlanError(f"Plan openwrt_path must be {OPENWRT_PATH}")
    if not DATE_RE.match(plan["output_date"]):
        raise PlanError(f"Plan output_date is invalid: {plan['output_date']}")
    expected_ip = "10.10.10.1" if plan["openwrt_target"] == "armv8" else "10.10.11.1"
    if plan["openwrt_ip"] != expected_ip:
        raise PlanError(f"Plan openwrt_ip is invalid: {plan['openwrt_ip']}")
    if plan["package_mode"]:
        if plan["run_build"]:
            raise PlanError("Package mode plan must not run build")
        if plan["source_commit"] != "":
            raise PlanError("Package mode plan source_commit must be empty")
        if (
            plan["device_key"]
            or plan["board_alias"]
            or plan["kconfig_board"]
            or plan["kconfig_subtarget"]
        ):
            raise PlanError("Package mode plan must not carry device target fields")
        if plan["config_text"]:
            raise PlanError("Package mode plan config_text must be empty")
        if plan["package_method"] not in ("flippy", "ophub"):
            raise PlanError(f"Invalid package_method: {plan['package_method']}")
        if not plan["package_board"]:
            raise PlanError("Package mode requires package_board")
        if not plan["package_kernel"]:
            raise PlanError("Package mode requires package_kernel")
        if plan["run_flippy"] != (plan["package_method"] == "flippy"):
            raise PlanError("Package mode run_flippy mismatch")
        if plan["run_ophub"] != (plan["package_method"] == "ophub"):
            raise PlanError("Package mode run_ophub mismatch")
        if plan["upload_config"]:
            raise PlanError("Package mode plan must not upload config")
        if not plan["upload_release"]:
            raise PlanError("Package mode plan must upload release")
        expected_pattern = f"*{plan['source_branch']}*rootfs.tar.gz"
        if plan["download_pattern"] != expected_pattern:
            raise PlanError(
                f"Package mode download_pattern mismatch: {plan['download_pattern']}"
            )
        if plan["release_tag"] != "package":
            raise PlanError("Package mode release_tag must be package")
        if plan["release_latest"] or not plan["release_prerelease"]:
            raise PlanError("Package mode release flags invalid")
        if plan["replace_release_artifacts"] or not plan["remove_release_artifacts"]:
            raise PlanError("Package mode release artifact flags invalid")
        if plan["diy_config"] or plan["run_dns_presets"] or plan["diy_script"]:
            raise PlanError("Package mode plan must not run DIY")
        return
    if not plan["device_key"] or not plan["board_alias"]:
        raise PlanError("Build plan requires device_key and board_alias")
    if not plan["kconfig_board"] or not plan["kconfig_subtarget"]:
        raise PlanError("Build plan requires kconfig target fields")
    if not COMMIT_RE.match(plan["source_commit"]):
        raise PlanError(f"Build plan source_commit is invalid: {plan['source_commit']}")
    if not plan["config_text"]:
        raise PlanError("Build plan config_text is empty")
    if not plan["config_text"].endswith("\n"):
        raise PlanError("Build plan config_text must end with newline")
    if not plan["run_build"]:
        raise PlanError("Non-package plan must run build")
    if plan["diy_script"]:
        script_path = repo_root / plan["diy_script"]
        if not script_path.is_file():
            raise PlanError(f"DIY script not found: {plan['diy_script']}")
    if plan["run_dns_presets"] and not plan["dns_preset_arch"]:
        raise PlanError("run_dns_presets requires dns_preset_arch")
    if plan["release_tag"] != plan["openwrt_target"]:
        raise PlanError("Non-package release_tag must match openwrt_target")
    expected_latest = plan["openwrt_target"] == "armv8"
    if plan["release_latest"] != expected_latest:
        raise PlanError("Non-package release_latest mismatch")
    if plan["release_prerelease"] != (plan["openwrt_target"] != "armv8"):
        raise PlanError("Non-package release_prerelease mismatch")
    if not plan["replace_release_artifacts"] or plan["remove_release_artifacts"]:
        raise PlanError("Non-package release artifact flags invalid")
    if not plan["upload_config"] or not plan["upload_release"]:
        raise PlanError("Non-package upload flags invalid")
    if plan["package_method"] not in ("", "flippy", "ophub"):
        raise PlanError(f"Invalid package_method: {plan['package_method']}")
    if plan["package_method"]:
        if not plan["package_board"]:
            raise PlanError("Packaging requires package_board")
        if not plan["package_kernel"]:
            raise PlanError("Packaging requires package_kernel")
    if plan["run_flippy"] and plan["run_ophub"]:
        raise PlanError("Plan cannot run both flippy and ophub packaging")
    is_rootfs = plan["device_key"] == "rootfs" or plan["board_alias"] == "rootfs"
    if plan["run_flippy"] != (plan["package_method"] == "flippy" and is_rootfs):
        raise PlanError("Plan run_flippy mismatch")
    if plan["run_ophub"] != (plan["package_method"] == "ophub" and is_rootfs):
        raise PlanError("Plan run_ophub mismatch")


def base_branch_plan(branch_key, branch, source_commit, output_date):
    toolchain = branch["toolchain"]
    repo = branch["repo"]
    return {
        "source_branch": branch_key,
        "repo_url": f"https://github.com/{repo}",
        "repo_branch": branch["repo_branch"],
        "source_commit": source_commit,
        "toolchain_mode": toolchain["mode"],
        "toolchain_base_url": toolchain.get("base_url") or "",
        "cache_only": True,
        "openwrt_path": OPENWRT_PATH,
        "output_date": output_date,
    }


def make_device_plan(
    manifest,
    manifest_dir,
    branch_key,
    branch,
    device_key,
    commit_resolver,
    output_date,
    diy_config,
    cache_only,
    package_method,
    package_board,
    package_kernel,
    package_auto_kernel,
):
    device = manifest["devices"][device_key]
    board_alias = device.get("board", device_key)
    config_text = assemble_sources(
        resolve_sources(manifest, branch_key, device_key, manifest_dir)
    )
    kconfig_board, kconfig_subtarget, target = extract_kconfig_target(
        config_text, branch
    )
    source_commit = commit_resolver(branch["repo"], branch["repo_branch"])
    run_dns_presets = bool(diy_config) and target in ("armv8", "mediatek")
    is_rootfs = device_key == "rootfs" or board_alias == "rootfs"
    run_flippy = package_method == "flippy" and is_rootfs
    run_ophub = package_method == "ophub" and is_rootfs
    plan = base_branch_plan(branch_key, branch, source_commit, output_date)
    plan.update(
        {
            "label": f"{branch_key}-{device_key}",
            "openwrt_target": target,
            "device_key": device_key,
            "board_alias": board_alias,
            "kconfig_board": kconfig_board,
            "kconfig_subtarget": kconfig_subtarget,
            "cache_only": cache_only,
            "config_text": config_text,
            "diy_config": bool(diy_config),
            "diy_script": f"scripts/{branch_key}.sh",
            "run_dns_presets": run_dns_presets,
            "dns_preset_arch": "aarch64" if run_dns_presets else "",
            "run_build": True,
            "run_flippy": run_flippy,
            "run_ophub": run_ophub,
            "upload_config": True,
            "upload_release": True,
            "package_mode": False,
            "package_method": package_method,
            "package_board": package_board,
            "package_kernel": package_kernel,
            "package_auto_kernel": bool(package_auto_kernel),
            "download_pattern": "",
            "openwrt_ip": "10.10.10.1" if target == "armv8" else "10.10.11.1",
            "release_tag": target,
            "release_latest": target == "armv8",
            "release_prerelease": target != "armv8",
            "replace_release_artifacts": True,
            "remove_release_artifacts": False,
        }
    )
    return plan


def make_package_plan(
    manifest,
    branch_key,
    target,
    output_date,
    package_method,
    package_board,
    package_kernel,
    package_auto_kernel,
    cache_only,
):
    branch = manifest["branches"][branch_key]
    plan = base_branch_plan(branch_key, branch, "", output_date)
    plan.update(
        {
            "label": f"package-{branch_key}",
            "openwrt_target": target,
            "device_key": "",
            "board_alias": "",
            "kconfig_board": "",
            "kconfig_subtarget": "",
            "cache_only": cache_only,
            "config_text": "",
            "diy_config": False,
            "diy_script": "",
            "run_dns_presets": False,
            "dns_preset_arch": "",
            "run_build": False,
            "run_flippy": package_method == "flippy",
            "run_ophub": package_method == "ophub",
            "upload_config": False,
            "upload_release": True,
            "package_mode": True,
            "package_method": package_method,
            "package_board": package_board,
            "package_kernel": package_kernel,
            "package_auto_kernel": bool(package_auto_kernel),
            "download_pattern": f"*{branch_key}*rootfs.tar.gz",
            "openwrt_ip": "10.10.10.1" if target == "armv8" else "10.10.11.1",
            "release_tag": "package",
            "release_latest": False,
            "release_prerelease": True,
            "replace_release_artifacts": False,
            "remove_release_artifacts": True,
        }
    )
    return plan


def generate_plans(
    manifest_path,
    mode="build",
    branch_filter="all",
    board_filter="",
    target_filter="",
    diy_config=True,
    package_mode=False,
    package_method="",
    package_board="",
    package_kernel="",
    package_auto_kernel=False,
    cache_only=True,
    commit_resolver=None,
    output_date=None,
):
    if mode not in ("build", "prewarm"):
        raise PlanError(f"Invalid mode: {mode}")
    branch_filter = (branch_filter or "all").strip()
    if branch_filter == "":
        branch_filter = "all"
    board_filter = (board_filter or "").strip()
    target_filter = (target_filter or "").strip()
    package_mode = parse_bool(package_mode, "package_mode")
    package_auto_kernel = parse_bool(package_auto_kernel, "package_auto_kernel")
    diy_config = parse_bool(diy_config, "diy_config")
    cache_only = parse_bool(cache_only, "cache_only")
    manifest_path = os.path.abspath(manifest_path)
    manifest_dir = os.path.dirname(manifest_path)
    repo_root = Path(__file__).resolve().parent.parent
    manifest = load_manifest(manifest_path)
    validate_manifest(manifest, manifest_dir, repo_root)
    allowed_targets = sorted(
        {
            target
            for branch in manifest["branches"].values()
            for target in branch.get("target_map", {}).values()
        }
    )
    if branch_filter != "all" and branch_filter not in manifest["branches"]:
        raise PlanError(f"Unknown source branch: {branch_filter}")
    if mode == "prewarm" and package_mode:
        raise PlanError("Prewarm mode does not support package_mode")
    if mode == "prewarm":
        if target_filter:
            raise PlanError("Prewarm mode does not support target_filter")
        if board_filter:
            raise PlanError("Prewarm mode does not support board_filter")
    if package_mode:
        if branch_filter == "all":
            raise PlanError("Package mode requires a specific source branch")
        if not target_filter:
            raise PlanError("Package mode requires target_filter")
        if target_filter not in allowed_targets:
            raise PlanError(f"Invalid target_filter: {target_filter}")
        branch_targets = set(
            manifest["branches"][branch_filter].get("target_map", {}).values()
        )
        if target_filter not in branch_targets:
            raise PlanError(
                f"Branch '{branch_filter}' does not support target '{target_filter}'"
            )
        if package_method not in ("flippy", "ophub"):
            raise PlanError(f"Invalid package_method: {package_method}")
        if not package_board:
            raise PlanError("Package mode requires package_board")
        if not package_kernel:
            raise PlanError("Package mode requires package_kernel")
        if not output_date:
            output_date = datetime.now(timezone(timedelta(hours=8))).strftime(
                "%m.%d.%H%M"
            )
        plan = make_package_plan(
            manifest,
            branch_filter,
            target_filter,
            output_date,
            package_method,
            package_board,
            package_kernel,
            package_auto_kernel,
            cache_only,
        )
        validate_plan(plan, allowed_targets, repo_root)
        validate_scripts(repo_root, [plan])
        return [plan]

    if commit_resolver is None:
        commit_resolver = CommitResolver()
    if not output_date:
        output_date = datetime.now(timezone(timedelta(hours=8))).strftime("%m.%d.%H%M")

    selected_branches = (
        [branch_filter]
        if branch_filter != "all"
        else [b for b in manifest["matrix"] if b in manifest["branches"]]
    )
    if branch_filter != "all" and branch_filter not in manifest["matrix"]:
        raise PlanError(f"Branch '{branch_filter}' has no matrix entries")
    if board_filter and branch_filter == "all":
        raise PlanError("board_filter requires a specific branch_filter")

    plans = []
    for branch_key in selected_branches:
        branch = manifest["branches"][branch_key]
        if branch_key not in manifest["matrix"]:
            raise PlanError(f"Branch '{branch_key}' has no matrix entries")
        matched_board = False
        for device_key in manifest["matrix"][branch_key]:
            device = manifest["devices"][device_key]
            board_alias = device.get("board", device_key)
            if board_filter and board_filter not in (device_key, board_alias):
                continue
            if board_filter:
                matched_board = True
            plan = make_device_plan(
                manifest,
                manifest_dir,
                branch_key,
                branch,
                device_key,
                commit_resolver,
                output_date,
                diy_config,
                cache_only,
                package_method,
                package_board,
                package_kernel,
                package_auto_kernel,
            )
            if target_filter and plan["openwrt_target"] != target_filter:
                if board_filter:
                    raise PlanError(
                        f"Device '{device_key}' target '{plan['openwrt_target']}' "
                        f"does not match target_filter '{target_filter}'"
                    )
                continue
            validate_plan(plan, allowed_targets, repo_root)
            plans.append(plan)
        if board_filter and not matched_board:
            raise PlanError(
                f"Board '{board_filter}' not found in branch '{branch_key}' matrix"
            )
    if not plans:
        raise PlanError("No build plans matched filters")

    validate_scripts(repo_root, plans)

    if mode == "prewarm":
        grouped = {}
        for plan in plans:
            group_key = (
                plan["source_branch"],
                plan["kconfig_board"],
                plan["kconfig_subtarget"],
            )
            grouped.setdefault(group_key, plan)
        prewarm_plans = []
        for group_key in sorted(grouped):
            plan = dict(grouped[group_key])
            plan["label"] = (
                f"prewarm-{plan['source_branch']}-{plan['kconfig_board']}-"
                f"{plan['kconfig_subtarget']}"
            )
            plan["diy_config"] = True
            plan["run_dns_presets"] = plan["openwrt_target"] in ("armv8", "mediatek")
            plan["dns_preset_arch"] = "aarch64" if plan["run_dns_presets"] else ""
            plan["cache_only"] = False
            validate_plan(plan, allowed_targets, repo_root)
            prewarm_plans.append(plan)
        validate_scripts(repo_root, prewarm_plans)
        plans = prewarm_plans

    return plans


def build_matrix(plans):
    entries = []
    for plan in plans:
        plan_json = json.dumps(plan, separators=(",", ":"), ensure_ascii=False)
        entries.append({"label": plan["label"], "plan": plan_json})
    matrix = {"include": entries}
    serialized = json.dumps(matrix, separators=(",", ":"), ensure_ascii=False)
    if len(serialized.encode("utf-8")) > MAX_MATRIX_BYTES:
        raise PlanError(
            f"Matrix size {len(serialized.encode('utf-8'))} exceeds {MAX_MATRIX_BYTES} bytes"
        )
    return matrix


def render_summary(plans, mode):
    if plans and all(plan["package_mode"] for plan in plans):
        lines = [
            f"### Package plan ({len(plans)})",
            "",
            "| Plan | Target | Method | Board | Kernel |",
            "|---|---|---|---|---|",
        ]
        for plan in plans:
            kernel_kind = "auto" if plan["package_auto_kernel"] else "fixed"
            lines.append(
                f"| {plan['label']} | {plan['openwrt_target']} | {plan['package_method']} | "
                f"{plan['package_board']} | {plan['package_kernel']} ({kernel_kind}) |"
            )
        lines.append("")
        return "\n".join(lines)

    title = "Prewarm plan" if mode == "prewarm" else "Build plan"
    lines = [
        f"### {title} ({len(plans)})",
        "",
        "| Plan | Subtarget | Toolchain | Commit |",
        "|---|---|---|---|",
    ]
    for plan in plans:
        subtarget = (
            f"{plan['kconfig_board']}/{plan['kconfig_subtarget']}"
            if plan["kconfig_board"]
            else "-"
        )
        toolchain = "cache" if mode == "prewarm" else plan["toolchain_mode"]
        commit = plan["source_commit"][:12] if plan["source_commit"] else "-"
        lines.append(f"| {plan['label']} | {subtarget} | {toolchain} | {commit} |")
    packaging_plans = [
        plan for plan in plans if plan["run_flippy"] or plan["run_ophub"]
    ]
    if packaging_plans:
        lines.extend(["", "Packaging:"])
        for plan in packaging_plans:
            kernel_kind = "auto" if plan["package_auto_kernel"] else "fixed"
            lines.append(
                f"- `{plan['label']}`: {plan['package_method']} on `{plan['package_board']}`, "
                f"kernel `{plan['package_kernel']}` ({kernel_kind})"
            )
    lines.append("")
    return "\n".join(lines)


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Generate validated build plans")
    parser.add_argument("--manifest", default="configs/manifest.yaml")
    parser.add_argument("--mode", default="build", choices=["build", "prewarm"])
    parser.add_argument("--branch-filter", default="all")
    parser.add_argument("--board-filter", default="")
    parser.add_argument("--target-filter", default="")
    parser.add_argument("--diy-config", default="true")
    parser.add_argument("--package-mode", default="false")
    parser.add_argument("--package-method", default="")
    parser.add_argument("--package-board", default="")
    parser.add_argument("--package-kernel", default="")
    parser.add_argument("--package-auto-kernel", default="false")
    parser.add_argument("--cache-only", default="true")
    parser.add_argument("--matrix-out", default="")
    parser.add_argument("--summary-out", default="")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv if argv is not None else sys.argv[1:])
    try:
        plans = generate_plans(
            manifest_path=args.manifest,
            mode=args.mode,
            branch_filter=args.branch_filter,
            board_filter=args.board_filter,
            target_filter=args.target_filter,
            diy_config=args.diy_config,
            package_mode=args.package_mode,
            package_method=args.package_method,
            package_board=args.package_board,
            package_kernel=args.package_kernel,
            package_auto_kernel=args.package_auto_kernel,
            cache_only=args.cache_only,
        )
        matrix = build_matrix(plans)
        serialized = json.dumps(matrix, separators=(",", ":"), ensure_ascii=False)
        if args.matrix_out:
            with open(args.matrix_out, "w", encoding="utf-8") as handle:
                handle.write(serialized)
        else:
            print(serialized)
        if args.summary_out:
            with open(args.summary_out, "w", encoding="utf-8") as handle:
                handle.write(render_summary(plans, args.mode))
    except PlanError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
