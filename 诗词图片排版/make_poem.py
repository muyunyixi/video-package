#!/usr/bin/env python3
"""诗词图片排版（v3.0）：按诗词内容生成 1440×1920 的诗词图。

v3.0 默认采用「东方素纸纸雕」暖宣底 `#F4EFE6` 与多策略复合背景清洗引擎（`paper_lock = "auto"`）；
经典纯正朱红底 `#900202`（1U=120px 网格排）完整保留，在 TOML 中写 `style = "classic"` 即可选用。

用法：
  python make_poem.py poems/清平乐-春渡其一.toml --no-quote
  python make_poem.py poems/清平乐-春渡其一.toml --no-quote --qa-debug
  python make_poem.py poems/绝句-春天停下了么.toml --zip

选项：
  --ref 图       参考图（经典红底模式下另出一份偏差对照；未标花括号时从参考图识别小黄标）
  --out 目录     输出目录，默认 output/
  --font 路径    字体，默认仓库里的 公共/汇文明朝体.otf
  --svg          另存 SVG（每个字都是轮廓）
  --zip          另打一个只装 PNG 的 zip，方便手机下载
  --strict       文案/副标题/背景质检有提醒时以非零状态码退出
  --no-quote     跳过额外生成小红书大字金句封面图
  --qa-debug     素纸纸雕配图模式下额外导出 2×2 复合清洗对照图、8× 差异热力图与 QA 指标 JSON

配置文件（TOML）见 poems/ 里的例子。
"""

import argparse
import os
import sys
import tomllib
import zipfile
from datetime import datetime, timedelta, timezone
from PIL import Image
from PIL.ExifTags import Base as ExifBase, IFD as ExifIFD

_TZ_BEIJING = timezone(timedelta(hours=8))


def _beijing_now():
    return datetime.now(_TZ_BEIJING)


def _build_beijing_exif(dt_bj):
    ts = dt_bj.strftime("%Y:%m:%d %H:%M:%S")
    exif = Image.Exif()
    exif[ExifBase.DateTime] = ts
    exif_ifd = exif.get_ifd(ExifIFD.Exif)
    exif_ifd[ExifBase.DateTimeOriginal] = ts
    exif_ifd[ExifBase.DateTimeDigitized] = ts
    exif_ifd[ExifBase.OffsetTime] = "+08:00"
    exif_ifd[ExifBase.OffsetTimeOriginal] = "+08:00"
    exif_ifd[ExifBase.OffsetTimeDigitized] = "+08:00"
    return exif.tobytes()


def _write_zip_beijing(z, src_path, arcname, dt_bj):
    zi = zipfile.ZipInfo(
        filename=arcname,
        date_time=(dt_bj.year, dt_bj.month, dt_bj.day, dt_bj.hour, dt_bj.minute, dt_bj.second),
    )
    zi.compress_type = zipfile.ZIP_STORED
    zi.external_attr = 0o644 << 16
    with open(src_path, "rb") as f:
        z.writestr(zi, f.read())


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from poemgrid import template as T                      # noqa: E402
from poemgrid.glyphs import Font                         # noqa: E402
from poemgrid.check import check_copy_rules              # noqa: E402
from poemgrid.layout import build, parse_line           # noqa: E402
from poemgrid.measure import analyze_reference, mark_gaps, recheck  # noqa: E402
from poemgrid.quote import QUOTE, build_quote, to_quote_svg  # noqa: E402
from poemgrid.plugins import apply_baimiao_overlay    # noqa: E402
from poemgrid.render import rasterize, to_svg           # noqa: E402
from poemgrid.woodblock import (                        # noqa: E402
    build_woodblock, is_woodblock, prepare_artwork_bg, to_woodblock_svg,
)

DEFAULT_FONT = os.path.normpath(os.path.join(HERE, "..", "公共", "汇文明朝体.otf"))
FLAG = 1.0   # 参考图对照里超过这个值（px）的标出来


def load_cfg(path):
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    for key in ("mode", "title", "body"):
        if key not in cfg:
            raise SystemExit(f"{path} 缺少 {key}")
    if not isinstance(cfg["body"], list) or not any(cfg["body"]):
        raise SystemExit("body 要写成字符串列表，每行一句；宋词上下阕之间写一个空字符串 \"\"")
    return cfg


def fmt(v):
    return f"{v:+.2f}"


def report(cfg, lay, out_png, rows, marks, ref, mark_source, copy_chk=None, quote_info=None, qa_info=None):
    tpl = lay["tpl"]
    wb_mode = lay.get("style") == "woodblock"
    L = []
    n_lines = len(lay["body"])
    longest = max(len(l["text"]) for l in lay["body"])
    title = cfg["title"] + (f"·{cfg['subtitle']}" if cfg.get("subtitle") else "")
    L.append(f"《{title}》 {tpl['name']}  正文 {n_lines} 行（含空行），最长一行 {longest} 字")
    L.append(f"输出：{out_png}（{T.OUT_W}×{T.OUT_H}）")
    if quote_info:
        ql = quote_info["qlay"]
        q_bases = " / ".join(f"{b:.2f}" for b in ql["baselines"])
        align_txt = "，错开1格" if ql.get("align_mode") == "stagger_1cell" else ""
        L.append(f"金句封面：{quote_info['png']}（{ql['source']}，{len(ql['lines'])} 行，字号 {ql['size']:.1f} px{align_txt}，基线 {q_bases}）")
    L.append("")
    L.append("一、版式（输出像素）")
    if lay["align"] == "flow":
        align_desc = "长调流式左对齐段排（body_align=flow，19 格版心+行尾标点悬挂）"
    elif lay["align"] == "left":
        align_desc = "左上盒左对齐于 x0（body_align=left，12 格安全盒）" if wb_mode else "左对齐于主左轴 x0（body_align=left）"
    elif lay["align"] == "block":
        align_desc = "先左对齐再整块居中（body_align=block）"
    else:
        align_desc = "每行各自居中（body_align=center）"
    x0_note = "左上盒基准轴" if (wb_mode and lay["align"] == "left") else "固定按 16 字标准行对齐"
    L.append(f"  主左轴 x0 = {lay['x0']:.2f}（{x0_note}；本篇最宽一行字格宽 {lay['wmax']:.2f}）；"
             f"正文{align_desc}（首格 x = {min(l['x_left'] for l in lay['body'] if l['text']):.2f}）")
    offs = lay["ink_offset"]
    warn = "  ← 偏右超过 4 px，首字左边留白大，看看要不要处理" if (not wb_mode or lay["align"] != "left") and max(offs) > 4 else ""
    L.append("  看得见的正文墨迹中心离画布中线：" + "、".join(fmt(o) for o in offs) + " px" + warn)
    s = [g for g in lay["sign"]["glyphs"] if g["ink"]]
    if s:
        L.append(f"  署名墨迹中心 {(s[0]['ink'][0] + s[-1]['ink'][2]) / 2:.2f}（按墨迹绝对居中）")
    v = lay["vertical"]
    parts = [f"主标题 {v['title']:.2f}"]
    if "rule" in v:
        parts.append(f"横线 {v['rule']:.2f}")
    parts.append(f"副标题 {v['sub']:.2f}")
    parts.append("正文 " + " / ".join(f"{b:.2f}" for b, l in zip(v["body"], lay["body"]) if l["text"]))
    if wb_mode:
        parts.append(f"居中区 上方 60%（墨迹 y {lay['ink_top']:.1f}–{lay['ink_bottom']:.1f}）")
    else:
        parts.append(f"署名 {v['sign']:.2f}" if lay["sign"]["text"] else f"署名 未启用（底缘按 +{v.get('bottom_gap_u', 1.8):.1f}U 居中）")
    L.append("  基线：" + "，".join(parts))
    if lay["sub_box"]:
        b = lay["sub_box"]
        L.append(f"  副标题底块：x {b['x']:.2f}–{b['x'] + b['w']:.2f}，y {b['y']:.2f}–{b['y'] + b['h']:.2f}")
    if qa_info:
        sel = qa_info["selected"]
        m = qa_info["metrics"][sel]
        L.append(
            f"  [背景清洗与质检] {qa_info['reason']} | text_max={m['text_max_delta']}，"
            f"text_p99={m['text_p99_delta']}，pocket_p95={m['pocket_p95_delta']}，edge_loss={m['edge_loss']}"
        )
    L.append("")
    L.append(f"二、高亮与小黄标（{mark_source}）")
    if lay.get("yellows") and any(lay["yellows"]):
        y_parts = []
        for idx, ys in enumerate(lay["yellows"]):
            if ys:
                chars = "".join(lay["body"][idx]["glyphs"][k]["ch"] for k in sorted(ys))
                y_parts.append(f"第{idx + 1}行「{chars}」")
        hl_label = "  朱砂高亮（#A62C2B）：" if wb_mode else "  金句黄字（#F9C06A）："
        L.append(hl_label + "、".join(y_parts))
    if lay.get("line_boxes"):
        for lb in lay["line_boxes"]:
            L.append(f"  [插件二·浅金底衬]（{lb['color']} {int(lb['opacity']*100)}%）：第{lb['row'] + 1}行「{lb['text']}」"
                     f" x {lb['x']:.2f}–{lb['x'] + lb['w']:.2f}，y {lb['y']:.2f}–{lb['y'] + lb['h']:.2f}")
    if lay.get("watermark"):
        wm = lay["watermark"]
        L.append(f"  [插件一·大字藏锋]：「{wm['ch']}」字号 {wm['size']:.1f} px，不透明度 {wm['opacity']*100:.1f}%，"
                 f"墨迹 x {wm['ink'][0]:.2f}–{wm['ink'][2]:.2f}，y {wm['ink'][1]:.2f}–{wm['ink'][3]:.2f}")
    if lay.get("ornament"):
        orn = lay["ornament"]
        L.append(f"  [插件一·固定装饰角标] 风格={orn['style']}，槽位 {orn['w']:.0f}×{orn['h']:.0f} px（x {orn['x']:.2f}–{orn['x_right']:.2f}，y {orn['y']:.2f}–{orn['y_bot']:.2f}），不透明度 {orn['opacity']*100:.1f}%")
    if lay.get("marginalia"):
        mg = lay["marginalia"]
        c_desc = "；".join(
            f"第{c['index']}列「{c['text']}」(中轴 x={c['cx']:.2f}, 竖线 x={c['line_x']:.2f}, "
            f"墨迹 y={c['ink_top']:.2f}–{c['ink_bot']:.2f}, 竖线 y={c['line_top']:.2f}–{c['line_bot']:.2f}, "
            f"上下各超 {c['top_overhang']:.2f}/{c['bot_overhang']:.2f} px)"
            for c in mg["columns"]
        )
        L.append(f"  [插件一·水印词序]：对齐主右轴 x_right={mg['x_right']:.2f}，参照顶 y_ref_top={mg['y_ref_top']:.2f}；{c_desc}")
    if not lay["marks"]:
        L.append("  小黄标：无")
    heavy = T.MARK["heavy_overlap_px"]
    for m in lay["marks"]:
        gap, note = m.get("gap"), ""
        if gap is not None and gap < -heavy:
            note = f"  ← 字压进标 {-gap:.2f} px，超过 {heavy:g} px"
        elif gap is not None and gap < 0:
            note = "（贴上）"
        gtxt = "" if gap is None else f"，与上方墨迹间隙 {fmt(gap)}"
        L.append(f"  第{m['row'] + 1}行第{m['col'] + 1}列「{m['ch']}」：中心 x {m['cx']:.2f}，"
                 f"顶 {m['top']:.2f}（基线 +{m['top'] - lay['body'][m['row']]['baseline']:.2f}）{gtxt}{note}")
    L.append("")
    L.append("三、导出复测（在导出的 PNG 上逐字量墨迹中心，与算出的位置比）")
    if rows:
        dx = max(rows, key=lambda r: abs(r["dx"]))
        dy = max(rows, key=lambda r: abs(r["dy"]))
        bad = [r for r in rows if abs(r["dx"]) > 0.5]
        L.append(f"  {len(rows)} 个字：水平最大 {fmt(dx['dx'])}（{dx['el']}「{dx['ch']}」），"
                 f"竖直最大 {fmt(dy['dy'])}（{dy['el']}「{dy['ch']}」）")
        L.append("  水平超出 ±0.5 px：" + ("无" if not bad else "、".join(f"{r['el']}「{r['ch']}」{fmt(r['dx'])}" for r in bad)))
    elif wb_mode:
        L.append("  素纸纸雕模式采用矢量轮廓直出，正文墨迹与底图 2D 红线/留白纯净度已由自动门禁核验")
    if marks:
        L.append(f"  小黄标 {len(marks)} 个：水平最大 {fmt(max((m['dx'] for m in marks), key=abs))}，"
                 f"竖直最大 {fmt(max((m['dy'] for m in marks), key=abs))}")
    if copy_chk:
        L.append("")
        L.append("四、副标题（腰封）与文案规范检查")
        L.append(f"  副标题类型：{copy_chk['sub_kind']}")
        L.append(f"  推荐平台标题：{copy_chk['platform_title']}（{copy_chk['platform_note']}）")
        for n in copy_chk["notes"]:
            L.append(f"  [通过] {n}")
        for w in copy_chk["warnings"]:
            L.append(f"  [提醒] {w}")
    if ref:
        L.append("")
        w0, h0 = ref["size"]
        L.append(f"五、参考图对照（参考图 {w0}×{h0}，统一到 {T.OUT_W}×{T.OUT_H} 比；正数 = 参考图偏下/偏右）")
        L.append("  注：稿定里排的图按字格居中（“。”右边的空白也算进行宽），水平方向普遍比本规则偏左约 12 px，"
                 "署名偏左约 2 px，这是规则不同，不是错；看纵向和小黄标的偏差即可。")
        for w in ref["warnings"]:
            L.append(f"  ！{w}")
        L.append("  元素          基线Δy    左边Δx    右边Δx    字号（标准）")
        for e in ref["elements"]:
            flag = " ←" if max(abs(e["dy"]), abs(e["dL"]), abs(e["dR"])) > FLAG else ""
            size = "—" if e["role"] == "横线" else f"{e['size']:.1f}（{e['size_std']:.1f}）"
            L.append(f"  {e['role']:<10}{fmt(e['dy']):>9} {fmt(e['dL']):>9} {fmt(e['dR']):>9}    {size}{flag}")
        if ref["sub_box"]:
            b = ref["sub_box"]
            L.append(f"  副标题底块    左 {fmt(b['dx'])}  上 {fmt(b['dy'])}  宽 {fmt(b['dw'])}  高 {fmt(b['dh'])}")
        if ref["marks"]:
            L.append("  小黄标（Δx：标中心 − 字的墨迹中心；顶距基线标准 "
                     f"{T.MARK['top_below_baseline_px']:.2f}）")
            for mk in sorted(ref["marks"], key=lambda d: (d["row"], d["col"])):
                flag = " ←" if max(abs(mk["dx"]), abs(mk["dy"])) > FLAG else ""
                L.append(f"    第{mk['row'] + 1}行第{mk['col'] + 1}列「{mk['ch']}」 Δx {fmt(mk['dx'])}  "
                         f"顶距基线 {mk['top_below_base']:.2f}（Δy {fmt(mk['dy'])}）{flag}")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description="诗词图片排版（v3.0）")
    ap.add_argument("config")
    ap.add_argument("--ref")
    ap.add_argument("--out", default=os.path.join(HERE, "output"))
    ap.add_argument("--font", default=DEFAULT_FONT)
    ap.add_argument("--svg", action="store_true")
    ap.add_argument("--zip", action="store_true")
    ap.add_argument("--strict", action="store_true", help="文案/副标题/质检有提醒时以非零状态码退出")
    ap.add_argument("--no-quote", action="store_true", help="跳过额外生成小红书大字金句封面图")
    ap.add_argument("--qa-debug", action="store_true", help="素纸纸雕配图模式下导出 2×2 复合清洗对照图、8× 差异热力图与 QA 报告 JSON")
    args = ap.parse_args()

    cfg = load_cfg(args.config)
    if not os.path.exists(args.font):
        raise SystemExit(f"找不到字体：{args.font}（用 --font 指定汇文明朝体.otf）")
    font = Font(args.font)
    stem = os.path.splitext(os.path.basename(args.config))[0]
    os.makedirs(args.out, exist_ok=True)

    has_braces = any(
        parse_line(s, return_all=True)[1]
        or parse_line(s, return_all=True)[2]
        or parse_line(s, return_all=True)[3]
        for s in cfg["body"]
    )
    wb_mode = is_woodblock(cfg)
    wb_warnings = []
    qa_info = None
    if wb_mode:
        lay = build_woodblock(cfg, font)
        ref = None
        mark_source = "素纸纸雕模式：花括号/方括号统一朱砂红 #A62C2B 高亮" if has_braces else "无"
        wb_cfg = (cfg.get("plugins") or {}).get("woodblock") or {}
        art_path = wb_cfg.get("image") if isinstance(wb_cfg, dict) else None
        if art_path:
            qa_dir = os.path.join(args.out, f"{stem}_qa_debug") if args.qa_debug else None
            bg_im, wb_warnings, qa_info = prepare_artwork_bg(
                art_path,
                base_dir=os.path.dirname(os.path.abspath(args.config)),
                wb_cfg=wb_cfg,
                text_ink_bottom=lay["ink_bottom"],
                left_box=(lay.get("align") == "left"),
                qa_debug_dir=qa_dir,
                return_qa=True,
            )
            wb_warnings = list(lay.get("layout_warnings") or []) + list(wb_warnings)
            svg = to_woodblock_svg(lay, font, transparent_bg=True)
            fg_rgba = rasterize(svg, rgba=True)
            img = Image.alpha_composite(bg_im, fg_rgba).convert("RGB")
        else:
            wb_warnings = list(lay.get("layout_warnings") or [])
            svg = to_woodblock_svg(lay, font, transparent_bg=False)
            img = rasterize(svg)
        out_png = os.path.join(args.out, f"{stem}.png")
        baimiao_cfg = None
    else:
        lay = build(cfg, font)
        ref = None
        mark_source = "按配置里的花括号/方括号/尖括号" if has_braces else "无"
        if args.ref:
            ref = analyze_reference(args.ref, lay, font)
            if not has_braces and ref["detected"]:
                lay = build(cfg, font, marks_override=ref["detected"])
                mark_source = "从参考图识别"
            elif has_braces and ref["detected"]:
                want = {(i, k) for i, s in enumerate(cfg["body"]) for k in parse_line(s)[1]}
                got = {(i, k) for i, ks in ref["detected"].items() for k in ks}
                if want != got:
                    ref["warnings"].append("配置里标的小黄标和参考图上的不一样，按配置出图")

        if lay["marks"]:
            mark_gaps(lay, rasterize(to_svg(lay, font, with_marks=False)))
        svg = to_svg(lay, font)
        img = rasterize(svg)
        out_png = os.path.join(args.out, f"{stem}.png")
        baimiao_cfg = cfg.get("plugins", {}).get("baimiao")
        if baimiao_cfg:
            img = apply_baimiao_overlay(img, baimiao_cfg, x0=lay["x0"], base_dir=os.path.dirname(os.path.abspath(args.config)))
    dt_bj = _beijing_now()
    exif_bytes = _build_beijing_exif(dt_bj)
    img.save(out_png, optimize=False, compress_level=6, exif=exif_bytes)
    if args.svg:
        with open(os.path.join(args.out, f"{stem}.svg"), "w", encoding="utf-8") as f:
            f.write(svg)

    quote_info = None
    if not args.no_quote:
        qlay = build_quote(cfg, lay, font)
        if qlay is not None:
            q_svg = to_quote_svg(qlay, font)
            q_img = rasterize(q_svg)
            if baimiao_cfg and cfg.get("quote_baimiao", True):
                q_scale = float(cfg.get("quote_baimiao_opacity_scale", QUOTE["baimiao_opacity_scale"]))
                q_img = apply_baimiao_overlay(q_img, baimiao_cfg, x0=lay["x0"], base_dir=os.path.dirname(os.path.abspath(args.config)), opacity_scale=q_scale)
            q_png = os.path.join(args.out, f"{stem}_金句.png")
            q_img.save(q_png, optimize=False, compress_level=6, exif=exif_bytes)
            if args.svg:
                with open(os.path.join(args.out, f"{stem}_金句.svg"), "w", encoding="utf-8") as f:
                    f.write(q_svg)
            quote_info = dict(qlay=qlay, png=q_png)

    if args.zip:
        with zipfile.ZipFile(os.path.join(args.out, f"{stem}.zip"), "w", zipfile.ZIP_STORED) as z:
            _write_zip_beijing(z, out_png, os.path.basename(out_png), dt_bj)
            if quote_info:
                _write_zip_beijing(z, quote_info["png"], os.path.basename(quote_info["png"]), dt_bj)

    if wb_mode:
        rows, marks = [], []
        copy_chk = check_copy_rules(cfg, lay)
        if wb_warnings:
            copy_chk["warnings"].extend(wb_warnings)
    else:
        recheck_img = rasterize(to_svg(lay, font, with_bg_plugins=False)) if (lay.get("watermark") or lay.get("ornament") or lay.get("marginalia")) else img
        rows, marks = recheck(recheck_img, lay)
        copy_chk = check_copy_rules(cfg, lay)
    text = report(cfg, lay, out_png, rows, marks, ref, mark_source, copy_chk, quote_info, qa_info=qa_info)
    with open(os.path.join(args.out, f"{stem}_报告.txt"), "w", encoding="utf-8") as f:
        f.write(text + "\n")
    print(text)
    if args.strict and copy_chk["warnings"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
