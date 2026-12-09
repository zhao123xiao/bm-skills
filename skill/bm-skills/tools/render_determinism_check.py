#!/usr/bin/env python3
"""D0 确定性门：逐像素比对两次同条件渲染的同一帧。

用法：
    py -3.12 tools/render_determinism_check.py a.png b.png
    py -3.12 tools/render_determinism_check.py a1.png b1.png a2.png b2.png ...
    py -3.12 tools/render_determinism_check.py a.png b.png --max-diff 1

退出码：
    0  全部比对在容差内（D0 pass）
    1  存在超出容差的帧（D0 fail）
    2  输入/环境错误（D0 not_run，不等于 pass）

边界：
    * 只比较"内容是否可复现"，不判断画面是否正确、构图是否合格。
    * 尺寸不同直接判 not_run：尺寸不同意味着两次运行的条件不同，比对没有意义。
    * 只依赖 Pillow，不引入 numpy。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    from PIL import Image, ImageChops
except ImportError:  # pragma: no cover - 环境缺失时给出明确指令
    print("ERROR: 需要 Pillow（pip install \"Pillow>=10\"）", file=sys.stderr)
    raise SystemExit(2)


DEFAULT_MAX_DIFF = 0


def compare(left: Path, right: Path) -> dict:
    """返回单对比对结果。异常以 ValueError 抛出，调用方转成 exit 2。"""
    if not left.is_file():
        raise ValueError(f"文件不存在：{left}")
    if not right.is_file():
        raise ValueError(f"文件不存在：{right}")

    with Image.open(left) as a_raw, Image.open(right) as b_raw:
        a = a_raw.convert("RGBA")
        b = b_raw.convert("RGBA")

        if a.size != b.size:
            raise ValueError(
                f"尺寸不一致：{left.name} {a.size[0]}x{a.size[1]} vs "
                f"{right.name} {b.size[0]}x{b.size[1]}；两次运行条件不同，比对无效"
            )

        diff = ImageChops.difference(a, b)
        per_band = diff.getextrema()  # ((rmin,rmax),(gmin,gmax),(bmin,bmax),(amin,amax))
        max_diff = max(band[1] for band in per_band)

        changed = 0
        if max_diff > 0:
            # 逐通道二值化后取并集：只有蓝通道差 1 时，转灰度会被舍入成 0，必须按通道 OR。
            mask = None
            for band in diff.split():
                binary = band.point(lambda v: 255 if v else 0)
                mask = binary if mask is None else ImageChops.lighter(mask, binary)
            histogram = mask.histogram()
            changed = sum(histogram[1:])

        total = a.size[0] * a.size[1]

    return {
        "left": str(left),
        "right": str(right),
        "width": a.size[0],
        "height": a.size[1],
        "max_diff": max_diff,
        "changed_pixels": changed,
        "changed_ratio": (changed / total) if total else 0.0,
        "per_band_max": {name: band[1] for name, band in zip(("r", "g", "b", "a"), per_band)},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="D0 确定性门：逐像素比对同一帧的两次渲染")
    parser.add_argument("images", nargs="+", type=Path, help="成对的图片路径：a1 b1 [a2 b2 ...]")
    parser.add_argument(
        "--max-diff",
        type=int,
        default=DEFAULT_MAX_DIFF,
        help="允许的单通道最大差值（默认 0；仅硬件路径差异可作为放宽理由，且不得超过 1）",
    )
    parser.add_argument(
        "--allow-relaxed",
        action="store_true",
        help="显式确认已为 --max-diff > 0 记录了理由；缺少本开关时 max-diff 必须为 0",
    )
    args = parser.parse_args(argv)

    if len(args.images) % 2 != 0:
        print("ERROR: 图片数量必须为偶数（成对给出）", file=sys.stderr)
        return 2
    if args.max_diff < 0:
        print("ERROR: --max-diff 不能为负", file=sys.stderr)
        return 2
    if args.max_diff > 0 and not args.allow_relaxed:
        print(
            "ERROR: --max-diff > 0 需要同时给出 --allow-relaxed，"
            "并在报告的 max_diff_allowed 与理由中留痕",
            file=sys.stderr,
        )
        return 2
    if args.max_diff > 1:
        print("ERROR: --max-diff 不得超过 1（超过即视为条件不同，应重跑而不是放宽）", file=sys.stderr)
        return 2

    pairs = [(args.images[i], args.images[i + 1]) for i in range(0, len(args.images), 2)]

    results: list[dict] = []
    for left, right in pairs:
        try:
            results.append(compare(left, right))
        except ValueError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

    failures = 0
    for item in results:
        state = "pass" if item["max_diff"] <= args.max_diff else "fail"
        if state == "fail":
            failures += 1
        print(
            "D0 {state} {pair} {w}x{h} max_diff={md} per_band={pb} "
            "changed={cp} ({cr:.4%})".format(
                state=state,
                pair=Path(item["left"]).name + " vs " + Path(item["right"]).name,
                w=item["width"],
                h=item["height"],
                md=item["max_diff"],
                pb=",".join(f"{k}:{v}" for k, v in item["per_band_max"].items()),
                cp=item["changed_pixels"],
                cr=item["changed_ratio"],
            )
        )

    print(
        f"D0 SUMMARY pairs={len(results)} pass={len(results) - failures} "
        f"fail={failures} max_diff_allowed={args.max_diff}"
    )
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())