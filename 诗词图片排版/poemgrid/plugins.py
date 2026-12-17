"""视觉插件模块（v2.14：主打宋画工笔白描配画 baimiao，支持天地双势多层叠合与亚像素 93.34 px 锚定；ornament / watermark / marginalia / line_boxes 均已封存，代码保留但不默认调用）。

本模块包含两大独立插件功能（默认均关闭，底色固定为纯粹实色，按需在配置中引用启用）：
1. 插件一：背景装帧异化插件（二合一整体方案：大字藏锋右下角对称底字 + 右上角固定 40×140 px 装饰角标，默认 bamboo_moon 瘦竹新月）
2. 插件二：正文选中底衬插件（`<...>` 宋词次重点短句“18% 浅金底衬 + 70% 底边虚线”高亮）

详细规范与精确矢量坐标见《视觉插件说明.md》。
"""

from . import template as T
from .glyphs import PUNCT

# ==============================================================================
# 插件一：背景装帧异化插件（二合一：大字藏锋对称底字 + 右上角固定角标/眉批）
# ==============================================================================

# 1.1 「大字藏锋」右下角超大尺度对称核心字暗纹
WATERMARK = {
    "color": "#FFFFFF",
    "opacity": 0.040,           # 4.0% 极低不透明度纯白暗纹
    "size_px": 1080.0,          # 字号 1080 px（占画布宽 1440 px 的 75%，1x 为 931.5）
    "right_margin_px": 8.99,    # 墨迹右缘距画布右边界留白（对应「春」字 x_origin = 390.0 px，墨迹右缘 1431.01 px）
    "bottom_margin_px": 70.75,  # 墨迹下缘距画布底边界留白（对应「春」字 baseline = 1748.0 px，墨迹下缘 1849.25 px）
}

# 1.2 右上角固定尺寸纯装饰角标（v2.2 固定 40×140 px 槽位，默认 bamboo_moon 瘦竹新月）
ORNAMENT = {
    "style": "bamboo_moon",     # 默认风格：瘦竹新月（可选：bamboo_moon / willow）
    "width_px": 40.0,           # 固定槽位宽度 40.00 px
    "height_px": 140.0,         # 固定槽位高度 140.00 px
    "color": "#F9C06A",         # 全图唯一暖金色值
    "opacity": 0.400,           # 统一不透明度 40.0%（v2.6 由 35.0% 微调至 40.0%，兼顾红底清晰度与克制感）
    "frame_width_px": 1.0,      # 直角外框线宽 1.0 px
    # 位置固定：右缘对齐主右轴 x_right = 1440 - x0 = 1346.66 px，顶缘对齐 y_top = x0 = 93.34 px
}

# 1.3 「水印词序」右上角竖排古籍眉批词谱 + 界栏竖线（兼容保留）
MARGINALIA = {
    "color": "#F9C06A",
    "text_opacity": 0.250,
    "line_opacity": 0.250,
    "line_width_px": 1.0,
    "size_px": 25.0,
    "size_1x": 21.5625,
    "step_ratio": 1.36,
    "col_step_px": 40.0,
    "y0_px": 150.0,
    "pad_ink_px": 6.0,
    "cjk_mid_upm": 348.0,
}

# ==============================================================================
# 插件二：正文选中底衬插件（<...> 次重点句浅金底衬 + 底边虚线）
# ==============================================================================
LINE_BOX = {
    "color": "#F9C06A",
    "opacity": 0.180,           # 18.0% 浅金底衬（v2.2 适配统一红底 #900202，置于白字下方，白字保持纯白锐利）
    "pad_x_1x": 8.5,            # 左右边距复用副标题底块的 8.5（1x）= 9.8551 px
    "pad_y_px": 6.0,            # 上下边距（输出像素）：在 1 em 内容框（80 px）上下各扩 6.0 px，总高 92.0 px
    "rx_px": 4.0,               # 圆角半径（输出像素）
    "dash_opacity": 0.700,      # 底边暖金虚线不透明度 70.0%（与宋词副标题底块 70% 统一）
    "dash_width_px": 1.6,       # 底边暖金虚线线宽（输出像素）
    "dasharray": "5 5",         # 底边虚线步进（5 px 实线 + 5 px 间隔）
}


def build_line_boxes(font, lines, boxeds, body_size):
    """构建插件二（<...> 次重点句浅金底衬与底边虚线）布局。"""
    lb_cfg = LINE_BOX
    pad_x = lb_cfg["pad_x_1x"] * T.S
    pad_y = lb_cfg["pad_y_px"]
    k_body = body_size / font.upm
    out = []
    for i, (line, bcols) in enumerate(zip(lines, boxeds)):
        if not bcols:
            continue
        cols_sorted = sorted(bcols)
        g_first = line["glyphs"][cols_sorted[0]]
        g_last = line["glyphs"][cols_sorted[-1]]
        left_edge = g_first["cell"][0]
        right_edge = g_last["ink"][2] if (PUNCT.search(g_last["ch"]) and g_last["ink"]) else g_last["cell"][1]
        box_x = left_edge - pad_x
        box_w = (right_edge - left_edge) + 2 * pad_x
        box_y = line["baseline"] - font.ascent * k_body - pad_y
        box_h = (font.ascent - font.descent) * k_body + 2 * pad_y
        out.append(dict(
            row=i, cols=cols_sorted,
            text="".join(line["glyphs"][c]["ch"] for c in cols_sorted),
            x=box_x, y=box_y, w=box_w, h=box_h,
            color=lb_cfg["color"], opacity=lb_cfg["opacity"], rx=lb_cfg["rx_px"],
            dash_opacity=lb_cfg["dash_opacity"], dash_width=lb_cfg["dash_width_px"],
            dasharray=lb_cfg["dasharray"],
        ))
    return out


def build_watermark(font, wm_cfg):
    """构建插件一之「大字藏锋」右下角超大尺度对称核心字暗纹布局。"""
    if not wm_cfg:
        return None
    if isinstance(wm_cfg, str):
        ch = wm_cfg.strip()
        cfg = WATERMARK
    elif isinstance(wm_cfg, dict):
        ch = str(wm_cfg.get("char", "")).strip()
        cfg = {**WATERMARK, **wm_cfg}
    else:
        return None
    if not ch:
        return None
    size = float(cfg["size_px"])
    k = size / font.upm
    g = font.glyph(ch)
    if "x_px" in cfg and "baseline_px" in cfg:
        x_orig = float(cfg["x_px"])
        base_y = float(cfg["baseline_px"])
    else:
        ink_right_target = T.OUT_W - float(cfg["right_margin_px"])
        ink_bot_target = T.OUT_H - float(cfg["bottom_margin_px"])
        x_orig = ink_right_target - g["xmax"] * k
        base_y = ink_bot_target + g["ymin"] * k
    return dict(
        ch=ch, size=size, x=x_orig, baseline=base_y,
        color=cfg["color"], opacity=float(cfg["opacity"]),
        ink=(x_orig + g["xmin"] * k, base_y - g["ymax"] * k,
             x_orig + g["xmax"] * k, base_y - g["ymin"] * k),
    )


def build_ornament(orn_cfg, x0):
    """构建插件一之右上角固定 40×140 px 纯装饰角标（v2.2）。
    槽位位置恒定：x in [x_right - 40, x_right] (1306.66..1346.66 px), y in [y_top, y_top + 140] (93.34..233.34 px)。
    内置矢量路径完全确定，保证每次出图像素级一致。
    """
    if not orn_cfg:
        return None
    if isinstance(orn_cfg, bool):
        cfg = ORNAMENT
    elif isinstance(orn_cfg, str):
        cfg = {**ORNAMENT, "style": orn_cfg.strip().lower()}
    elif isinstance(orn_cfg, dict):
        cfg = {**ORNAMENT, **orn_cfg}
    else:
        return None

    style = cfg["style"]
    w = float(cfg["width_px"])
    h = float(cfg["height_px"])
    half_fw = float(cfg["frame_width_px"]) / 2.0
    # v2.13：整体向左下微移半线宽（-0.50, +0.50 px），使含 1.0 px 描边的外沿墨迹严格三边等距 93.34 px
    xr = T.OUT_W - x0 - half_fw   # 1346.1602 px（外沿墨迹 = 1346.6602 px）
    yt = x0 + half_fw             # 93.8398 px（外沿墨迹 = 93.3398 px）
    xl = xr - w                   # 1306.1602 px
    yb = yt + h                   # 233.8398 px

    # 外框直角 L 线：从 (xl, yt) -> (xr, yt) -> (xr, yb)
    frame_d = f"M {xl:.4f} {yt:.4f} L {xr:.4f} {yt:.4f} L {xr:.4f} {yb:.4f}"
    strokes = []
    fills = []

    if style == "bamboo_moon":
        # 1. 三节微斜瘦竹竿（自右上微斜向左下，总斜移 4.5 px；三节比例 32 : 35 : 35）
        bx = xr - 10.1
        strokes.append((
            f"M {bx:.4f} {yt + 22.0:.4f} L {bx - 1.4:.4f} {yt + 54.0:.4f} "
            f"M {bx - 1.4:.4f} {yt + 57.0:.4f} L {bx - 2.9:.4f} {yt + 92.0:.4f} "
            f"M {bx - 2.9:.4f} {yt + 95.0:.4f} L {bx - 4.5:.4f} {yb - 10.0:.4f}",
            1.20,
        ))
        # 2. 两道竹节横刻
        strokes.append((
            f"M {bx - 3.9:.4f} {yt + 55.5:.4f} L {bx + 1.1:.4f} {yt + 55.5:.4f} "
            f"M {bx - 5.4:.4f} {yt + 93.5:.4f} L {bx - 0.4:.4f} {yt + 93.5:.4f}",
            1.10,
        ))
        # 3. 偏心双弧透视弦月（外弧 r=8.5, 内弧 r=7.2 向右上偏移 (3.8, -2.2)）
        mx, my = xl + 12.9, yt + 22.0
        # 用精确 SVG 圆弧指令 (A rx ry x_rot large_arc sweep x y) 还原 Cairo arc/arc_negative
        # 外弧：-0.35*pi (-63°) 到 +0.75*pi (+135°), 顺时针 sweep=1, large_arc=1 (198° > 180°)
        # 起点 (mx + 8.5*cos(-63°), my + 8.5*sin(-63°)), 终点 (mx + 8.5*cos(135°), my + 8.5*sin(135°))
        import math
        o_r = 8.5
        i_r = 7.2
        imx, imy = mx + 3.8, my - 2.2
        ox0, oy0 = mx + o_r * math.cos(-0.35 * math.pi), my + o_r * math.sin(-0.35 * math.pi)
        ox1, oy1 = mx + o_r * math.cos(0.75 * math.pi), my + o_r * math.sin(0.75 * math.pi)
        ix0, iy0 = imx + i_r * math.cos(0.72 * math.pi), imy + i_r * math.sin(0.72 * math.pi)
        ix1, iy1 = imx + i_r * math.cos(-0.32 * math.pi), imy + i_r * math.sin(-0.32 * math.pi)
        moon_d = (
            f"M {ox0:.4f} {oy0:.4f} "
            f"A {o_r:.4f} {o_r:.4f} 0 1 1 {ox1:.4f} {oy1:.4f} "
            f"L {ix0:.4f} {iy0:.4f} "
            f"A {i_r:.4f} {i_r:.4f} 0 1 0 {ix1:.4f} {iy1:.4f} Z"
        )
        fills.append(moon_d)
        # 4. 两片竹节尖叶
        fills.append(
            f"M {bx - 1.9:.4f} {yt + 55.5:.4f} "
            f"C {bx - 13.9:.4f} {yt + 52.0:.4f} {bx - 21.9:.4f} {yt + 59.0:.4f} {bx - 27.9:.4f} {yt + 70.0:.4f} "
            f"C {bx - 17.9:.4f} {yt + 64.0:.4f} {bx - 9.9:.4f} {yt + 59.0:.4f} {bx - 1.9:.4f} {yt + 55.5:.4f} Z"
        )
        fills.append(
            f"M {bx - 3.5:.4f} {yt + 93.5:.4f} "
            f"C {bx - 15.0:.4f} {yt + 91.0:.4f} {bx - 22.0:.4f} {yt + 99.0:.4f} {bx - 26.0:.4f} {yt + 111.0:.4f} "
            f"C {bx - 17.0:.4f} {yt + 104.0:.4f} {bx - 10.0:.4f} {yt + 98.0:.4f} {bx - 3.5:.4f} {yt + 93.5:.4f} Z"
        )
    elif style == "willow":
        strokes.append((
            f"M {xr - 8.5:.4f} {yt + 12.0:.4f} "
            f"C {xr - 11.5:.4f} {yt + 44.0:.4f} {xr - 16.5:.4f} {yt + 82.0:.4f} {xr - 24.5:.4f} {yt + 122.0:.4f}",
            1.20,
        ))
        fills.extend([
            (f"M {xr - 10.8:.4f} {yt + 28.0:.4f} "
             f"C {xr - 19.0:.4f} {yt + 31.0:.4f} {xr - 24.5:.4f} {yt + 39.5:.4f} {xr - 28.5:.4f} {yt + 50.0:.4f} "
             f"C {xr - 21.5:.4f} {yt + 43.0:.4f} {xr - 15.5:.4f} {yt + 35.5:.4f} {xr - 10.8:.4f} {yt + 28.0:.4f} Z"),
            (f"M {xr - 13.6:.4f} {yt + 48.0:.4f} "
             f"C {xr - 23.5:.4f} {yt + 53.0:.4f} {xr - 30.5:.4f} {yt + 66.0:.4f} {xr - 35.5:.4f} {yt + 82.0:.4f} "
             f"C {xr - 27.0:.4f} {yt + 71.0:.4f} {xr - 19.5:.4f} {yt + 59.0:.4f} {xr - 13.6:.4f} {yt + 48.0:.4f} Z"),
            (f"M {xr - 17.5:.4f} {yt + 72.0:.4f} "
             f"C {xr - 21.0:.4f} {yt + 84.0:.4f} {xr - 21.5:.4f} {yt + 98.0:.4f} {xr - 19.0:.4f} {yt + 114.0:.4f} "
             f"C {xr - 16.0:.4f} {yt + 100.0:.4f} {xr - 15.8:.4f} {yt + 85.0:.4f} {xr - 17.5:.4f} {yt + 72.0:.4f} Z"),
            (f"M {xr - 20.5:.4f} {yt + 90.0:.4f} "
             f"C {xr - 28.5:.4f} {yt + 98.0:.4f} {xr - 33.0:.4f} {yt + 113.0:.4f} {xr - 35.0:.4f} {yt + 130.0:.4f} "
             f"C {xr - 28.5:.4f} {yt + 117.0:.4f} {xr - 23.5:.4f} {yt + 103.0:.4f} {xr - 20.5:.4f} {yt + 90.0:.4f} Z"),
        ])
    else:
        raise ValueError(f"不认识的装饰角标风格：{style}（支持 bamboo_moon / willow）")

    return dict(
        style=style, x=xl, y=yt, w=w, h=h, x_right=xr, y_bot=yb,
        color=cfg["color"], opacity=float(cfg["opacity"]),
        frame_width_px=float(cfg["frame_width_px"]),
        frame_d=frame_d, strokes=strokes, fills=fills,
    )


def build_marginalia(font, marg_cfg, x0):
    """构建右上角「水印词序」竖排词谱眉批 + 界栏竖线布局（兼容保留）。"""
    if not marg_cfg:
        return None
    if isinstance(marg_cfg, list):
        cols_text = [str(c) for c in marg_cfg if str(c).strip()]
        cfg = MARGINALIA
    elif isinstance(marg_cfg, dict):
        cols_text = [str(c) for c in marg_cfg.get("columns", []) if str(c).strip()]
        cfg = {**MARGINALIA, **marg_cfg}
    else:
        return None
    if not cols_text:
        return None

    size_px = float(cfg.get("size_px", cfg["size_1x"] * T.S))
    step_px = float(cfg.get("step_px", size_px * cfg["step_ratio"]))
    col_step_px = float(cfg["col_step_px"])
    y0_px = float(cfg["y0_px"])
    pad_ink_px = float(cfg["pad_ink_px"])
    x_right = float(cfg.get("x_right_px", T.OUT_W - x0))

    k = size_px / font.upm
    g00 = font.glyph(cols_text[0][0])
    base_0 = y0_px + font.ascent * k
    y_ref_top = base_0 - g00["ymax"] * k
    std_cjk_mid = float(cfg["cjk_mid_upm"]) * k

    columns_data = []
    for m, text in enumerate(cols_text):
        line_x = x_right - m * col_step_px
        col_cx = line_x - (col_step_px / 2.0)
        gm0 = font.glyph(text[0])
        base_m0 = y_ref_top + gm0["ymax"] * k

        glyphs = []
        for i, ch in enumerate(text):
            g = font.glyph(ch)
            base_i = base_m0 + i * step_px
            gx = col_cx - (g["xmin"] + g["xmax"]) / 2.0 * k
            if ch == "·":
                gy = (base_i - std_cjk_mid) + (g["ymin"] + g["ymax"]) / 2.0 * k
            else:
                gy = base_i
            ink_top_i = gy - g["ymax"] * k
            ink_bot_i = gy - g["ymin"] * k
            glyphs.append(dict(
                ch=ch, x=gx, y=gy, size=size_px,
                ink_top=ink_top_i, ink_bot=ink_bot_i,
                ink_left=gx + g["xmin"] * k, ink_right=gx + g["xmax"] * k,
            ))

        col_ink_top = glyphs[0]["ink_top"]
        col_ink_bot = glyphs[-1]["ink_bot"]
        line_top = col_ink_top - pad_ink_px
        line_bot = col_ink_bot + pad_ink_px
        columns_data.append(dict(
            index=m + 1, text=text, cx=col_cx, line_x=line_x,
            ink_top=col_ink_top, ink_bot=col_ink_bot,
            line_top=line_top, line_bot=line_bot,
            top_overhang=col_ink_top - line_top,
            bot_overhang=line_bot - col_ink_bot,
            glyphs=glyphs,
        ))

    return dict(
        x_right=x_right, y_ref_top=y_ref_top,
        size_px=size_px, step_px=step_px, col_step_px=col_step_px, pad_ink_px=pad_ink_px,
        color=cfg["color"], text_opacity=float(cfg["text_opacity"]),
        line_opacity=float(cfg["line_opacity"]), line_width_px=float(cfg["line_width_px"]),
        columns=columns_data,
    )


# ---------------- 宋画配画与暗房单色显影无损叠合（v2.18：支持白底白描与黑底光学实景双模式） ----------------
BAIMIAO = {
    "mode": "ink_white_bg",   # "ink_white_bg"（白底黑墨反相提Alpha）或 "darkroom_luma"（纯黑底银白实景暗房亮度显影）
    "color": "#FFFFFF",       # 主色纯白（允许在 #FFFFFF 与 #F9C06A 间按画面明暗层次自由调节透明度）
    "opacity": 0.80,          # 白描主笔触推荐 0.65~0.85；darkroom_luma 底部实景推荐 0.52~0.68
    "anchor": "top",          # "top"（上方主景）、"bottom"（下方衬景）或 "free"（全画布自由穿插）
    "top_px": 93.34,          # anchor="top" 时上缘天头基准线（严格对齐 x0 = 93.34 px）
    "bottom_px": 93.34,       # anchor="bottom" 时默认距底边距（93.34 px）；bleed_bottom=True 时直接贴底 1920 px
    "height_px": 600,         # 目标渲染高度（也可指定 width_px）
    "width_px": None,         # 可选：按宽定高（底部横幅远景常用，如 1440 全宽出血）
    "bleed_right": True,      # 右侧出血至 1440 px；False 时默认收于主右轴 1346.66 px（或由 right_px / left_px 指定）
    "bleed_bottom": False,    # anchor="bottom" 且为 True 时直接从画布最底缘 1920 px 出血
    "left_px": None,          # 可选：显式指定左缘 x 坐标
    "right_px": None,         # 可选：显式指定右缘距画布右边距离
    "boost": 1.28,            # ink_white_bg 缩图后细线亮度微补系数；darkroom_luma 默认自动按 1.0 处理
    # v2.18 darkroom_luma 暗房显影可选参数：
    "black_floor": 12.0,      # 黑场截断阈值（Rec.601 灰阶 <= 该值归零，剥离暗部底噪防污染 #900202）
    "gamma": 0.90,            # 亮度映射伽马指数（<1 提亮暗部纹理，>1 压暗中灰增强高光反差）
    "crop_watermark": 0.0,    # 底部/右侧按比例裁边去角标（如 0.045 表示各裁去 4.5%）
    "crop_to_content": None,  # None 时 ink_white_bg=True、darkroom_luma=False
    "top_feather_px": 0,      # 可选顶部柔化渐隐高度（如云海/烟霞设 24，平齐水天线设 0）
    "level_horizon_row": None,# 可选：缩放后严格置零该行以上像素，防止高光溢出破坏水平线 0px 平齐
}


def _apply_single_baimiao(base_img, baimiao_cfg, x0=93.34, base_dir=".", opacity_scale=1.0):
    import os
    import numpy as np
    from PIL import Image
    from scipy import ndimage

    cfg = dict(BAIMIAO)
    if isinstance(baimiao_cfg, str):
        cfg["image"] = baimiao_cfg
    elif isinstance(baimiao_cfg, dict):
        cfg.update(baimiao_cfg)
    img_path = cfg.get("image")
    if not img_path:
        return base_img
    if not os.path.isabs(img_path):
        img_path = os.path.normpath(os.path.join(base_dir, img_path))
    if not os.path.exists(img_path):
        raise FileNotFoundError(f"找不到配画文件：{img_path}")

    mode = str(cfg.get("mode", "ink_white_bg")).lower()
    art = Image.open(img_path).convert("L")
    cw = float(cfg.get("crop_watermark", 0.0) or 0.0)
    if cw > 0.0 and cw < 0.25:
        aw0, ah0 = art.size
        art = art.crop((0, 0, int(round(aw0 * (1.0 - cw))), int(round(ah0 * (1.0 - cw)))))
    aw, ah = art.size
    arr_g = np.asarray(art, dtype=np.float32)

    if mode == "darkroom_luma":
        bf = float(cfg.get("black_floor", 12.0))
        gm = float(cfg.get("gamma", 0.90))
        ink_raw = np.clip((arr_g - bf) / max(1.0, 255.0 - bf), 0.0, 1.0)
        ink_raw = np.power(ink_raw, gm)
        do_crop = cfg.get("crop_to_content")
        if do_crop is None:
            do_crop = False
    else:
        ink_raw = np.clip((244.0 - arr_g) / 195.0, 0.0, 1.0)
        ink_raw = np.power(ink_raw, 0.78)
        do_crop = cfg.get("crop_to_content")
        if do_crop is None:
            do_crop = True

    if do_crop:
        ys, xs = np.where(ink_raw > 0.08)
        if len(ys) == 0:
            return base_img
        y_min, y_max = int(ys.min()), int(ys.max()) + 1
        x_min = int(xs.min())
        x_max = aw if cfg.get("bleed_right", True) else int(xs.max()) + 1
        ink_crop = ink_raw[y_min:y_max, x_min:x_max]
    else:
        ink_crop = ink_raw

    if cfg.get("width_px") and cfg.get("height_px") and isinstance(baimiao_cfg, dict) and ("width_px" in baimiao_cfg and "height_px" in baimiao_cfg):
        target_w = int(round(float(cfg["width_px"])))
        target_h = int(round(float(cfg["height_px"])))
    elif cfg.get("width_px"):
        target_w = int(round(float(cfg["width_px"])))
        target_h = int(round(target_w * ink_crop.shape[0] / ink_crop.shape[1]))
    else:
        target_h = int(round(float(cfg.get("height_px", BAIMIAO["height_px"]))))
        target_w = int(round(target_h * ink_crop.shape[1] / ink_crop.shape[0]))

    if cfg.get("left_px") is not None:
        paste_x = float(cfg["left_px"])
    else:
        if cfg.get("right_px") is not None:
            right_anchor = T.OUT_W - float(cfg["right_px"])
        else:
            right_anchor = float(T.OUT_W) if cfg.get("bleed_right", True) else float(T.OUT_W - x0)
        if cfg.get("anchor", "top") == "top" and right_anchor - target_w < x0:
            target_w = int(round(right_anchor - x0))
            target_h = int(round(target_w * ink_crop.shape[0] / ink_crop.shape[1]))
        paste_x = right_anchor - target_w

    if cfg.get("anchor", "top") == "bottom":
        if cfg.get("bleed_bottom", False):
            paste_y = float(T.OUT_H - target_h)
        else:
            paste_y = float(T.OUT_H) - float(cfg.get("bottom_px", x0)) - target_h
    elif cfg.get("anchor") == "free" and cfg.get("center_y_px") is not None:
        paste_y = float(cfg["center_y_px"]) - target_h / 2.0
    else:
        paste_y = float(cfg.get("top_px", x0))

    im_m = Image.fromarray((ink_crop * 255.0).astype(np.uint8), mode="L").resize((target_w, target_h), Image.Resampling.LANCZOS)
    default_boost = 1.0 if mode == "darkroom_luma" else 1.28
    user_boost = float(baimiao_cfg["boost"]) if (isinstance(baimiao_cfg, dict) and "boost" in baimiao_cfg) else default_boost
    a = np.clip((np.asarray(im_m, dtype=np.float32) / 255.0) * user_boost, 0.0, 1.0)

    if mode == "darkroom_luma":
        h_row = cfg.get("level_horizon_row")
        if h_row is not None:
            h_idx = max(0, min(target_h, int(h_row)))
            a[:h_idx, :] = 0.0
        tf = int(cfg.get("top_feather_px", 0) or 0)
        if tf > 0 and tf < target_h:
            ramp = np.linspace(0.0, 1.0, tf, dtype=np.float32)[:, None]
            a[:tf, :] *= ramp

    # v2.14：亚像素平移确保 93.34 px 等小数锚点精确生效（整数坐标直接零插值贴合，保 0px 平齐）
    ix, iy = int(np.floor(paste_x)), int(np.floor(paste_y))
    fx, fy = paste_x - ix, paste_y - iy
    if abs(fx) < 1e-4 and abs(fy) < 1e-4:
        shifted = a
        paste_ox, paste_oy = ix, iy
    else:
        pad_a = np.pad(a, ((1, 2), (1, 2)), mode="constant", constant_values=0.0)
        shifted = np.clip(ndimage.shift(pad_a, shift=(fy, fx), order=1, mode="constant", cval=0.0), 0.0, 1.0)
        paste_ox, paste_oy = ix - 1, iy - 1
    sh, sw = shifted.shape

    hex_c = str(cfg.get("color", "#FFFFFF")).lstrip("#")
    rgb = tuple(int(hex_c[i:i+2], 16) for i in (0, 2, 4))
    rgba = np.zeros((sh, sw, 4), dtype=np.uint8)
    rgba[:, :, 0:3] = rgb
    eff_op = float(cfg.get("opacity", 0.80)) * float(opacity_scale)
    rgba[:, :, 3] = np.clip(shifted * eff_op * 255.0, 0, 255).astype(np.uint8)

    ov = Image.new("RGBA", base_img.size, (0, 0, 0, 0))
    ov.paste(Image.fromarray(rgba, mode="RGBA"), (paste_ox, paste_oy))
    return Image.alpha_composite(base_img.convert("RGBA"), ov).convert("RGB")


def apply_baimiao_overlay(base_img, baimiao_cfg, x0=93.34, base_dir=".", opacity_scale=1.0):
    """将白底黑墨的宋代工笔白描无损提取笔触 Alpha 并着色叠合到成品图上。
    支持单张配置（字符串或字典）或多图层列表（如 [[plugins.baimiao]] 实现天地双势上下叠合与暖金点睛）。
    """
    if not baimiao_cfg:
        return base_img
    if isinstance(baimiao_cfg, list):
        out = base_img
        for layer in baimiao_cfg:
            out = _apply_single_baimiao(out, layer, x0=x0, base_dir=base_dir, opacity_scale=opacity_scale)
        return out
    return _apply_single_baimiao(base_img, baimiao_cfg, x0=x0, base_dir=base_dir, opacity_scale=opacity_scale)
