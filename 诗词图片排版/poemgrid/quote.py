"""小红书瀑布流大字金句封面图生成模块（v2.17）。

规范要点：
- 触发逻辑：优先读取配置中的 `quote`（字符串或列表）；未指定时自动提取正文中 `[...]` 标黄金句。
- 画布与底图：1440×1920，统一纯正朱红 `#900202`；v2.14 起默认关闭右上角固定角标（与正文图共用同套宋画白描底图 `plugins.baimiao`）。
- 排版规则：无署名、保留标点；单行字符串自动按分句标点（，；。？！）拆行；
  基准字号严格锁死 `144.0 px`、行距 `1.5` 倍（`216.0 px`），仅在最宽行超出安全宽 `1120.0 px` 时等比微缩。
- 水平对齐（v2.16）：沿用网格排混合边界（行首汉字取字格左缘/标点取墨迹，行尾标点统一按标准句号折算）；
  两行等长且单行字符数 `<= 6`（如五言/四言+标点）时，自动上行左移 0.5 格、下行右移 0.5 格（相对错开 1.0 格 = 144 px）；
  其余等长行统一左缘列对齐，不等长行每行各自居中；整块排好后按最左至最右墨迹在 720.00 px 绝对居中。
- 纵向重心（v2.16）：在 `1920 px` 整幅画布内以几何居中为基准默认光学上提 `1/3 U`（`40.00 px`，`y_top = (1920 - total_h) / 2 - 40.0`），兼顾小红书封面黄金视区；复用白描底图时默认比正文低 10%（`baimiao_opacity_scale = 0.90`），既避免封面配画发灰，又不抢 `144 px` 大字焦点。
"""

import re

from . import layout as L
from . import plugins as P
from . import template as T

QUOTE = {
    "font_size_px": 144.0,     # 1/10 画布宽；全系列锁死 144 px（五言/七言字号绝对一致）
    "line_height": 1.5,        # 与正文 1.5 倍行距同源（144 × 1.5 = 216 px）
    "max_width_px": 1120.0,    # 左右至少各留 160 px 呼吸余白
    "color": T.WHITE,
    "default_ornament": None,  # v2.14：封存右上角固定角标，默认关闭（与正文共用宋画白描底图）
    "stagger_max_chars": 6,    # v2.14：两行等长且单行字符数 <= 6（如五言+标点）自动错开 1.0 格
    "stagger_cells": 1.0,
    "baimiao_opacity_scale": 0.90,  # v2.16：大字封面复用正文白描底图时默认比正文低 10%（兼顾清透度与大字焦点）
    "optical_lift_px": 40.0,        # v2.16：大字封面默认光学上提 1/3 U（40.00 px）
}

# 按中文停顿标点拆分为带尾标点的分句
_SPLIT_CLAUSE = re.compile(r"[^，；。？！]+[，；。？！]?")


def _split_text_to_lines(text):
    """将单段金句按分句标点拆成多行（保留各句末尾标点）。"""
    s = (text or "").strip()
    if not s:
        return []
    if "\n" in s:
        return [ln.strip() for ln in s.splitlines() if ln.strip()]
    parts = [m.group(0).strip() for m in _SPLIT_CLAUSE.finditer(s) if m.group(0).strip()]
    return parts or [s]


def resolve_quote_lines(cfg, lay):
    """解析金句分行列表，返回 (lines, source_desc)。若无金句返回 ([], '')。"""
    raw_q = cfg.get("quote")
    if raw_q:
        if isinstance(raw_q, list):
            lines = [str(x).strip() for x in raw_q if str(x).strip()]
        else:
            lines = _split_text_to_lines(str(raw_q))
        if lines:
            return lines, "按配置中的 quote 字段"

    yellows = lay.get("yellows") or []
    extracted = []
    for idx, ys in enumerate(yellows):
        if not ys:
            continue
        glyphs = lay["body"][idx]["glyphs"]
        seg = "".join(glyphs[k]["ch"] for k in sorted(ys)).strip()
        if seg:
            extracted.extend(_split_text_to_lines(seg))
    if extracted:
        return extracted, "自动提取正文 [...] 标黄金句"
    return [], ""


def build_quote(cfg, lay, font):
    """构建金句封面图布局；若无有效金句则返回 None。"""
    lines, source = resolve_quote_lines(cfg, lay)
    if not lines:
        return None

    # 1. 确定字号：默认 144 px，若任一行有效宽超出 max_width_px 则等比微缩
    q_size = float(QUOTE["font_size_px"])
    max_w = float(QUOTE["max_width_px"])
    raw_bnds = [L.edges(font, t, q_size, axis=True) for t in lines]
    max_span = max(b[1] - b[0] for b in raw_bnds)
    if max_span > max_w and max_span > 0:
        q_size = q_size * (max_w / max_span)
        raw_bnds = [L.edges(font, t, q_size, axis=True) for t in lines]

    # 2. 纵向定位（v2.16）：几何居中后默认光学上提 1/3 U（40.00 px）
    q_lh = float(QUOTE["line_height"])
    line_h = q_size * q_lh
    total_h = len(lines) * line_h
    optical_lift = float(cfg.get("quote_optical_lift_px", QUOTE["optical_lift_px"]))
    y_top = (T.OUT_H - total_h) / 2.0 - optical_lift
    top_to_base = line_h / 2.0 + font.beta * q_size
    baselines = [y_top + i * line_h + top_to_base for i in range(len(lines))]

    # 3. 水平对齐（v2.16）：两行等长且单行字符数 <= 6 时自动错开 1.0 格；其余等长行统一左缘，不等长行各自居中
    cx = T.OUT_W / 2.0
    same_len = len({len(t) for t in lines}) == 1
    stagger_opt = cfg.get("quote_stagger", "auto")
    use_stagger = (
        len(lines) == 2
        and same_len
        and (
            stagger_opt is True
            or (stagger_opt == "auto" and len(lines[0]) <= int(QUOTE["stagger_max_chars"]))
        )
    )
    if use_stagger:
        common_l = min(b[0] for b in raw_bnds)
        common_r = max(b[1] for b in raw_bnds)
        base_x = cx - (common_l + common_r) / 2.0
        half_shift = float(QUOTE["stagger_cells"]) * q_size / 2.0
        starts = [base_x - half_shift, base_x + half_shift]
        align_mode = "stagger_1cell"
    elif same_len:
        common_l = min(b[0] for b in raw_bnds)
        common_r = max(b[1] for b in raw_bnds)
        starts = [cx - (common_l + common_r) / 2.0] * len(lines)
        align_mode = "equal_col"
    else:
        starts = [cx - (b[0] + b[1]) / 2.0 for b in raw_bnds]
        align_mode = "per_line"

    q_color = lay["tpl"].get("text_color", QUOTE["color"]) if lay.get("style") == "woodblock" else QUOTE["color"]
    els = [
        L.place(font, t, q_size, starts[i], baselines[i], axis=True, color=q_color, role=f"金句第{i + 1}行")
        for i, t in enumerate(lines)
    ]
    # v2.13/v2.14：大字金句封面网格排好后，整块按最左至最右墨迹在画布中线 720 绝对居中
    q_inks = [g["ink"] for el in els for g in el["glyphs"] if g["ink"]]
    if q_inks:
        q_dx = cx - (min(ik[0] for ik in q_inks) + max(ik[2] for ik in q_inks)) / 2.0
        starts = [s + q_dx for s in starts]
        for el in els:
            el["x_left"] += q_dx
            for g in el["glyphs"]:
                g["x"] += q_dx
                g["cell"] = (g["cell"][0] + q_dx, g["cell"][1] + q_dx)
                if g["ink"]:
                    g["ink"] = (g["ink"][0] + q_dx, g["ink"][1], g["ink"][2] + q_dx, g["ink"][3])

    # 4. 右上角角标（v2.14 默认关闭；仅在配置显式开启 ornament 时启用）
    pcfg = cfg.get("plugins", {})
    orn_opt = pcfg.get("ornament", cfg.get("ornament", QUOTE["default_ornament"]))
    orn = lay.get("ornament") if lay.get("ornament") is not None else P.build_ornament(orn_opt, lay["x0"])

    return dict(
        bg=lay["bg"],
        source=source,
        lines=lines,
        size=q_size,
        line_height=q_lh,
        baselines=baselines,
        starts=starts,
        align_mode=align_mode,
        elements=els,
        ornament=orn,
    )


def to_quote_svg(qlay, font):
    """将金句封面布局渲染为纯路径 SVG。"""
    W, H = T.OUT_W, T.OUT_H
    p = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        f'<rect width="{W}" height="{H}" fill="{qlay["bg"]}"/>',
    ]
    orn = qlay.get("ornament")
    if orn:
        p.append(f'<g opacity="{orn["opacity"]:.4f}">')
        p.append(f'<path d="{orn["frame_d"]}" fill="none" stroke="{orn["color"]}" stroke-width="{orn["frame_width_px"]:.2f}"/>')
        for sd, sw in orn["strokes"]:
            p.append(f'<path d="{sd}" fill="none" stroke="{orn["color"]}" stroke-width="{sw:.2f}" stroke-linecap="round"/>')
        for fd in orn["fills"]:
            p.append(f'<path d="{fd}" fill="{orn["color"]}"/>')
        p.append("</g>")

    for el in qlay["elements"]:
        k = el["size"] / font.upm
        p.append(f'<g fill="{el["color"]}">')
        for g in el["glyphs"]:
            if g["ink"] is None:
                continue
            d = font.glyph(g["ch"])["path"]
            fill_attr = f' fill="{g["color"]}"' if g.get("color") and g["color"] != el["color"] else ""
            p.append(f'<path{fill_attr} transform="translate({g["x"]:.4f} {g["y"]:.4f}) scale({k:.8f} {-k:.8f})" d="{d}"/>')
        p.append("</g>")
    p.append("</svg>")
    return "\n".join(p)
