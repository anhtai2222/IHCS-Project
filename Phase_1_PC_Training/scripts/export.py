"""CLI: package trained models into a versioned Raspberry Pi artifact bundle."""

import argparse
import json
import sys


def main():
    parser = argparse.ArgumentParser(description="IHCS artifact export for Raspberry Pi")
    parser.add_argument(
        "--config",
        default="Phase_1_PC_Training/configs/export_raspi.yaml",
        help="Export config YAML",
    )
    parser.add_argument("--root", default=".", help="Project root directory")
    args = parser.parse_args()

    from Phase_1_PC_Training.export.package_for_raspi import package_for_raspi
    print(f"Packaging artifact (config={args.config}, root={args.root})...")
    result = package_for_raspi(args.config, args.root)

    print(json.dumps({k: v for k, v in result.items() if k != "checksums"}, indent=2))
    print(f"\nRelease: {result['release_path']}")
    if result["missing_files"]:
        print(f"WARNING: {len(result['missing_files'])} missing file(s) — models may not be trained yet")
        sys.exit(1)


if __name__ == "__main__":
    main()
