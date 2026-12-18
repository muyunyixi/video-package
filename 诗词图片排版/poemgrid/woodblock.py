"""素纸几何水粉版画正文插件（v2.19，独立于红底体系）。

核心规范（1440×1920 输出图）：
- 风格正式名称：素纸几何水粉版画（融合「中式几何版画」骨架秩序 ×「矿物质水粉/彩墨」色面空气感，简称「素纸版画」 / `woodblock`）。
- 标准纸底：清润暖宣白 `#F4EFE6`；v2.19 起内置 `paper_lock` 纸底自动锁色与羽化融边（默认 `"grain"`：对齐上方纸底均值至精确 `#F4EFE6` 同时保留细腻宣纸肌理，支持 `"solid"` 纯平锁色与 `"off"` 关闭），彻底消除跨图连滑色差。
- 图文分区：上方 60%（0~1152 px，中心 576.0 px）纯净纸面 + 下方 40% 基准 / ≤ 45%（y ≥ 1056 px）实景硬红线满出血艺术画面（无白边）；v2.19 自动精确测算画作实际高度占比与正文末行净间距。
- 舒朗书卷字号与字距：
  主标题 `72.0 px`（字距 `+8.0 px`）、副标题 `40.0 px`（字距 `+5.0 px`）、正文 `52.0 px`（字距 `+5.0 px`）；
  行距 `1U = 91.0 px`（1.75×），上下阕空行 `0.5U = 45.5 px`（基线差 `1.5U = 136.5 px`），标题至正文首行 `1.7U = 154.7 px`。
- 严格三色体系：正文/主标题暖炭墨 `#26211D`、副标题暖褐 `#685D52`、竖线与重点高亮统一印泥朱砂红 `#A62C2B`。
- 重点标注统一：`[...]` 与 `{...}` 统一转为朱砂红 `#A62C2B` 直接变字色，取消小黄标；版画版不输出署名以保持留白纯净。
- 主副标题逻辑：去装饰横线、去书签底条；单行上限放宽至 `<= 9 字`（超长自动回退无底框居中第二行）；
  朱砂小竖线固定宽 `3.5 px` × 高 `32.0 px`（0.80×40 px），左右两端按真实墨迹严格对称各 `24.0 px`；
  竖线与副标题相对主标题垂直中轴微下沉 `4.5 px`（`header_optical_sink_px`），沉稳贴合中文横排阅读重心。
- 水平排版：支持 `auto` / `center` / `block` / `left` / `flow`（长调与乐府流式左对齐段排：锁死 `19` 字版心宽 ~`1078 px`、左右边距各 ~`181 px`，并启用出版级行尾标点悬挂避头规则，整块居中仅按 19 字正文格对齐）。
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
    "art_hard_limit_ratio": 0.45,   # 实景主体最高点硬红线 <= 45%（y >= 1056 px）
    "safe_check_top_px": 80,        # 自动红线体检上界
    "safe_check_bottom_px": 1056,   # 自动红线体检下界（45% 硬红线）
    "paper_lock": "clean",          # 纸底自动锁色模式："clean"（上方纯净无暗斑+交界祛灰晕，默认最优）| "grain"（保留纸纹）| "solid"（纯平锁死）| "off"
    "paper_lock_feather_end_px": 1344,  # 纸底锁色纵向羽化止点（画布 70% 处平滑淡出，防画面交界硬边）
    "paper_min_text_gap_px": 100.0, # 正文末行墨迹下缘与画作顶缘的最低呼吸留白
    "title_px": 72.0,
    "sub_px": 40.0,
    "body_px": 52.0,
    "title_tracking_px": 8.0,       # 主标题字距
    "sub_tracking_px": 5.0,         # 副标题字距
    "body_tracking_px": 5.0,        # 正文字距（避免浅纸小字发挤）
    "line_height": 1.75,            # 1U = 52.0 × 1.75 = 91.0 px（精确整数）
    "empty_line_ratio": 0.5,        # 上下阕空行 0.5U = 45.5 px（上下阕基线差 1.5U = 136.5 px）
    "title_to_body_u": 1.7,         # 标题基线 -> 正文首行基线 = 1.7U = 154.7 px（匹配 52px 正文比例）
    "inline_max_chars": 9,          # <= 9 字单行，> 9 字自动回退无底框居中第二行
    "bar_width_px": 3.5,
    "bar_height_px": 32.0,          # 固定高 0.80 × 40 px，0.00 px 漂移
    "bar_gap_px": 24.0,             # 竖线左右严格对称各 24.0 px（按真实墨迹边缘量取）
    "two_line_sub_gap_px": 22.0,    # 超长副标题回退双行时：主标题墨迹下缘 -> 副标题墨迹上缘
    "header_optical_sink_px": 4.5,  # 竖线与副标题相对主标题垂直中轴的视觉微下沉量
    "flow_max_chars": 19,           # 长调/乐府流式段排（body_align="flow"）每行固定格数（版心 ~1078 px）
}

_SUB_CLEAN_RE = re.compile(r"[\s·•、，。,.!?！？：:；;—\-—()（）《》「」『』“”‘’\"']+")
_NO_LINE_START = set("，。？！、；：”’》）】,.!?;:")


def _hex_to_rgb(hex_str):
    s = hex_str.strip().lstrip("#")
    return np.array([int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)], dtype=np.float32)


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


def _wrap_flow_paragraphs(texts, accents, max_chars=19):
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


def _calibrate_paper_ground(arr_rgb, src_paper_rgb, target_rgb, mode="clean", safe_bottom_px=1056, feather_end_px=1344):
    """将底图上方纸面精准校准至目标色值（默认 #F4EFE6），并在画作交界处无缝羽化融边。

    - mode="clean": 自适应逐列检测画作顶缘，将上方留白区及交界处浅灰暗斑/水晕完全校平为纯净纯色 target_rgb，
      并在画作实体边缘平滑过渡，零损伤盲压浮雕阴影与矿物肌理（v2.19 最优默认）。
    - mode="grain": 仅平移纸底均值至精确 target_rgb，保留原图宣纸颗粒感。
    - mode="solid": 固定纵深上方纸面收敛为纯色 target_rgb。
    - mode="off": 保持原图色彩不变。
    """
    if mode == "off":
        return arr_rgb

    h, w, _ = arr_rgb.shape
    dist = np.linalg.norm(arr_rgb - src_paper_rgb[None, None, :], axis=2)

    if mode == "clean":
        # 自适应平场匀光 + 纯净纸底校平（无横向切线、无残留灰晕、零损伤盲压浮雕与矿物边缘）
        # 1. 在画布上方 0..1550 px 范围内，识别所有属于「纸面/浅灰暗斑/交界水晕」的低饱和近纸色像素
        from PIL import ImageFilter
        # 计算像素到原纸底的色差，以及像素自身饱和度（真实颜料有明显色相，纸面暗斑/水晕低饱和）
        chroma = np.max(arr_rgb, axis=2) - np.min(arr_rgb, axis=2)
        src_chroma = float(np.max(src_paper_rgb) - np.min(src_paper_rgb))
        chroma_diff = np.abs(chroma - src_chroma)
        # 仅在上方及交界区域（y < 1520）做平场估计，彻底避开底部主体
        ys = np.arange(h, dtype=np.float32)[:, None]
        m_y_zone = np.clip(1.0 - (ys - 1380.0) / 160.0, 0.0, 1.0)

        # 归一化卷积（大半径平场光照场）：只用纯纸面像素估计每一点的真实纸底亮度/色偏
        paper_seed = ((dist < 26.0) & (chroma_diff < 10.0)).astype(np.float32) * m_y_zone
        # 下采样 4x 加速大半径高斯模糊（等价于原图 radius=64 px 平场），完全平滑零锯齿
        sw, sh = max(w // 4, 1), max(h // 4, 1)
        def _blur4(mat_2d_or_3d, rad=16):
            if mat_2d_or_3d.ndim == 2:
                im_m = Image.fromarray(np.clip(mat_2d_or_3d * 255.0, 0, 255).astype(np.uint8), mode="L")
                im_m = im_m.resize((sw, sh), Image.BILINEAR).filter(ImageFilter.GaussianBlur(radius=rad))
                im_m = im_m.resize((w, h), Image.BILINEAR)
                return np.asarray(im_m, dtype=np.float32) / 255.0
            else:
                im_m = Image.fromarray(np.clip(mat_2d_or_3d, 0, 255).astype(np.uint8), mode="RGB")
                im_m = im_m.resize((sw, sh), Image.BILINEAR).filter(ImageFilter.GaussianBlur(radius=rad))
                im_m = im_m.resize((w, h), Image.BILINEAR)
                return np.asarray(im_m, dtype=np.float32)

        w_blur = _blur4(paper_seed, rad=16)
        weighted_img = arr_rgb * paper_seed[:, :, None]
        img_blur = _blur4(weighted_img, rad=16)
        local_paper = np.where(
            w_blur[:, :, None] > 0.05,
            img_blur / np.maximum(w_blur[:, :, None], 1e-4),
            src_paper_rgb[None, None, :],
        )

        # 2. 先用局域平场将全图纸底的暗斑、暗角与交界水晕统一拉平到精确 target_rgb
        dist_local = np.linalg.norm(arr_rgb - local_paper, axis=2)
        m_flat = np.clip(1.0 - (dist_local - 14.0) / 22.0, 0.0, 1.0) * m_y_zone
        leveled = arr_rgb + (target_rgb[None, None, :] - local_paper) * m_flat[:, :, None]

        # 3. 对已经拉平的纯纸面像素（无实体笔触/浮雕的高频杂点）收敛至绝对纯净的 target_rgb
        #    用极小局部高频差（radius=3）区分「空白纸面」与「浮雕/纤维/颜料边缘」，绝不抹平浮雕微影
        pil_lv = Image.fromarray(np.clip(np.round(leveled), 0, 255).astype(np.uint8), mode="RGB")
        lv_blur = np.asarray(pil_lv.filter(ImageFilter.GaussianBlur(radius=3)), dtype=np.float32)
        hi_detail = np.linalg.norm(leveled - lv_blur, axis=2)
        dist_target = np.linalg.norm(leveled - target_rgb[None, None, :], axis=2)

        # 纯纸面判定：色差 < 12 且局部高频细节 < 5.5 -> 平滑收敛为纯色 target_rgb
        m_pure = (
            np.clip(1.0 - (dist_target - 7.0) / 9.0, 0.0, 1.0)
            * np.clip(1.0 - (hi_detail - 3.5) / 4.0, 0.0, 1.0)
            * m_y_zone
        )
        out = leveled * (1.0 - m_pure[:, :, None]) + target_rgb[None, None, :] * m_pure[:, :, None]
        return np.clip(out, 0.0, 255.0)

    # 纸面相似度软遮罩：与原纸色差 <= 12 为纯纸面(1.0)，>= 38 为实体画作(0.0)，中间平滑过渡
    m_color = np.clip(1.0 - (dist - 12.0) / 26.0, 0.0, 1.0)

    # 纵向权重：文字区(0..safe_bottom_px) 全权重 1.0，至 feather_end_px 平滑衰减至 0.0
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


def prepare_artwork_bg(image_path, base_dir="", wb_cfg=None, text_ink_bottom=None):
    """将底图按 3:4 无变形居中裁切并缩放到精确 1440×1920，执行纸底锁色校准与精确画高红线体检。"""
    p = image_path
    if not os.path.isabs(p) and base_dir:
        p = os.path.join(base_dir, p)
    if not os.path.exists(p):
        raise FileNotFoundError(f"找不到版画底图：{p}")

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
    top_sample = arr[20:120, 80:tw - 80, :]
    src_paper_rgb = np.median(top_sample.reshape(-1, 3), axis=0)

    # 1. 精确测算画作最高点与占比（在校准前按原纸色测算，避免误判淡色背景）
    y_s = int(WOODBLOCK["safe_check_top_px"])
    y_e = int(WOODBLOCK["safe_check_bottom_px"])
    diff_full = np.linalg.norm(arr - src_paper_rgb[None, None, :], axis=2)
    art_top_y = th
    for y in range(y_s, th):
        if float(np.mean(diff_full[y, 60:tw - 60] > 22.0)) > 0.008:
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
            f"底图画作实际高度占比 {art_pct:.1f}%（顶缘 y={art_top_y} px），超过 {limit_pct:.0f}% 实景红线（y={y_e} px）{gap_msg}；"
            f"若非淡色几何大圆/轻雾等背景氛围破界，建议压回 40%～45% 内"
        )

    # 2. v2.19 纸底自动锁色校准（消除生图模型跨卡色偏）
    lock_mode = str(wb_cfg.get("paper_lock", WOODBLOCK["paper_lock"])).strip().lower()
    if lock_mode not in ("clean", "grain", "solid", "off"):
        lock_mode = "clean"
    target_hex = str(wb_cfg.get("bg", WOODBLOCK["bg"])).strip()
    target_rgb = _hex_to_rgb(target_hex)
    feather_end = int(wb_cfg.get("paper_lock_feather_end_px", WOODBLOCK["paper_lock_feather_end_px"]))

    arr_out = _calibrate_paper_ground(
        arr, src_paper_rgb, target_rgb,
        mode=lock_mode, safe_bottom_px=y_e, feather_end_px=feather_end,
    )
    im_out = Image.fromarray(np.round(arr_out).astype(np.uint8), mode="RGB").convert("RGBA")
    return im_out, warnings
