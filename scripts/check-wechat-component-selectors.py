#!/usr/bin/env python3
"""微信自定义组件 WXSS 不允许的选择器检查。

微信规定自定义组件的 wxss 里不能用标签名、ID、属性选择器，用了**整条规则会被丢弃**
（不报错、不生效），H5 端却完全正常——所以这类问题只能在真机/开发者工具的控制台里看到。
典型症状：按钮在小程序里不撑满、disabled 态没有灰底。

用法：python scripts/check-wechat-component-selectors.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# 页面 wxss 允许标签选择器，只有自定义组件不允许。
# 基础共享组件硬门禁（它们被所有页面复用，出问题面最大）；
# 业务组件只报告不拦：存量较多，且开发者工具当前并未对它们报警。
STRICT_ROOT = ROOT / "frontend" / "src" / "components" / "base"
REPORT_ROOT = ROOT / "frontend" / "src" / "components"

TAG_NAMES = (
    "button|view|text|input|image|scroll-view|picker|form|label|navigator|"
    "swiper|swiper-item|checkbox|radio|switch|slider|textarea|canvas|video"
)

# 属性选择器、ID 选择器、:deep(标签)、选择器里的裸标签名
PATTERNS = (
    (re.compile(r"\[[a-zA-Z_-][^\]]*\]"), "属性选择器"),
    (re.compile(r"#[a-zA-Z_][\w-]*"), "ID 选择器"),
    (re.compile(rf"::?v-deep\(\s*(?:{TAG_NAMES})\b"), ":deep(标签)"),
    (re.compile(rf":deep\(\s*(?:{TAG_NAMES})\b"), ":deep(标签)"),
    (re.compile(rf"(?:^|[\s,>+~])(?:{TAG_NAMES})\s*(?:[,{{:.\[]|$)"), "标签选择器"),
)


def strip_comments(css: str) -> str:
    return re.sub(r"/\*[\s\S]*?\*/", "", css)


def selector_text(css: str) -> str:
    """只取每条规则的选择器部分，丢掉声明体。"""
    parts = []
    for block in re.findall(r"([^{}]+)\{", css):
        parts.append(block)
    return "\n".join(parts)


def scan(root: Path) -> list[str]:
    findings: list[str] = []
    for path in sorted(root.rglob("*.vue")):
        source = path.read_text(encoding="utf-8")
        for style in re.findall(r"<style[^>]*>([\s\S]*?)</style>", source):
            selectors = selector_text(strip_comments(style))
            for line in selectors.splitlines():
                for pattern, label in PATTERNS:
                    if pattern.search(line):
                        findings.append(
                            f"{path.relative_to(ROOT).as_posix()}: {label} → {line.strip()}"
                        )
                        break
    return findings


def main() -> int:
    strict = scan(STRICT_ROOT)
    others = [
        item
        for item in scan(REPORT_ROOT)
        if not item.startswith(STRICT_ROOT.relative_to(ROOT).as_posix())
    ]

    if others:
        print(f"NOTE 业务组件里还有 {len(others)} 处同类选择器（不拦，建议逐步清理）：")
        for item in others[:10]:
            print(f"  {item}")
        if len(others) > 10:
            print(f"  …其余 {len(others) - 10} 处")

    if strict:
        print("FAIL 基础共享组件的 WXSS 用了微信会丢弃的选择器：")
        for item in strict:
            print(f"  {item}")
        print("  改成类选择器（例如用状态类代替 [disabled]）后重试。")
        return 1

    print("PASS 基础共享组件 WXSS 选择器符合微信限制")
    return 0


if __name__ == "__main__":
    sys.exit(main())
