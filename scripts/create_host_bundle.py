#!/usr/bin/env python3

from __future__ import annotations

from create_linux_host_bundle import build_linux_host_bundle


def main() -> int:
    archive_path = build_linux_host_bundle()
    print(archive_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
