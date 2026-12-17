"""素纸几何水粉版画正文插件（v2.18，独立于红底体系）。

核心规范（1440×1920 输出图）：
- 风格正式名称：素纸几何水粉版画（融合「中式几何版画」骨架 ×「人教版彩墨水粉」色面 ×「局部工细手绘」质感，简称「素纸版画」 / `woodblock`）。
- 标准纸底：清润暖宣白 `#F4EFE6`；图文分区固定为上方 60%（0~1152 px，中心 576.0 px）纯净纸面 + 下方 40% 满出血艺术画面（无白边，硬红线 ≤ 45%）。
- 舒朗书卷字号与字距：
  主标题 `72.0 px`（字距 `+8.0 px`）、副标题 `40.0 px`（字距 `+5.0 px`）、正文 `48.0 px`（字距 `+5.0 px`）；
  行距 `1U = 84.0 px`（1.75×），上下阕空行 `0.5U = 42.0 px`（基线差 `1.5U = 126.0 px`），标题至正文首行 `1.8U = 151.2 px`。
- 严格三色体系：正文/主标题暖炭墨 `#26211D`、副标题暖褐 `#685D52`、竖线与重点高亮统一印泥朱砂红 `#A62C2B`。
- 重点标注统一：`[...]` 与 `{...}` 统一转为朱砂红 `#A62C2B` 直接变字色，取消小黄标；版画版不输出署名以保持留白纯净。
- 主副标题逻辑：去装饰横线、去书签底条；单行上限放宽至 `<= 9 字`（超长自动回退无底框居中第二行）；
  朱砂小竖线固定宽 `3.5 px` × 高 `32.0 px`（0.80×40 px），左右两端按真实墨迹严格对称各 `24.0 px`；
  竖线与副标题相对主标题垂直中轴微下沉 `4.5 px`（`header_optical_sink_px`），沉稳贴合中文横排阅读重心。
- 水平排版：支持 `auto` / `center` / `block` / `left` / `flow`（长调与乐府流式左对齐段排：锁死 `20` 字版心宽 ~`1050 px`、左右边距各 ~`195 px`，并启用出版级行尾标点悬挂避头规则，整块居中仅按 20 字正文格对齐）。
- 纵向居中：取「主标题墨迹上缘 -> 正文末行墨迹下缘」在上方 60%（0~1152 px）内纯垂直居中（中点死锁 576.0 px，上提 0 px）。
- 大字封面：100% 复用 `quote.py` 全画布 1920 px 居中 + 上提 40 px + 144 px 锁死字号，纯暖宣白 `#F4EFE6` 无插画底 + `#26211D` 炭墨字（小红书发图建议直接用插画正文首图并传 `--no-quote`）。
"""

import os
import re
import numpy as np
from PIL import Image

from . import layout as L
from . import template as T

WOODBLOCK = {
    "name": "素纸几何水粉版画",
    "bg": "#F4EFE6",
    "text_color": "#26211D",
    "sub_color": "#685D52",
    "accent_color": "#A62C2B",
    "top_zone_ratio": 0.60,         # 上方 60% 纯色纸面基准（0 ~ 1152 px，中心 576.0 px）
    "art_hard_limit_ratio": 0.45,   # 画作最高点硬红线 <= 45%（y >= 1056 px）
    "safe_check_top_px": 80,        # 自动红线体检上界
    "safe_check_bottom_px": 1040,   # 自动红线体检下界
    "title_px": 72.0,
    "sub_px": 40.0,
    "body_px": 48.0,
    "title_tracking_px": 8.0,       # 主标题字距
    "sub_tracking_px": 5.0,         # 副标题字距
    "body_tracking_px": 5.0,        # 正文字距（避免浅纸小字发挤）
    "line_height": 1.75,            # 1U = 48.0 × 1.75 = 84.0 px（精确整数）
    "empty_line_ratio": 0.5,        # 上下阕空行 0.5U = 42.0 px（上下阕基线差 1.5U = 126.0 px）
    "title_to_body_u": 1.8,         # 标题基线 -> 正文首行基线 = 1.8U = 151.2 px（与红底 1.8U 同源）
    "inline_max_chars": 9,          # <= 9 字单行，> 9 字自动回退无底框居中第二行
    "bar_width_px": 3.5,
    "bar_height_px": 32.0,          # 固定高 0.80 × 40 px，0.00 px 漂移
    "bar_gap_px": 24.0,             # 竖线左右严格对称各 24.0 px（按真实墨迹边缘量取）
    "two_line_sub_gap_px": 22.0,    # 超长副标题回退双行时：主标题墨迹下缘 -> 副标题墨迹上缘
    "header_optical_sink_px": 4.5,  # 竖线与副标题相对主标题垂直中轴的视觉微下沉量
    "flow_max_chars": 20,           # 长调/乐府流式段排（body_align="flow"）每行固定格数（版心 ~1050 px）
}

_SUB_CLEAN_RE = re.compile(r"[\s·•、，。,.!?！？：:；;—\-—()（）《》「」『』“”‘’\"']+")
_NO_LINE_START = set("，。？！、；：”’》）】,.!?;:")


def is_woodblock(cfg):
    style = str(cfg.get("style", "")).strip().lower()
    if style in ("woodblock", "版画", "素纸版画", "中式几何版画", "素纸几何套色版画", "素纸几何水粉版画"):
        return True
    pcfg = cfg.get("plugins") or {}
    return bool(pcfg.get("woodblock"))


def _is_inline_sub(sub_text):
    if not sub_text:
        return False
    pure = _SUB_CLEAN_RE.sub("", sub_text.strip())
    return 0 < len(pure) <= int(WOODBLOCK["inline_max_chars"])


def _wrap_flow_paragraphs(texts, accents, max_chars=20):
    """长调/乐府流式段排折行（方案 A：行尾标点悬挂避头），完整保留朱砂高亮索引。"""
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


def _place_tracked(font, text, size, x_left, baseline, tracking=0.0, color="#26211D", role="", accent_cols=None, accent_color="#A62C2B"):
    """在 layout.place 网格排基础上均匀施加书卷字距 tracking（保留 OPTICAL_SHIFT 与标点避头尾）。"""
    el = L.place(font, text, size, x_left, baseline, axis=True, color=color, role=role)
    if not el["glyphs"]:
        return el
    accent_cols = accent_cols or set()
    for i, g in enumerate(el["glyphs"]):
        shift_x = i * tracking
        g["x"] += shift_x
        g["cell"] = (g["cell"][0] + shift_x, g["cell"][1] + shift_x)
        if g["ink"] is not None:
            x0, y0, x1, y1 = g["ink"]
            g["ink"] = (x0 + shift_x, y0, x1 + shift_x, y1)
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
    """构建素纸几何水粉版画正文布局（舒朗字距 + 4.5px题头微沉 + 支持 flow 标点悬挂段排 + 上方 60% 纯居中）。"""
    W = WOODBLOCK
    cx = T.OUT_W / 2.0
    body_size = W["body_px"]
    title_size = W["title_px"]
    sub_size = W["sub_px"]
    t_track = W["title_tracking_px"]
    s_track = W["sub_tracking_px"]
    b_track = W["body_tracking_px"]
    line_h = body_size * W["line_height"]               # 84.0 px (1U)
    empty_h = line_h * W["empty_line_ratio"]            # 42.0 px (0.5U)
    gap_to_body = line_h * W["title_to_body_u"]         # 151.2 px (1.8U)

    # 1. 解析正文：将 {...} 与 [...] 统一合并为朱砂红高亮（取消小黄标）
    raw_body = cfg["body"]
    texts, accents = [], []
    for s in raw_body:
        plain, m_set, y_set, _ = L.parse_line(s, return_all=True)
        texts.append(plain)
        accents.append(m_set | y_set)

    # 2. 对齐模式解析（新增 flow / 流式 长调段排模式）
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
    x0 = cx - (std_box[0] + std_box[2]) / 2.0

    # 3. 题头（主标题 + 朱砂小竖线 + 副标题）
    title_el = _place_tracked(font, cfg["title"], title_size, 0.0, 0.0, tracking=t_track, color=W["text_color"], role="主标题")
    t_box = _ink_bbox([title_el])
    t_w = t_box[2] - t_box[0]
    t_bot = t_box[3]

    sub_text = (cfg.get("subtitle") or "").strip()
    sub_inline = _is_inline_sub(sub_text)
    sub_el = None
    vbar = None

    if sub_text and sub_inline:
        sub_el = _place_tracked(font, sub_text, sub_size, 0.0, 0.0, tracking=s_track, color=W["sub_color"], role="副标题")
        s_box = _ink_bbox([sub_el])
        s_w = s_box[2] - s_box[0]
        gap = W["bar_gap_px"]
        bw = W["bar_width_px"]
        bh = W["bar_height_px"]

        total_hdr_w = t_w + gap + bw + gap + s_w
        hdr_left = cx - total_hdr_w / 2.0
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
        _shift_element(title_el, dx=cx - (t_box[0] + t_box[2]) / 2.0)
        sub_el = _place_tracked(font, sub_text, sub_size, 0.0, 0.0, tracking=s_track, color=W["sub_color"], role="副标题")
        s_box = _ink_bbox([sub_el])
        target_s_top = t_bot + W["two_line_sub_gap_px"]
        _shift_element(sub_el, dx=cx - (s_box[0] + s_box[2]) / 2.0, dy=target_s_top - s_box[1])
        head_bottom_base = sub_el["baseline"]
    else:
        _shift_element(title_el, dx=cx - (t_box[0] + t_box[2]) / 2.0)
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
            _shift_element(el, dx=x0 - lb[0])
        elif align == "center":
            _shift_element(el, dx=cx - (lb[0] + lb[2]) / 2.0)
        body_els.append(el)
        cur_base += line_h

    if align in ("block", "flow"):
        inked = [l for l in body_els if l["text"]]
        for l in inked:
            lb = _ink_bbox([l])
            _shift_element(l, dx=-lb[0])
        # flow 模式下仅按 20 格正文版心居中，行尾悬挂标点自然探出右缘不拉偏重心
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

    return dict(
        tpl=W,
        bg=W["bg"],
        style="woodblock",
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
    """将版画正文布局渲染为纯路径 SVG（叠印在底图上时使用透明背景）。"""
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


def prepare_artwork_bg(image_path, base_dir=""):
    """将底图按 3:4 无变形居中裁切并缩放到精确 1440×1920，同时执行上方文字区红线体检。"""
    p = image_path
    if not os.path.isabs(p) and base_dir:
        p = os.path.join(base_dir, p)
    if not os.path.exists(p):
        raise FileNotFoundError(f"找不到版画底图：{p}")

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
    top_sample = arr[20:100, 100:tw - 100, :]
    paper_rgb = np.median(top_sample.reshape(-1, 3), axis=0)
    y_s = int(WOODBLOCK["safe_check_top_px"])
    y_e = int(WOODBLOCK["safe_check_bottom_px"])
    zone = arr[y_s:y_e, 60:tw - 60, :]
    diff = np.linalg.norm(zone - paper_rgb, axis=2)
    intrude_ratio = float(np.mean(diff > 28.0))
    warnings = []
    if intrude_ratio > 0.005:
        warnings.append(
            f"底图在上方文字安全区（y={y_s}..{y_e} px）检测到 {intrude_ratio * 100:.2f}% 非纸色像素，"
            f"请确认是否有屋檐/枝梢超过 45% 硬红线"
        )
    return im, warnings
