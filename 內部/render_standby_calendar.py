#!/opt/homebrew/bin/python3
"""Render a 1264x1680 Kaleido 3 color E-Ink monthly standby calendar PNG for momoBOOK."""
from __future__ import annotations

import argparse
import calendar
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

TARGET_SIZE = (1264, 1680)

# Color palette tuned for Kaleido 3 (high-contrast risograph spot colors on bright paper)
PAPER_BG = (252, 250, 245)       # Crisp bright warm-white paper
INK = (24, 32, 42)               # Deep charcoal-navy ink
INK_MUTED = (82, 92, 104)        # Secondary text
VERMILION = (214, 52, 40)        # Sundays & national holidays
COBALT = (32, 102, 148)          # Saturdays
HOLIDAY_PILL = (252, 232, 226)   # Very light warm coral tint (stays readable on Kaleido 3)
RULE_COLOR = (38, 48, 60)
RULE_LIGHT = (210, 206, 198)

MONTH_ZH = [
    "", "一月", "二月", "三月", "四月", "五月", "六月",
    "七月", "八月", "九月", "十月", "十一月", "十二月",
]
MONTH_EN = [
    "", "JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE",
    "JULY", "AUGUST", "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER",
]

# 2027 (民國 116 年) 行政院人事行政總處核定辦公日曆表（全年放假 121 日）
TAIWAN_HOLIDAYS_2027: dict[tuple[int, int], str] = {
    (1, 1): "元旦",
    (2, 4): "小年夜",
    (2, 5): "除夕",
    (2, 6): "初一",
    (2, 7): "初二",
    (2, 8): "初三",
    (2, 9): "補假",
    (2, 10): "補假",
    (2, 28): "和平紀念日",
    (3, 1): "補假",
    (4, 4): "兒童節",
    (4, 5): "清明節",
    (4, 6): "補假",
    (4, 30): "補假",
    (5, 1): "勞動節",
    (6, 9): "端午節",
    (9, 15): "中秋節",
    (9, 28): "教師節",
    (10, 10): "國慶日",
    (10, 11): "補假",
    (10, 25): "光復節",
    (12, 24): "補假",
    (12, 25): "行憲紀念日",
    (12, 31): "補假",
}


def kaleido3_enhance(img: Image.Image) -> Image.Image:
    """Gentle Kaleido 3 R3 Y-channel enhancement for vividness without muddy shadows."""
    ycbcr = img.convert("YCbCr")
    y, cb, cr = ycbcr.split()
    y = ImageEnhance.Contrast(y).enhance(1.18)
    y = ImageEnhance.Brightness(y).enhance(0.99)
    y = ImageEnhance.Sharpness(y).enhance(1.6)
    return Image.merge("YCbCr", (y, cb, cr)).convert("RGB")


def rounded_mask(size: tuple[int, int], radius: int) -> Image.Image:
    mask = Image.new("L", size, 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=255)
    return mask


def render_month(
    art_path: Path,
    out_path: Path,
    year: int,
    month: int,
    quote: str,
    fonts_dir: Path,
) -> None:
    huninn_path = fonts_dir / "jf-openhuninn-2.1.ttf"
    iansui_path = fonts_dir / "Iansui-Regular.ttf"

    f_year = ImageFont.truetype(str(huninn_path), 58)
    f_month_num = ImageFont.truetype(str(huninn_path), 66)
    f_subtitle = ImageFont.truetype(str(iansui_path), 30)
    f_quote = ImageFont.truetype(str(iansui_path), 33)
    f_wk = ImageFont.truetype(str(huninn_path), 28)
    f_day = ImageFont.truetype(str(huninn_path), 46)
    f_hol = ImageFont.truetype(str(iansui_path), 19)

    w, h = TARGET_SIZE
    margin_x = 56
    inner_w = w - margin_x * 2  # 1152

    canvas = Image.new("RGB", TARGET_SIZE, PAPER_BG)
    draw = ImageDraw.Draw(canvas)

    # 1. Top header (y = 40..124)
    roc_year = year - 1911
    y_top = 42
    draw.text((margin_x, y_top + 6), f"{year}", font=f_year, fill=INK)
    year_box = draw.textbbox((margin_x, y_top + 6), f"{year}", font=f_year)
    dot_x = year_box[2] + 18
    dot_y = y_top + 38
    draw.ellipse((dot_x - 6, dot_y - 6, dot_x + 6, dot_y + 6), fill=VERMILION)
    draw.text((dot_x + 18, y_top), f"{month:02d}", font=f_month_num, fill=VERMILION)

    sub_text = f"民國 {roc_year} 年 · {MONTH_ZH[month]}   {MONTH_EN[month]}"
    sub_box = draw.textbbox((0, 0), sub_text, font=f_subtitle)
    sub_w = sub_box[2] - sub_box[0]
    draw.text((w - margin_x - sub_w, y_top + 26), sub_text, font=f_subtitle, fill=INK_MUTED)

    draw.line((margin_x, 126, w - margin_x, 126), fill=RULE_COLOR, width=3)

    # 2. Artwork card (y = 146..982 -> 1152 x 836)
    art_x, art_y = margin_x, 146
    art_w, art_h = inner_w, 836
    radius = 20
    with Image.open(art_path) as raw:
        art = ImageOps.exif_transpose(raw).convert("RGB")
        fitted = ImageOps.fit(art, (art_w, art_h), method=Image.Resampling.LANCZOS)
        enhanced = kaleido3_enhance(fitted)
    mask = rounded_mask((art_w, art_h), radius)
    canvas.paste(enhanced, (art_x, art_y), mask)
    draw.rounded_rectangle(
        (art_x, art_y, art_x + art_w - 1, art_y + art_h - 1),
        radius=radius,
        outline=RULE_COLOR,
        width=3,
    )

    # 3. Cozy quote strip (y = 1004..1084)
    quote_y_center = 1044
    # Auto-wrap only if wider than inner_w - 40
    q_box = draw.textbbox((0, 0), quote, font=f_quote)
    q_w = q_box[2] - q_box[0]
    if q_w <= inner_w - 20:
        q_h = q_box[3] - q_box[1]
        draw.text(((w - q_w) // 2, quote_y_center - q_h // 2 - 4), quote, font=f_quote, fill=INK)
    else:
        # Split cleanly at em-dash or comma if needed
        mid = len(quote) // 2
        split_at = quote.find("——")
        if split_at == -1:
            split_at = quote.find("，", max(0, mid - 6))
            if split_at != -1:
                split_at += 1
        lines = [quote[:split_at].strip(), quote[split_at:].strip()] if split_at > 0 else [quote]
        total_h = len(lines) * 42
        cy = quote_y_center - total_h // 2
        for line in lines:
            lb = draw.textbbox((0, 0), line, font=f_quote)
            lw = lb[2] - lb[0]
            draw.text(((w - lw) // 2, cy), line, font=f_quote, fill=INK)
            cy += 42

    draw.line((margin_x, 1096, w - margin_x, 1096), fill=RULE_COLOR, width=2)

    # 4. Calendar grid (Sunday first: 日 一 二 三 四 五 六)
    cal = calendar.Calendar(firstweekday=6)
    weeks = cal.monthdayscalendar(year, month)
    num_rows = len(weeks)  # 5 or 6

    col_w = inner_w / 7.0
    wk_y = 1112
    wk_labels = ["日", "一", "二", "三", "四", "五", "六"]
    for idx, label in enumerate(wk_labels):
        color = VERMILION if idx == 0 else (COBALT if idx == 6 else INK_MUTED)
        lb = draw.textbbox((0, 0), label, font=f_wk)
        lw = lb[2] - lb[0]
        cx = int(margin_x + col_w * (idx + 0.5) - lw / 2)
        draw.text((cx, wk_y), label, font=f_wk, fill=color)

    grid_top = 1158
    grid_bottom = 1632
    draw.line((margin_x, grid_top - 4, w - margin_x, grid_top - 4), fill=RULE_LIGHT, width=2)

    row_h = (grid_bottom - grid_top) / num_rows
    holidays = TAIWAN_HOLIDAYS_2027 if year == 2027 else {}

    for r_idx, week in enumerate(weeks):
        ry_top = grid_top + r_idx * row_h
        ry_mid = ry_top + row_h * 0.44
        if r_idx > 0:
            draw.line((margin_x, int(ry_top), w - margin_x, int(ry_top)), fill=RULE_LIGHT, width=1)
        for c_idx, day in enumerate(week):
            if day == 0:
                continue
            hol_label = holidays.get((month, day))
            is_sun = (c_idx == 0)
            is_sat = (c_idx == 6)
            is_red = is_sun or (hol_label is not None)

            cell_cx = margin_x + col_w * (c_idx + 0.5)

            if hol_label:
                px0 = int(cell_cx - col_w * 0.38)
                px1 = int(cell_cx + col_w * 0.38)
                py0 = int(ry_top + 6)
                py1 = int(ry_top + row_h - 6)
                draw.rounded_rectangle((px0, py0, px1, py1), radius=12, fill=HOLIDAY_PILL)

            num_color = VERMILION if is_red else (COBALT if is_sat else INK)
            num_str = str(day)
            nb = draw.textbbox((0, 0), num_str, font=f_day)
            nw = nb[2] - nb[0]
            nh = nb[3] - nb[1]
            # Slight upward shift when there's a holiday sublabel
            ny = int(ry_mid - nh / 2 - (10 if hol_label else 4))
            draw.text((int(cell_cx - nw / 2), ny), num_str, font=f_day, fill=num_color)

            if hol_label:
                hb = draw.textbbox((0, 0), hol_label, font=f_hol)
                hw = hb[2] - hb[0]
                draw.text((int(cell_cx - hw / 2), ny + nh + 10), hol_label, font=f_hol, fill=VERMILION)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGBA").save(out_path, format="PNG", optimize=True)
    print(f"Saved {out_path} ({w}x{h} RGBA PNG)")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("art", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--year", type=int, default=2027)
    p.add_argument("--month", type=int, default=1)
    p.add_argument("--quote", type=str, required=True)
    p.add_argument(
        "--fonts-dir",
        type=Path,
        default=Path(__file__).resolve().parent / "downloads" / "fonts",
    )
    args = p.parse_args()
    render_month(args.art, args.out, args.year, args.month, args.quote, args.fonts_dir)


if __name__ == "__main__":
    main()
