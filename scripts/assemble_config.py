#!/usr/bin/env python3
"""Assemble a merged OpenWrt .config from fragments and device config.
Usage: assemble_config.py <manifest> <branch> <device> [output_file]
"""

import sys

from build_plan import PlanError, assemble_config


def main():
    if len(sys.argv) < 4:
        print(
            f"Usage: {sys.argv[0]} <manifest.yaml> <branch> <device> [output_file]",
            file=sys.stderr,
        )
        sys.exit(1)
    manifest_path = sys.argv[1]
    branch = sys.argv[2]
    device = sys.argv[3]
    output_file = sys.argv[4] if len(sys.argv) > 4 else None
    try:
        config_content = assemble_config(manifest_path, branch, device)
    except PlanError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
    if output_file:
        with open(output_file, "w", encoding="utf-8") as handle:
            handle.write(config_content)
    else:
        sys.stdout.write(config_content)


if __name__ == "__main__":
    main()
