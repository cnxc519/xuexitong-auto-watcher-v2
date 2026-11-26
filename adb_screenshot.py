"""Capture the selected MuMu screen without temporary files or stale output."""
from pathlib import Path
import argparse
import sys
from adb_runtime import prepare_device


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("screenshot.png"))
    parser.add_argument("--no-pause", action="store_true")
    args = parser.parse_args()
    code = 0
    try:
        client = prepare_device(print)
        data = client.screenshot_png()
        args.output.write_bytes(data)
        print(f"截图已保存：{args.output.resolve()}")
    except Exception as exc:
        print(f"截图失败：{exc}", file=sys.stderr)
        code = 1
    if not args.no_pause:
        input("按回车退出…")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
