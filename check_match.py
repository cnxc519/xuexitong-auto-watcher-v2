"""Check existing templates against the explicitly selected MuMu screen."""
from pathlib import Path
import argparse
import sys
import cv2
from adb_runtime import prepare_device, load_image


def check_match(screen, template_path):
    template = load_image(template_path)
    if template is None:
        print(f"无法读取模板：{template_path.name}")
        return
    h, w = template.shape[:2]
    if h > screen.shape[0] or w > screen.shape[1]:
        print(f"{template_path.name}：模板大于截图，请重新制作模板")
        return
    result = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
    _, score, _, pos = cv2.minMaxLoc(result)
    print(f"{template_path.name:20s} 匹配度: {score:.4f}  位置: ({pos[0]+w//2}, {pos[1]+h//2})")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-pause", action="store_true")
    args = parser.parse_args()
    code = 0
    try:
        screen = prepare_device(print).screenshot()
        print(f"截图尺寸：{screen.shape[1]}x{screen.shape[0]}")
        for path in sorted(Path(__file__).parent.glob("*.png")):
            if path.name != "screenshot.png":
                check_match(screen, path)
    except Exception as exc:
        print(f"检查失败：{exc}", file=sys.stderr)
        code = 1
    if not args.no_pause:
        input("按回车退出…")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
