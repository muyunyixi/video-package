"""东方素纸纸雕排版引擎（v3.0 默认主引擎）。

核心规范（1440×1920 输出图）：
- 默认主风格：v3.0 起省略 `style` 即默认启用「东方素纸纸雕」（原 `#900202` 经典红底通过 `style = "classic"` / `"red"` / `"红底"` 显式选用）。
- 标准纸底：清润暖宣白 `#F4EFE6`；v3.0 内置「多策略复合背景清洗与自动回调引擎」（`paper_lock = "auto"` 默认开启）：
  同步产出 A（边缘感知柔边漫水进色差暗袋）/ B（保守外缘漫水）/ C（全局仿射纸色校准，零抠图）/ H（高彩度区用 A + 素白浮雕区回退 C 的空间混合）四路候选，
  自动测算文字区纯净度（`text_p99_delta`）、暗袋纯净度（`pocket_p95_delta`）与实体边缘损伤率（`edge_loss`），
  在满足 `edge_loss <= 0.08` 与 `text_p99_delta <= 4.0` 的前提下按 `H -> A -> B -> C` 优先级自动择优，若伤及边缘则自动回调降级。
  亦支持手动指定 `"hybrid"` / `"edge_aware"` / `"clean"` / `"calibrate"` / `"grain"` / `"solid"` / `"off"`，并可通过 `make_poem.py --qa-debug` 导出 2×2 对照图与 8× 差异热力图。
- 图文分区（双架构 2D 红线）：
  1) 居中式（`center` / `block` / `flow`）：上方 60%（0~1152 px，中心 576.0 px）纯净纸面 + 下方 40% 基准 / ≤ 45%（y ≥ 1056 px）满出血艺术画面（无白边），距正文末行留白 ≥ 100 px；
  2) 左上盒左对齐（`left`）：文字锁左上安全盒（`x = 172 px`，`≤ 12` 格，右红线 `x <= 836 px`），插画自由使用「底部 ≤ 45% + 右侧 ≤ 35%（`x >= 936 px`）」L 型空间。
- 舒朗书卷字号与字距：
  主标题 `72.0 px`（字距 `+8.0 px`）、副标题 `40.0 px`（字距 `+3.0 px`）、正文 `52.0 px`（字距 `+4.0 px`，56.0 px 等步进走格）；
  行距 `1U = 91.0 px`（1.75×），上下阕空行 `0.5U = 45.5 px`（基线差 `1.5U = 136.5 px`），标题至正文首行 `1.7U = 154.7 px`。
- 严格三色体系：正文/主标题暖炭墨 `#26211D`、副标题暖褐 `#685D52`、竖线与重点高亮统一印泥朱砂红 `#A62C2B`（不输出署名）。
- 主副标题逻辑：去装饰横线、去书签底条；常规单行上限 `<= 9 字`（`flow` 模式放宽至 `<= 13 字`，超长自动回退居中第二行）；
  朱砂小竖线固定宽 `3.5 px` × 高 `32.0 px`，左右按真实墨迹对称各 `24.0 px`，相对主标题中轴微下沉 `4.5 px`。
- 水平排版：支持 `auto` / `center` / `block` / `left` / `flow`（长调与乐府流式左对齐段排：锁死 `19` 格版心宽 ~`1060 px`、左右留白各 ~`190 px`，启用行尾标点悬挂避头）。
- 大字封面：复用 `quote.py`（1920 px 居中 + 上提 40 px + 144 px 锁死字号，纯暖宣白 `#F4EFE6` 底 + `#26211D` 炭墨字；小红书发图建议直接用插画正文首图并传 `--no-quote`）。
"""

from collections import deque
import json
import os
import re
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import layout as L
from . import template as T

WOODBLOCK = {
    "name": "东方素纸纸雕",
    "bg": "#F4EFE6",
    "text_color": "#26211D",
    "sub_color": "#685D52",
    "accent_color": "#A62C2B",
    "top_zone_ratio": 0.60,         # 上方 60% 纯色纸面基准（0 ~ 1152 px，中心 576.0 px）
    "art_hard_limit_ratio": 0.45,   # 实景主体最高点硬红线 <= 45%（y >= 1056 px）
    "safe_check_top_px": 80,        # 自动红线体检上界
    "safe_check_bottom_px": 1056,   # 自动红线体检下界（45% 硬红线）
    "paper_lock": "auto",           # v3.0 默认复合清洗与自动回调："auto" | "hybrid" | "edge_aware" | "clean" | "calibrate" | "grain" | "solid" | "off"
    "paper_lock_edge_loss_limit": 0.08,  # 复合清洗边缘损伤率硬红线（超限自动回调降级）
    "paper_lock_feather_end_px": 1344,   # 传统 grain/solid 模式纵向羽化止点
    "paper_min_text_gap_px": 100.0, # 正文末行墨迹下缘与画作顶缘的最低呼吸留白
    "title_px": 72.0,
    "sub_px": 40.0,
    "body_px": 52.0,
    "title_tracking_px": 8.0,       # 主标题字距
    "sub_tracking_px": 3.0,         # 副标题字距（紧凑贴合主标题）
    "body_tracking_px": 4.0,        # 正文字距（52+4=56 px 等步进走格）
    "line_height": 1.75,            # 1U = 52.0 × 1.75 = 91.0 px（精确整数）
    "empty_line_ratio": 0.5,        # 上下阕空行 0.5U = 45.5 px（上下阕基线差 1.5U = 136.5 px）
    "title_to_body_u": 1.7,         # 标题基线 -> 正文首行基线 = 1.7U = 154.7 px
    "inline_max_chars": 9,          # <= 9 字单行，> 9 字自动回退居中第二行
    "flow_inline_max_chars": 13,    # flow 19 格宽版心单行副标题放宽至 <= 13 字
    "bar_width_px": 3.5,
    "bar_height_px": 32.0,          # 固定高 0.80 × 40 px，0.00 px 漂移
    "bar_gap_px": 24.0,             # 竖线左右严格对称各 24.0 px（按真实墨迹边缘量取）
    "two_line_sub_gap_px": 22.0,    # 超长副标题回退双行时：主标题墨迹下缘 -> 副标题墨迹上缘
    "header_optical_sink_px": 4.5,  # 竖线与副标题相对主标题垂直中轴的视觉微下沉量
    "flow_max_chars": 19,           # 长调/乐府流式段排（body_align="flow"）每行固定格数（版心 ~1060 px）
    "left_box_x_px": 172.0,         # 左上盒固定左轴（与 19 格流式左留白无缝衔接）
    "left_box_max_width_px": 664.0, # 左上盒最大安全行宽（<= 12 格，右缘红线 x <= 836 px）
    "left_box_art_x_px": 936,       # L 型插画右侧 35% 弹性上限（左侧 65% 线，距文字右缘保底 >= 100 px）
}

_SUB_CLEAN_RE = re.compile(r"[\s·•、，。,.!?！？：:；;—\-—()（）《》「」『』“”‘’\"']+")
_NO_LINE_START = set("，。？！、；：”’》）】,.!?;:")
_CLASSIC_STYLES = {"classic", "red", "legacy", "红底", "朱红", "传统红底", "经典红底"}
_VALID_PAPER_LOCKS = ("auto", "hybrid", "edge_aware", "clean", "calibrate", "grain", "solid", "off")


def _hex_to_rgb(hex_str):
    s = hex_str.strip().lstrip("#")
    return np.array([int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)], dtype=np.float32)


def is_woodblock(cfg):
    """v3.0：默认启用东方素纸纸雕引擎；仅在显式设置 style = "classic"/"red"/"红底" 时切回经典红底。"""
    style = str(cfg.get("style", "")).strip().lower()
    if style in _CLASSIC_STYLES:
        return False
    return True


def _is_inline_sub(sub_text, max_chars=None):
    if not sub_text:
        return False
    limit = int(WOODBLOCK["inline_max_chars"] if max_chars is None else max_chars)
    pure = _SUB_CLEAN_RE.sub("", sub_text.strip())
    return 0 < len(pure) <= limit


def _wrap_flow_paragraphs(texts, accents, max_chars=19):
    """长调/乐府流式段排折行（行尾标点悬挂避头），完整保留朱砂高亮索引。"""
    out_texts, out_accents = [], []
    for plain, acc in zip(texts, accents):
        if not plain:
            out_texts.append("")
            out_accents.append(set())
            continue
        i, n = 0, len(plain)
        while i < n:
            end = min(i + max_chars, n)
            if end < n and plain[end] in _NO_LINE_START:
                end += 1  # 标点悬挂：挂在当前行尾，不减字、不制造孤字行
            out_texts.append(plain[i:end])
            out_accents.append({idx - i for idx in acc if i <= idx < end})
            i = end
    return out_texts, out_accents


_NO_PRE_TRACK_PUNCT = set("，。、；：？！…—”’》）】,.!?;:)")


def _line_grid_left(el):
    """行首汉字严格按首格左缘对齐（防止窄字开头把整行拽偏），行首标点按墨迹左缘对齐。"""
    gs = el.get("glyphs") or []
    if not gs:
        return 0.0
    g0 = gs[0]
    if L.PUNCT.search(g0["ch"]) and g0.get("ink") is not None:
        return g0["ink"][0]
    return g0["cell"][0]


def _place_tracked(font, text, size, x_left, baseline, tracking=0.0, color="#26211D", role="", accent_cols=None, accent_color="#A62C2B", exempt_trailing_punct=False):
    """在 layout.place 网格排基础上均匀施加书卷字距 tracking（仅题头末位标点免除前置字距，正文标点与汉字同等步进走格）。"""
    el = L.place(font, text, size, x_left, baseline, axis=True, color=color, role=role)
    if not el["glyphs"]:
        return el
    accent_cols = accent_cols or set()
    last_idx = len(el["glyphs"]) - 1
    cur_shift = 0.0
    for i, g in enumerate(el["glyphs"]):
        if i > 0 and not (exempt_trailing_punct and i == last_idx and g["ch"] in _NO_PRE_TRACK_PUNCT):
            cur_shift += tracking
        g["x"] += cur_shift
        g["cell"] = (g["cell"][0] + cur_shift, g["cell"][1] + cur_shift)
        if g["ink"] is not None:
            x0, y0, x1, y1 = g["ink"]
            g["ink"] = (x0 + cur_shift, y0, x1 + cur_shift, y1)
        if i in accent_cols:
            g["color"] = accent_color
    return el


def _shift_element(el, dx=0.0, dy=0.0):
    el["x_left"] += dx
    el["baseline"] += dy
    for g in el["glyphs"]:
        g["x"] += dx
        g["y"] += dy
        g["cell"] = (g["cell"][0] + dx, g["cell"][1] + dx)
        if g["ink"] is not None:
            x0, y0, x1, y1 = g["ink"]
            g["ink"] = (x0 + dx, y0 + dy, x1 + dx, y1 + dy)


def _ink_bbox(els, max_glyphs_per_el=None):
    inks = []
    for el in els:
        gs = el["glyphs"][:max_glyphs_per_el] if max_glyphs_per_el is not None else el["glyphs"]
        for g in gs:
            if g["ink"] is not None:
                inks.append(g["ink"])
    if not inks:
        return None
    return (
        min(ik[0] for ik in inks),
        min(ik[1] for ik in inks),
        max(ik[2] for ik in inks),
        max(ik[3] for ik in inks),
    )


def build_woodblock(cfg, font):
    """构建东方素纸纸雕正文布局（舒朗字距 + 4.5px 题头微沉 + 支持 left 左上盒 / flow 19 格悬挂段排 + 上方 60% 纯居中）。"""
    W = WOODBLOCK
    cx = T.OUT_W / 2.0
    body_size = W["body_px"]
    title_size = W["title_px"]
    sub_size = W["sub_px"]
    t_track = W["title_tracking_px"]
    s_track = W["sub_tracking_px"]
    b_track = W["body_tracking_px"]
    line_h = body_size * W["line_height"]               # 91.0 px (1U)
    empty_h = line_h * W["empty_line_ratio"]            # 45.5 px (0.5U)
    gap_to_body = line_h * W["title_to_body_u"]         # 154.7 px (1.7U)

    # 1. 解析正文：将 {...} 与 [...] 统一合并为朱砂红高亮（取消小黄标）
    raw_body = cfg["body"]
    texts, accents = [], []
    for s in raw_body:
        plain, m_set, y_set, _ = L.parse_line(s, return_all=True)
        texts.append(plain)
        accents.append(m_set | y_set)

    # 2. 对齐模式解析（支持 flow / 流式 长调段排模式）
    raw_align = str(cfg.get("body_align", "auto")).strip().lower()
    is_flow = raw_align in ("flow", "paragraph", "流式", "段排")
    flow_cols = int(cfg.get("flow_max_chars", W["flow_max_chars"]))
    if is_flow:
        texts, accents = _wrap_flow_paragraphs(texts, accents, max_chars=flow_cols)
        align = "flow"
    else:
        align = L._normalize_align(raw_align)
        non_empty_lens = [len(t) for t in texts if t]
        if align == "auto":
            span_diff = (max(non_empty_lens) - min(non_empty_lens)) if non_empty_lens else 0
            align = "block" if span_diff <= 2 else "center"

    std_el = _place_tracked(font, "拟绣蔷薇千百朵，飞红数点过窗来。", body_size, 0.0, 0.0, tracking=b_track)
    std_box = _ink_bbox([std_el])
    x0 = float(W["left_box_x_px"]) if align == "left" else (cx - (std_box[0] + std_box[2]) / 2.0)

    # 3. 题头（主标题 + 朱砂小竖线 + 副标题）
    title_el = _place_tracked(font, cfg["title"], title_size, 0.0, 0.0, tracking=t_track, color=W["text_color"], role="主标题", exempt_trailing_punct=True)
    t_box = _ink_bbox([title_el])
    t_w = t_box[2] - t_box[0]
    t_bot = t_box[3]

    sub_text = (cfg.get("subtitle") or "").strip()
    sub_inline = _is_inline_sub(sub_text, max_chars=W["flow_inline_max_chars"] if align == "flow" else W["inline_max_chars"])
    sub_el = None
    vbar = None

    if sub_text and sub_inline:
        sub_el = _place_tracked(font, sub_text, sub_size, 0.0, 0.0, tracking=s_track, color=W["sub_color"], role="副标题", exempt_trailing_punct=True)
        s_box = _ink_bbox([sub_el])
        s_w = s_box[2] - s_box[0]
        gap = W["bar_gap_px"]
        bw = W["bar_width_px"]
        bh = W["bar_height_px"]

        total_hdr_w = t_w + gap + bw + gap + s_w
        hdr_left = x0 if align == "left" else (cx - total_hdr_w / 2.0)
        _shift_element(title_el, dx=hdr_left - t_box[0])

        # 朱砂竖线与副标题相对主标题垂直中轴微下沉 header_optical_sink_px (4.5 px)
        t_cy = (t_box[1] + t_box[3]) / 2.0 + W.get("header_optical_sink_px", 0.0)
        bar_x = hdr_left + t_w + gap
        bar_y0 = t_cy - bh / 2.0
        vbar = dict(x=bar_x, y=bar_y0, w=bw, h=bh, color=W["accent_color"])

        s_cy = (s_box[1] + s_box[3]) / 2.0
        _shift_element(sub_el, dx=(bar_x + bw + gap) - s_box[0], dy=t_cy - s_cy)
        head_bottom_base = title_el["baseline"]
    elif sub_text:
        t_dx = (x0 - t_box[0]) if align == "left" else (cx - (t_box[0] + t_box[2]) / 2.0)
        _shift_element(title_el, dx=t_dx)
        sub_el = _place_tracked(font, sub_text, sub_size, 0.0, 0.0, tracking=s_track, color=W["sub_color"], role="副标题", exempt_trailing_punct=True)
        s_box = _ink_bbox([sub_el])
        target_s_top = t_bot + W["two_line_sub_gap_px"]
        s_dx = (x0 - s_box[0]) if align == "left" else (cx - (s_box[0] + s_box[2]) / 2.0)
        _shift_element(sub_el, dx=s_dx, dy=target_s_top - s_box[1])
        head_bottom_base = sub_el["baseline"]
    else:
        t_dx = (x0 - t_box[0]) if align == "left" else (cx - (t_box[0] + t_box[2]) / 2.0)
        _shift_element(title_el, dx=t_dx)
        head_bottom_base = title_el["baseline"]

    # 4. 正文逐行放置并水平对齐
    cur_base = head_bottom_base + gap_to_body
    body_els = []
    widths = []
    for i, t in enumerate(texts):
        if not t:
            body_els.append(L.place(font, "", body_size, cx, cur_base, axis=True, color=W["text_color"], role=f"第{i+1}行"))
            widths.append(0.0)
            cur_base += empty_h
            continue
        el = _place_tracked(
            font, t, body_size, 0.0, cur_base,
            tracking=b_track, color=W["text_color"], role=f"第{i+1}行",
            accent_cols=accents[i], accent_color=W["accent_color"],
        )
        lb = _ink_bbox([el])
        widths.append(lb[2] - lb[0] if lb else 0.0)
        if align == "left":
            _shift_element(el, dx=x0 - _line_grid_left(el))
        elif align == "center":
            _shift_element(el, dx=cx - (lb[0] + lb[2]) / 2.0)
        body_els.append(el)
        cur_base += line_h

    if align in ("block", "flow"):
        inked = [l for l in body_els if l["text"]]
        for l in inked:
            _shift_element(l, dx=-_line_grid_left(l))
        # flow 模式下仅按 19 格正文版心居中，行尾悬挂标点自然探出右缘不拉偏重心
        b_box = _ink_bbox(inked, max_glyphs_per_el=flow_cols if align == "flow" else None)
        if b_box is not None:
            b_dx = cx - (b_box[0] + b_box[2]) / 2.0
            for l in inked:
                _shift_element(l, dx=b_dx)

    # 5. 纵向真实墨迹纯垂直居中于上方 60%（0 ~ 1152 px，中心 576.0 px，上提 0 px）
    all_els = [title_el] + ([sub_el] if sub_el else []) + [l for l in body_els if l["text"]]
    full_box = _ink_bbox(all_els)
    zone_h = T.OUT_H * W["top_zone_ratio"]     # 1152.0 px
    target_cy = zone_h / 2.0                    # 576.0 px
    cur_cy = (full_box[1] + full_box[3]) / 2.0
    dy = target_cy - cur_cy

    for el in [title_el] + ([sub_el] if sub_el else []) + body_els:
        _shift_element(el, dy=dy)
    if vbar is not None:
        vbar["y"] += dy

    final_box = _ink_bbox(all_els)
    inked_body = [l for l in body_els if l["text"]]

    def _ink_c(group):
        gb = _ink_bbox(group, max_glyphs_per_el=flow_cols if align == "flow" else None)
        return ((gb[0] + gb[2]) / 2.0 - cx) if gb else 0.0

    ink_offset = [_ink_c(inked_body)] if align in ("left", "block", "flow") else [_ink_c([l]) for l in inked_body]

    layout_warnings = []
    if align == "left":
        right_limit = float(W["left_box_x_px"]) + float(W["left_box_max_width_px"])
        if full_box[2] > right_limit + 1.0:
            layout_warnings.append(
                f"[左上盒红线] 文字/题头最右缘 x={full_box[2]:.1f} px 超过左上盒 12 格红线（x <= {right_limit:.0f} px），建议拆短句或切换居中模式"
            )

    return dict(
        tpl=W,
        bg=W["bg"],
        style="woodblock",
        layout_warnings=layout_warnings,
        x0=x0,
        align=align,
        wmax=max(widths) if widths else 0.0,
        ink_offset=ink_offset,
        vertical=dict(
            title=title_el["baseline"],
            sub=sub_el["baseline"] if sub_el else title_el["baseline"],
            body=[l["baseline"] for l in body_els],
            sign=0.0,
            bottom_gap_u=0.0,
        ),
        title=title_el,
        rule=None,
        sub=sub_el if sub_el else L.place(font, "", sub_size, cx, title_el["baseline"], role="副标题"),
        sub_box=None,
        sub_inline=sub_inline,
        vbar=vbar,
        body=body_els,
        sign=L.place(font, "", sub_size, cx, 0.0, role="署名"),
        marks=[],
        yellows=accents,
        line_boxes=[],
        watermark=None,
        ornament=None,
        marginalia=None,
        ink_top=final_box[1],
        ink_bottom=final_box[3],
        zone_height=zone_h,
    )


def to_woodblock_svg(lay, font, transparent_bg=False):
    """将素纸纸雕正文布局渲染为纯路径 SVG（叠印在底图上时使用透明背景）。"""
    W, H = T.OUT_W, T.OUT_H
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">']
    if not transparent_bg:
        p.append(f'<rect width="{W}" height="{H}" fill="{lay["bg"]}"/>')

    vbar = lay.get("vbar")
    if vbar:
        p.append(
            f'<rect x="{vbar["x"]:.4f}" y="{vbar["y"]:.4f}" '
            f'width="{vbar["w"]:.4f}" height="{vbar["h"]:.4f}" fill="{vbar["color"]}"/>'
        )

    els = [lay["title"]]
    if lay["sub"]["text"]:
        els.append(lay["sub"])
    els.extend(l for l in lay["body"] if l["text"])

    for el in els:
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


# ==============================================================================
# v3.0 多策略复合背景清洗、自检与自动回调引擎（A / B / C / H）
# ==============================================================================

def _sobel_grad(gray):
    p = np.pad(gray, 1, mode="edge")
    gx = (
        -p[:-2, :-2] + p[:-2, 2:]
        - 2.0 * p[1:-1, :-2] + 2.0 * p[1:-1, 2:]
        - p[2:, :-2] + p[2:, 2:]
    )
    gy = (
        -p[:-2, :-2] - 2.0 * p[:-2, 1:-1] - p[:-2, 2:]
        + p[2:, :-2] + 2.0 * p[2:, 1:-1] + p[2:, 2:]
    )
    return np.hypot(gx, gy) / 4.0


def _flood_from_top(passable, x_limit=None):
    h, w = passable.shape
    xw = int(min(w, x_limit)) if x_limit is not None else w
    visited = np.zeros((h, w), dtype=bool)
    q = deque()
    for x in range(xw):
        if passable[0, x]:
            visited[0, x] = True
            q.append((0, x))
    while q:
        y, x = q.popleft()
        if y > 0 and not visited[y - 1, x] and passable[y - 1, x]:
            visited[y - 1, x] = True
            q.append((y - 1, x))
        if y + 1 < h and not visited[y + 1, x] and passable[y + 1, x]:
            visited[y + 1, x] = True
            q.append((y + 1, x))
        if x > 0 and not visited[y, x - 1] and passable[y, x - 1]:
            visited[y, x - 1] = True
            q.append((y, x - 1))
        if x + 1 < w and not visited[y, x + 1] and passable[y, x + 1]:
            visited[y, x + 1] = True
            q.append((y, x + 1))
    return visited


def _soft_feather(mask, radius):
    if radius <= 0:
        return mask.astype(np.float32)
    im = Image.fromarray((mask.astype(np.uint8) * 255), mode="L")
    im = im.filter(ImageFilter.GaussianBlur(radius=radius))
    return np.asarray(im, dtype=np.float32) / 255.0


def _chroma_diff(arr, ref_rgb):
    """测算与亮度解耦的色度差，精准区分彩色主体与中性纸面/灰影。"""
    lum = np.mean(arr, axis=2, keepdims=True)
    ref_lum = float(np.mean(ref_rgb))
    norm_arr = arr - lum
    norm_ref = ref_rgb - ref_lum
    return np.linalg.norm(norm_arr - norm_ref, axis=2)


def _calibrate_global(arr_rgb, src_paper_rgb, target_rgb):
    gain = target_rgb / np.maximum(src_paper_rgb, 1.0)
    gain = np.clip(gain, 0.88, 1.12)
    return np.clip(arr_rgb * gain[None, None, :], 0.0, 255.0)


def _run_composite_cleaning(
    arr_rgb,
    src_paper_rgb,
    target_rgb,
    lock_mode="auto",
    x_limit=None,
    text_ink_bottom=None,
    edge_loss_limit=0.08,
    qa_debug_dir=None,
):
    """执行 v3.0 四路复合背景清洗（A/B/C/H）、量化边缘损伤自检与自动回调。

    返回:
        (arr_out, visited_small, qa_info)
    """
    h, w, _ = arr_rgb.shape
    xw = int(min(w, x_limit)) if x_limit is not None else w
    text_y = int(min(max(round(float(text_ink_bottom) + 20), int(h * 0.40)), int(h * 0.56))) if text_ink_bottom is not None else int(h * 0.52)

    # C: 全局仿射纸色校准（零抠图，100% 保护纯白浮雕微影）
    cal = _calibrate_global(arr_rgb, src_paper_rgb, target_rgb)

    gray = np.mean(cal, axis=2)
    grad = _sobel_grad(gray)
    color_dist = np.linalg.norm(cal - target_rgb[None, None, :], axis=2)
    chroma_dist = _chroma_diff(cal, target_rgb)
    lum_drop = float(np.mean(target_rgb)) - gray

    # 底部 18% 属于画作主基地，禁止漫水穿透底边
    bottom_guard = np.ones((h, w), dtype=bool)
    bottom_guard[int(h * 0.82):, :] = False

    # B: 保守外缘漫水（小色差阈值，完整保留宽泛柔影）
    pass_b = (color_dist < 11.0) & (chroma_dist < 6.0) & bottom_guard
    if x_limit is not None:
        pass_b[:int(h * 0.22), :xw] = True
    else:
        pass_b[:int(h * 0.22), :] = True
    mask_b = _flood_from_top(pass_b, x_limit=x_limit)
    alpha_b = _soft_feather(mask_b, radius=2.5)[..., None]
    cand_b = cal * (1.0 - alpha_b) + target_rgb[None, None, :] * alpha_b

    # A: 边缘感知柔边漫水（深入物体间色差暗袋，遇清晰轮廓或彩色主体立刻止步，并保留紧贴轮廓 ~10px 的物理接触影）
    pass_a = (chroma_dist < 8.5) & (lum_drop < 24.0) & (grad < 8.5) & bottom_guard
    if x_limit is not None:
        pass_a[:int(h * 0.22), :xw] = True
    else:
        pass_a[:int(h * 0.22), :] = True
    mask_a = _flood_from_top(pass_a, x_limit=x_limit)
    mask_a_eroded = np.asarray(
        Image.fromarray((mask_a.astype(np.uint8) * 255), mode="L").filter(ImageFilter.MinFilter(3)),
        dtype=np.uint8,
    ) > 127
    alpha_a = _soft_feather(mask_a_eroded, radius=3.0)[..., None]
    near_contour = _soft_feather(grad > 9.5, radius=6.0)
    near_contour = np.clip(near_contour * 2.2, 0.0, 1.0)
    shadow_protect = (near_contour * np.clip((lum_drop - 10.0) / 12.0, 0.0, 1.0))[..., None]
    eff_alpha_a = alpha_a * (1.0 - 0.85 * shadow_protect)
    cand_a = cal * (1.0 - eff_alpha_a) + target_rgb[None, None, :] * eff_alpha_a

    # H: 空间混合（高彩度/清晰物体间用 A 清理暗袋，低彩度素白浮雕区自动柔和回退至 C 保真）
    white_relief = (chroma_dist < 10.0) & (grad > 6.5) & (lum_drop < 22.0)
    white_zone = _soft_feather(white_relief, radius=18.0)
    white_zone = np.clip(white_zone * 2.5, 0.0, 1.0)[..., None]
    if x_limit is not None:
        white_zone[:text_y, :xw, :] = 0.0
    else:
        white_zone[:text_y, :, :] = 0.0
    cand_h = cand_a * (1.0 - white_zone) + cal * white_zone

    candidates = {
        "A_edge_aware": cand_a,
        "B_conservative": cand_b,
        "C_calibrate": cal,
        "H_hybrid": cand_h,
    }

    contour_mask = grad > 10.0
    orig_grad_sum = float(grad[contour_mask].sum()) + 1e-6

    metrics = {}
    for key, c_arr in candidates.items():
        d_target = np.linalg.norm(c_arr - target_rgb[None, None, :], axis=2)
        tz = d_target[:text_y, :xw] if x_limit is not None else d_target[:text_y, :]
        text_max_delta = float(tz.max())
        text_p99_delta = float(np.percentile(tz, 99))
        pocket_p95_delta = float(np.percentile(d_target[mask_a], 95)) if mask_a.any() else 0.0

        c_grad = _sobel_grad(np.mean(c_arr, axis=2))
        grad_diff = np.maximum(grad - c_grad, 0.0)
        edge_loss = float(grad_diff[contour_mask].sum() / orig_grad_sum)

        metrics[key] = {
            "text_max_delta": round(text_max_delta, 2),
            "text_p99_delta": round(text_p99_delta, 2),
            "pocket_p95_delta": round(pocket_p95_delta, 2),
            "edge_loss": round(edge_loss, 4),
            "passed_damage": edge_loss <= edge_loss_limit,
            "passed_text": text_p99_delta <= 4.0,
        }

    mode_map = {
        "hybrid": "H_hybrid",
        "edge_aware": "A_edge_aware",
        "clean": "B_conservative",
        "calibrate": "C_calibrate",
    }

    if lock_mode in mode_map:
        selected = mode_map[lock_mode]
        m = metrics[selected]
        reason = f"手动指定 {lock_mode} -> {selected}（edge_loss={m['edge_loss']}，text_p99={m['text_p99_delta']}）"
    else:
        selected = "C_calibrate"
        reason = "触发自动回调至 C_calibrate，避免损伤低对比度素白纸雕边缘"
        for pref in ("H_hybrid", "A_edge_aware", "B_conservative", "C_calibrate"):
            m = metrics[pref]
            if m["passed_damage"] and m["passed_text"]:
                selected = pref
                reason = f"自动择优 {pref}（edge_loss={m['edge_loss']} <= {edge_loss_limit}，text_p99={m['text_p99_delta']}，pocket_p95={m['pocket_p95_delta']}）"
                break

    qa_info = {
        "mode": lock_mode,
        "selected": selected,
        "reason": reason,
        "edge_loss_limit": edge_loss_limit,
        "metrics": metrics,
    }

    if qa_debug_dir:
        os.makedirs(qa_debug_dir, exist_ok=True)
        tw, th = min(w, 600), int(min(w, 600) * h / w)
        sheet = Image.new("RGB", (tw * 2 + 30, th * 2 + 30), (225, 220, 212))
        order = [("A_edge_aware", 0, 0), ("B_conservative", 1, 0), ("C_calibrate", 0, 1), ("H_hybrid", 1, 1)]
        for key, col, row in order:
            tile = Image.fromarray(np.clip(candidates[key], 0, 255).astype(np.uint8)).resize(
                (tw, th), Image.Resampling.LANCZOS
            )
            draw = ImageDraw.Draw(tile)
            m = metrics[key]
            tag = f"{key} | p95={m['pocket_p95_delta']} | loss={m['edge_loss']}"
            if key == selected:
                tag = "[AUTO] " + tag
            draw.rectangle([(8, 8), (min(tw - 8, 460), 34)], fill=(35, 35, 35))
            draw.text((14, 14), tag, fill=(255, 255, 255))
            sheet.paste(tile, (10 + col * (tw + 10), 10 + row * (th + 10)))
        sheet.save(os.path.join(qa_debug_dir, "qa_comparison_2x2.png"))

        diff_amp = np.clip(np.abs(candidates[selected] - cal) * 8.0, 0, 255).astype(np.uint8)
        Image.fromarray(diff_amp).save(os.path.join(qa_debug_dir, "qa_selected_diff_8x.png"))

        with open(os.path.join(qa_debug_dir, "qa_report.json"), "w", encoding="utf-8") as f:
            json.dump(qa_info, f, ensure_ascii=False, indent=2)

    # 下采样 mask_a 至 1/2 供 2D 实体顶缘测算复用
    sw, sh = max(w // 2, 1), max(h // 2, 1)
    visited_small = np.asarray(
        Image.fromarray((mask_a.astype(np.uint8) * 255), mode="L").resize((sw, sh), Image.BILINEAR),
        dtype=np.uint8,
    ) > 127

    return np.clip(candidates[selected], 0.0, 255.0), visited_small, qa_info


def _calibrate_legacy_paper_ground(arr_rgb, src_paper_rgb, target_rgb, mode="grain", safe_bottom_px=1056, feather_end_px=1344):
    """兼容旧版 grain / solid / off 纸底校准模式。"""
    if mode == "off":
        return arr_rgb
    h, _, _ = arr_rgb.shape
    dist = np.linalg.norm(arr_rgb - src_paper_rgb[None, None, :], axis=2)
    m_color = np.clip(1.0 - (dist - 12.0) / 26.0, 0.0, 1.0)
    ys = np.arange(h, dtype=np.float32)
    span = max(float(feather_end_px - safe_bottom_px), 1.0)
    m_y = np.clip(1.0 - (ys - float(safe_bottom_px)) / span, 0.0, 1.0)[:, None]
    weight = (m_color * m_y)[:, :, None]
    if mode == "solid":
        out = arr_rgb * (1.0 - weight) + target_rgb[None, None, :] * weight
    else:
        delta = target_rgb - src_paper_rgb
        out = arr_rgb + delta[None, None, :] * weight
    return np.clip(out, 0.0, 255.0)


def _detect_art_top_y_2d(visited_small, full_h, safe_top_px=80):
    """基于 2D 漫水实体轮廓（~visited）测算画作真实最高像素纵坐标，捕捉细小探出物且免疫柔和暗角。"""
    sh, sw = visited_small.shape
    art_small = ~visited_small
    y0_s = max(int(round(safe_top_px * sh / float(full_h))), 0)
    for ys in range(y0_s, sh):
        if int(np.sum(art_small[ys, 4:sw - 4])) >= 4:
            return int(round(ys * full_h / float(sh)))
    return full_h


def _audit_calibrated_bg(arr_out, target_rgb, art_top_y, text_ink_bottom=None, x_limit=None):
    """内置自动化成品底图体检门禁（左上盒模式仅检左侧安全盒 x < x_limit）。"""
    h, w, _ = arr_out.shape
    xw = int(min(w, max(180, int(x_limit)))) if x_limit is not None else w
    qa_warnings = []

    diff_tgt = np.linalg.norm(arr_out[:, :xw, :] - target_rgb[None, None, :], axis=2)
    top_strip_max = float(np.max(diff_tgt[:380, :]))
    safe_margin_y = max(min(art_top_y - 40, 720), 380)
    tl_max = float(np.max(diff_tgt[:safe_margin_y, :180]))
    tr_max = float(np.max(diff_tgt[:safe_margin_y, xw - 180:xw]))
    if max(top_strip_max, tl_max, tr_max) > 4.0:
        qa_warnings.append(
            f"[QA-留白纯净度] 上部留白/顶角存在残留色偏（顶部 max={top_strip_max:.1f}，左上 max={tl_max:.1f}，右界 max={tr_max:.1f}）"
        )

    if safe_margin_y > 100:
        row_luma = np.mean(
            0.299 * arr_out[:safe_margin_y, :xw, 0]
            + 0.587 * arr_out[:safe_margin_y, :xw, 1]
            + 0.114 * arr_out[:safe_margin_y, :xw, 2],
            axis=1,
        )
        max_row_jump = float(np.max(np.abs(np.diff(row_luma))))
        if max_row_jump > 1.5:
            qa_warnings.append(f"[QA-接缝断层] 上部留白区检测到水平亮度阶跃（max_jump={max_row_jump:.2f}）")

    if text_ink_bottom is not None:
        tb = int(min(max(round(float(text_ink_bottom) + 20), 100), h))
        if tb < art_top_y - 20:
            txt_bg_max = float(np.max(diff_tgt[:tb, :]))
            if txt_bg_max > 4.0:
                qa_warnings.append(f"[QA-文字底色] 正文区域（y=0..{tb}）底色存在非标准像素（max Δ={txt_bg_max:.1f}）")

    return qa_warnings


def prepare_artwork_bg(
    image_path,
    base_dir="",
    wb_cfg=None,
    text_ink_bottom=None,
    left_box=False,
    qa_debug_dir=None,
    return_qa=False,
):
    """将底图按 3:4 无变形居中裁切并缩放到精确 1440×1920，执行 v3.0 复合背景清洗与自动化红线体检。"""
    p = image_path
    if not os.path.isabs(p) and base_dir:
        p = os.path.join(base_dir, p)
    if not os.path.exists(p):
        raise FileNotFoundError(f"找不到底图：{p}")

    wb_cfg = wb_cfg if isinstance(wb_cfg, dict) else {}
    im = Image.open(p).convert("RGBA")
    tw, th = T.OUT_W, T.OUT_H
    src_ratio = im.width / im.height
    dst_ratio = tw / th
    if abs(src_ratio - dst_ratio) > 1e-3:
        if src_ratio > dst_ratio:
            new_w = int(round(im.height * dst_ratio))
            x0 = (im.width - new_w) // 2
            im = im.crop((x0, 0, x0 + new_w, im.height))
        else:
            new_h = int(round(im.width / dst_ratio))
            y0 = (im.height - new_h) // 2
            im = im.crop((0, y0, im.width, y0 + new_h))
    if im.size != (tw, th):
        im = im.resize((tw, th), Image.LANCZOS)

    arr = np.asarray(im.convert("RGB"), dtype=np.float32)
    art_x_limit = int(WOODBLOCK.get("left_box_art_x_px", 936))
    x_lim = art_x_limit if left_box else None
    sample_x_end = (art_x_limit - 40) if left_box else (tw - 80)
    top_sample = arr[20:120, 80:sample_x_end, :]
    src_paper_rgb = np.median(top_sample.reshape(-1, 3), axis=0)

    y_s = int(WOODBLOCK["safe_check_top_px"])
    y_e = int(WOODBLOCK["safe_check_bottom_px"])
    lock_mode = str(wb_cfg.get("paper_lock", WOODBLOCK["paper_lock"])).strip().lower()
    if lock_mode not in _VALID_PAPER_LOCKS:
        lock_mode = WOODBLOCK["paper_lock"]
    target_hex = str(wb_cfg.get("bg", WOODBLOCK["bg"])).strip()
    target_rgb = _hex_to_rgb(target_hex)
    feather_end = int(wb_cfg.get("paper_lock_feather_end_px", WOODBLOCK["paper_lock_feather_end_px"]))
    edge_loss_limit = float(wb_cfg.get("paper_lock_edge_loss_limit", WOODBLOCK["paper_lock_edge_loss_limit"]))

    qa_info = None
    visited_s = None
    if lock_mode in ("auto", "hybrid", "edge_aware", "clean", "calibrate"):
        arr_out, visited_s, qa_info = _run_composite_cleaning(
            arr,
            src_paper_rgb,
            target_rgb,
            lock_mode=lock_mode,
            x_limit=x_lim,
            text_ink_bottom=text_ink_bottom,
            edge_loss_limit=edge_loss_limit,
            qa_debug_dir=qa_debug_dir,
        )
    else:
        arr_out = _calibrate_legacy_paper_ground(
            arr, src_paper_rgb, target_rgb,
            mode=lock_mode, safe_bottom_px=y_e, feather_end_px=feather_end,
        )

    # 精确测算画作 2D 真实顶缘与占比（左上盒模式仅检测左侧 65% 安全盒 x < 936 px）
    if visited_s is not None:
        if left_box:
            _, vw = visited_s.shape
            cut_x = max(1, int(round(vw * (art_x_limit / float(tw)))))
            art_top_y = _detect_art_top_y_2d(visited_s[:, :cut_x], th, safe_top_px=y_s)
        else:
            art_top_y = _detect_art_top_y_2d(visited_s, th, safe_top_px=y_s)
    else:
        diff_full = np.linalg.norm(arr - src_paper_rgb[None, None, :], axis=2)
        x_end = art_x_limit if left_box else (tw - 60)
        art_top_y = th
        for y in range(y_s, th):
            if float(np.mean(diff_full[y, 60:x_end] > 22.0)) > 0.008:
                art_top_y = y
                break
    art_pct = (th - art_top_y) / float(th) * 100.0
    limit_pct = float(WOODBLOCK["art_hard_limit_ratio"]) * 100.0

    warnings = []
    if art_pct > limit_pct:
        gap_msg = ""
        if text_ink_bottom is not None:
            gap_px = art_top_y - float(text_ink_bottom)
            gap_msg = f"，距正文末行留白 {gap_px:.0f} px"
            if gap_px < float(WOODBLOCK["paper_min_text_gap_px"]):
                gap_msg += "（不足 100 px 呼吸红线！）"
        warnings.append(
            f"底图画作实际高度占比 {art_pct:.1f}%（2D 真实顶缘 y={art_top_y} px），超过 {limit_pct:.0f}% 实景红线（y={y_e} px）{gap_msg}；"
            f"若非淡色背景氛围破界，建议压回 40%～45% 内"
        )

    if lock_mode in ("auto", "hybrid", "edge_aware", "clean"):
        warnings.extend(_audit_calibrated_bg(arr_out, target_rgb, art_top_y, text_ink_bottom=text_ink_bottom, x_limit=x_lim))

    if qa_info is not None:
        sel = qa_info["selected"]
        sel_m = qa_info["metrics"][sel]
        if not sel_m["passed_damage"]:
            warnings.append(
                f"[QA-边缘损伤] 当前策略 {sel} 的边缘损伤率 edge_loss={sel_m['edge_loss']:.4f} 超过阈值 {edge_loss_limit:.2f}，建议切换 paper_lock=\"calibrate\" 或 \"auto\""
            )

    im_out = Image.fromarray(np.round(arr_out).astype(np.uint8), mode="RGB").convert("RGBA")
    if return_qa:
        return im_out, warnings, qa_info
    return im_out, warnings
