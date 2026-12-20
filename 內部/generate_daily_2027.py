#!/opt/homebrew/bin/python3
"""Generate 2027 daily Kaleido 3 color standby calendar PNGs (1264x1680 RGBA).

Uses the 12 monthly Risograph artworks in 待機日曆/原畫/ (01..12), highlights each day
with a crisp 'TODAY' badge, marks official Taiwan 2027 (民國 116 年) holidays & 24 solar
terms, and prints a unique slow-life quote for every day of the month.
"""
from __future__ import annotations

import argparse
import calendar
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

TARGET_SIZE = (1264, 1680)

PAPER_BG = (252, 250, 245)
INK = (24, 32, 42)
INK_MUTED = (82, 92, 104)
VERMILION = (214, 52, 40)
COBALT = (32, 102, 148)
TEAL = (28, 124, 112)
WHITE = (255, 255, 255)
HOLIDAY_PILL = (252, 232, 226)
RULE_COLOR = (38, 48, 60)
RULE_LIGHT = (210, 206, 198)

WEEKDAY_ZH = ["一", "二", "三", "四", "五", "六", "日"]

# 2026 年 12 月（民國 115 年）國定假日與節氣
TAIWAN_HOLIDAYS_2026: dict[tuple[int, int], str] = {
    (12, 25): "行憲紀念日",
}

SOLAR_TERMS_2026: dict[tuple[int, int], str] = {
    (12, 7): "大雪",
    (12, 22): "冬至",
}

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

# 2027 (丁未年) 二十四節氣（臺灣時間 UTC+8）
SOLAR_TERMS_2027: dict[tuple[int, int], str] = {
    (1, 5): "小寒",
    (1, 20): "大寒",
    (2, 4): "立春",
    (2, 19): "雨水",
    (3, 6): "驚蟄",
    (3, 21): "春分",
    (4, 5): "清明",
    (4, 20): "穀雨",
    (5, 6): "立夏",
    (5, 21): "小滿",
    (6, 6): "芒種",
    (6, 21): "夏至",
    (7, 7): "小暑",
    (7, 23): "大暑",
    (8, 8): "立秋",
    (8, 23): "處暑",
    (9, 8): "白露",
    (9, 23): "秋分",
    (10, 8): "寒露",
    (10, 23): "霜降",
    (11, 7): "立冬",
    (11, 22): "小雪",
    (12, 7): "大雪",
    (12, 22): "冬至",
}

SPECIAL_QUOTES: dict[tuple[int, int], str] = {
    (1, 1): "新的一年慢慢開張，像橘貓伸個大懶腰，今天只管好心情。",
    (1, 5): "小寒風涼，橘貓蜷成一顆毛球，泡杯熱茶慢慢暖起來。",
    (1, 20): "大寒是一年最冷的時候，躲進暖陽裡看書、陪毛孩發呆吧。",
    (2, 4): "小年夜碰上立春，暖意先到了，心也跟著鬆下來。",
    (2, 5): "除夕夜慢慢吃、慢慢聊，連柴犬都知道今晚不用急。",
    (2, 6): "大年初一，祝你像貓一樣自在，像孔雀魚一樣悠游。",
    (2, 7): "初二走春也好、在家翻書也好，舒服就是最好的年節。",
    (2, 8): "初三睡到自然醒，學橘貓把整個午後都拿來曬太陽。",
    (2, 19): "雨水潤了窗台的新芽，聽著微雨聲，喝口溫茶剛剛好。",
    (2, 28): "放慢腳步的一天，給自己多一點安靜與溫柔。",
    (3, 6): "驚蟄過後萬物都醒了，只有沙發上的柴犬還在賴床。",
    (3, 21): "春分日夜等長，願你的忙碌與悠哉也剛剛好平衡。",
    (4, 4): "兒童節快樂，記得替心裡那個愛發呆的小孩留點時間。",
    (4, 5): "清明微風吹過陽台，思念放進心底，把今天好好過完。",
    (4, 20): "穀雨落在新葉上，魚缸裡的水草也長得特別翠綠。",
    (5, 1): "勞動節辛苦了，今天把代辦清單收起來，專心放空吧。",
    (5, 6): "立夏到了，幫自己倒杯微涼的茶，看孔雀魚悠悠轉圈。",
    (5, 21): "小滿剛剛好，不需要太滿，留一點空白給生活喘氣。",
    (6, 6): "芒種時節午後常有陣雨，正好窩在家裡多看幾頁書。",
    (6, 9): "端午安康，吃完粽子就學橘貓找塊涼地板躺平吧。",
    (6, 21): "夏至白晝最長，多出來的陽光，拿來慢慢讀一本喜歡的小說。",
    (7, 7): "小暑微熱，冰麥茶加兩顆冰塊，整個客廳就涼了下來。",
    (7, 23): "大暑別硬撐，吹著電扇看魚缸吐泡泡，就是最高級的避暑。",
    (8, 8): "立秋的晚風開始有了涼意，傍晚記得抬頭看看橘色晚霞。",
    (8, 23): "處暑暑氣漸退，柴犬在陽台吹著風，連尾巴都搖得特別慢。",
    (9, 8): "白露早晨空氣清透，適合泡一壺好茶，配幾頁安靜的文字。",
    (9, 15): "中秋月圓人緩緩，有柚子、有茶香、有牠們陪著就足夠。",
    (9, 23): "秋分微涼正好眠，橘貓已經替你先佔好最軟的那塊毛毯。",
    (9, 28): "謝謝一路上教過我們的人，也謝謝願意慢慢學習的自己。",
    (10, 8): "寒露時節早晚微涼，幫自己添件薄衫，把心也裹得暖暖的。",
    (10, 10): "連假不必趕行程，在家配著秋風翻書，就是很棒的小旅行。",
    (10, 23): "霜降秋深，一壺烏龍茶的熱氣，能把整個客廳都薰暖。",
    (10, 25): "多出的一天假期，送給發呆、午睡與還沒看完的那本書。",
    (11, 7): "立冬補冬也補心，亮起書房暖燈，給自己一段安靜夜晚。",
    (11, 22): "小雪時節天黑得早，正好窩進被窩裡聽橘貓輕輕呼嚕。",
    (12, 7): "大雪微寒，熱可可浮著棉花糖，慢生活其實很簡單。",
    (12, 22): "冬至團圓吃碗熱湯圓，過了今晚，陽光就會一天天多起來。",
    (12, 25): "歲末的暖光特別溫柔，今天對自己說一聲「做得很好」。",
    (12, 31): "今年最後一天，謝謝自己好好走完，明天繼續悠哉生活。",
}

# 60+ 句不重複的悠哉日常短句（涵蓋橘貓、柴犬、孔雀魚、閱讀與慢活）
DAILY_QUOTES: list[str] = [
    "陽光剛剛好，橘貓在打盹、柴犬伸懶腰、魚慢慢游——今天只管慢慢過。",
    "不用急著把事情做完，孔雀魚游了一整天，也從沒趕過時間。",
    "橘貓今天的工作只有三件：曬太陽、翻個身、繼續曬太陽。",
    "柴犬把下巴靠在地板上的那一刻，整個下午的節奏都慢了下來。",
    "看著水草缸裡輕輕擺動的魚尾，雜念就會一點一點沉到底砂裡。",
    "今天如果什麼都不想做，那就認真地什麼都不做吧。",
    "翻開一頁書、喝一口溫茶，世界吵鬧與否都與此刻無關。",
    "偶爾像貓一樣只做喜歡的事，生活會可愛很多。",
    "柴犬的快樂很簡單：有風、有陽光、有你在旁邊。",
    "小魚缸裡沒有塞車也沒有通知，只有慢慢升起的小氣泡。",
    "把手機先放遠一點，讓眼睛跟心情都休息十分鐘。",
    "慢一點沒關係，好風景從來不會因為你走得慢就溜走。",
    "橘貓呼嚕呼嚕的頻率，是家裡最可靠的白噪音。",
    "今天的小目標：準時吃飯、多喝溫水、睡前讀十頁書。",
    "窗邊那一格陽光會移動，橘貓也會跟著移動，這就是生活的智慧。",
    "不必成為最厲害的人，當一個睡得著、吃得香的人就很了不起。",
    "魚缸燈亮起來的時候，客廳裡就多了一塊發光的小森林。",
    "柴犬搖尾巴不需要理由，你今天開心也不需要理由。",
    "把煩惱折成小紙船，放著不管，過兩天它自己就漂遠了。",
    "陰天也很好，柔和的光線最適合安安靜靜看一本長篇小說。",
    "家裡有貓打盹、有狗陪坐、有魚悠游，尋常日子就是最好的日子。",
    "今天的風很輕，適合把緊繃的肩膀放下來。",
    "學孔雀魚一樣，在自己的小世界裡優雅轉身就好。",
    "閱讀不是為了趕進度，而是為了在字裡行間喘口氣。",
    "橘貓從不為昨天的事後悔，也從不為明天的事焦慮。",
    "午後三點最適合暫停五分鐘，伸個懶腰看看窗外。",
    "慢慢來的事情比較容易長久，包括好習慣與好心情。",
    "茶泡淡了可以再添熱水，心情累了就先去睡個午覺。",
    "柴犬閉上眼睛的那秒，所有待辦事項都自動延到明天。",
    "水草長高了一公分，沒人催它，它還是好好長大了。",
    "今天也辛苦了，回家後先把外界的聲音關小一點吧。",
    "生活偶爾需要一點留白，就像畫紙上乾乾淨淨的暖白色。",
    "不用每天都很有收穫，平平安安就是很棒的一天。",
    "橘貓趴在書上不是搗蛋，是在提醒你眼睛該休息了。",
    "有光的時候曬太陽，下雨的時候聽雨聲，怎麼安排都對。",
    "孔雀魚的彩尾在光下閃了一下，像在替平凡的今天鼓掌。",
    "給自己泡一杯喜歡的飲料，儀式感不需要很貴。",
    "柴犬對每一陣微風都保持好奇，我們也可以。",
    "如果今天過得有點亂，沒關係，翻到明天又是乾淨的一頁。",
    "把步伐放輕，你會發現平常忽略的小花與陽光都在。",
    "橘貓打了一個大哈欠，宣布今天的悠哉時間正式開始。",
    "安靜不是空白，而是讓心裡慢慢蓄滿電的時刻。",
    "看魚游十秒鐘，心跳好像也跟著慢了兩拍。",
    "有些答案不用硬想，散步回來或睡醒一覺自然就想通了。",
    "書桌旁的一點綠意，就能把一整週的疲憊沖淡一半。",
    "柴犬的笑容有種魔力，看一眼就覺得事情沒那麼嚴重了。",
    "今天不必討好所有人，先把自己照顧舒服最重要。",
    "慢吞吞地把一杯茶喝完，也是很值得稱讚的小事。",
    "橘貓窩成一條吐司的姿勢，標準示範了什麼叫徹底放鬆。",
    "風從窗縫溜進來，翻動了書頁，替你選好今天要讀的那一行。",
    "魚兒不計較游了幾圈，只要水清、光暖就很滿足。",
    "忙碌的時候別忘了抬頭看看天空，雲每天都換新形狀。",
    "留一點時間給沒有用途的快樂，那才是生活的養分。",
    "柴犬翻肚皮討摸的時候，全世界的急事都可以先排隊。",
    "今天也許很普通，但有書有茶有毛孩，就一點也不平凡。",
    "放過今天來不及做完的小事，明天睡飽再慢慢處理。",
    "橘貓瞇起眼睛看著窗外，彷彿整條街的午後都歸牠管。",
    "輕輕翻過一頁，把白天的喧囂留在書頁背面。",
    "水波輕輕晃動，提醒我們再忙也要保持柔軟。",
    "今晚早點關燈休息，把好夢留給已經很努力的自己。",
    "柴犬蜷在毯子邊打呼，是最令人安心的晚安曲。",
    "把今天收進口袋裡，帶著一點點暖意走向明天。",
]


def kaleido3_enhance(img: Image.Image) -> Image.Image:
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


def pick_quote(year: int, month: int, day: int) -> str:
    if (month, day) in SPECIAL_QUOTES:
        return SPECIAL_QUOTES[(month, day)]
    doy = date(year, month, day).timetuple().tm_yday
    return DAILY_QUOTES[(doy - 1) % len(DAILY_QUOTES)]


def find_artwork(art_dir: Path, month: int) -> Path | None:
    for ext in (".png", ".jpg", ".jpeg", ".webp"):
        p = art_dir / f"{month:02d}{ext}"
        if p.is_file():
            return p
    return None


def render_month_days(args: tuple[int, int, Path, Path, Path, int]) -> list[str]:
    year, month, art_path, out_dir, fonts_dir, start_day = args

    huninn_path = fonts_dir / "jf-openhuninn-2.1.ttf"
    iansui_path = fonts_dir / "Iansui-Regular.ttf"

    f_year = ImageFont.truetype(str(huninn_path), 54)
    f_md = ImageFont.truetype(str(huninn_path), 62)
    f_subtitle = ImageFont.truetype(str(iansui_path), 29)
    f_badge = ImageFont.truetype(str(iansui_path), 24)
    f_quote = ImageFont.truetype(str(iansui_path), 33)
    f_wk = ImageFont.truetype(str(huninn_path), 28)
    f_day = ImageFont.truetype(str(huninn_path), 46)
    f_hol = ImageFont.truetype(str(iansui_path), 19)

    w, h = TARGET_SIZE
    margin_x = 56
    inner_w = w - margin_x * 2  # 1152

    # 1. Pre-build static monthly base canvas (paper + artwork + divider lines + weekday row)
    base = Image.new("RGB", TARGET_SIZE, PAPER_BG)
    draw_base = ImageDraw.Draw(base)

    draw_base.line((margin_x, 126, w - margin_x, 126), fill=RULE_COLOR, width=3)

    art_x, art_y = margin_x, 146
    art_w, art_h = inner_w, 836
    radius = 20
    with Image.open(art_path) as raw:
        art = ImageOps.exif_transpose(raw).convert("RGB")
        fitted = ImageOps.fit(art, (art_w, art_h), method=Image.Resampling.LANCZOS)
        enhanced = kaleido3_enhance(fitted)
    mask = rounded_mask((art_w, art_h), radius)
    base.paste(enhanced, (art_x, art_y), mask)
    draw_base.rounded_rectangle(
        (art_x, art_y, art_x + art_w - 1, art_y + art_h - 1),
        radius=radius,
        outline=RULE_COLOR,
        width=3,
    )

    draw_base.line((margin_x, 1096, w - margin_x, 1096), fill=RULE_COLOR, width=2)

    cal = calendar.Calendar(firstweekday=6)
    weeks = cal.monthdayscalendar(year, month)
    num_rows = len(weeks)
    col_w = inner_w / 7.0
    wk_y = 1112
    for idx, label in enumerate(["日", "一", "二", "三", "四", "五", "六"]):
        color = VERMILION if idx == 0 else (COBALT if idx == 6 else INK_MUTED)
        lb = draw_base.textbbox((0, 0), label, font=f_wk)
        lw = lb[2] - lb[0]
        cx = int(margin_x + col_w * (idx + 0.5) - lw / 2)
        draw_base.text((cx, wk_y), label, font=f_wk, fill=color)

    grid_top = 1158
    grid_bottom = 1632
    draw_base.line((margin_x, grid_top - 4, w - margin_x, grid_top - 4), fill=RULE_LIGHT, width=2)
    row_h = (grid_bottom - grid_top) / num_rows
    for r_idx in range(1, num_rows):
        ry_top = int(grid_top + r_idx * row_h)
        draw_base.line((margin_x, ry_top, w - margin_x, ry_top), fill=RULE_LIGHT, width=1)

    holidays = TAIWAN_HOLIDAYS_2027 if year == 2027 else (TAIWAN_HOLIDAYS_2026 if year == 2026 else {})
    solar_terms = SOLAR_TERMS_2027 if year == 2027 else (SOLAR_TERMS_2026 if year == 2026 else {})
    roc_year = year - 1911
    _, days_in_month = calendar.monthrange(year, month)

    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[str] = []

    # 2. Render each day in this month by cloning base
    for active_day in range(max(1, start_day), days_in_month + 1):
        canvas = base.copy()
        draw = ImageDraw.Draw(canvas)

        # Header left: 2027 · 01 · 05
        y_top = 42
        draw.text((margin_x, y_top + 8), f"{year}", font=f_year, fill=INK)
        b1 = draw.textbbox((margin_x, y_top + 8), f"{year}", font=f_year)
        d1x = b1[2] + 15
        draw.ellipse((d1x - 5, y_top + 38 - 5, d1x + 5, y_top + 38 + 5), fill=INK_MUTED)

        m_str = f"{month:02d}"
        draw.text((d1x + 15, y_top + 2), m_str, font=f_md, fill=INK)
        b2 = draw.textbbox((d1x + 15, y_top + 2), m_str, font=f_md)
        d2x = b2[2] + 15
        draw.ellipse((d2x - 5, y_top + 38 - 5, d2x + 5, y_top + 38 + 5), fill=VERMILION)

        d_str = f"{active_day:02d}"
        draw.text((d2x + 15, y_top + 2), d_str, font=f_md, fill=VERMILION)

        # Header right: [節日/節氣 pill] 民國 116 年 · 1 月 5 日（二）
        wk_zh = WEEKDAY_ZH[date(year, month, active_day).weekday()]
        right_text = f"民國 {roc_year} 年 · {month} 月 {active_day} 日（{wk_zh}）"
        rb = draw.textbbox((0, 0), right_text, font=f_subtitle)
        rw = rb[2] - rb[0]
        rx = w - margin_x - rw
        draw.text((rx, y_top + 26), right_text, font=f_subtitle, fill=INK_MUTED)

        hol_today = holidays.get((month, active_day))
        term_today = solar_terms.get((month, active_day))
        tag_text = hol_today or term_today
        if tag_text:
            tag_bg = VERMILION if hol_today else TEAL
            tb = draw.textbbox((0, 0), tag_text, font=f_badge)
            tw = tb[2] - tb[0]
            th = tb[3] - tb[1]
            pad_x, pad_y = 14, 7
            bx1 = rx - 16
            bx0 = bx1 - tw - pad_x * 2
            by0 = y_top + 24
            by1 = by0 + th + pad_y * 2
            draw.rounded_rectangle((bx0, by0, bx1, by1), radius=10, fill=tag_bg)
            draw.text((bx0 + pad_x, by0 + pad_y - 2), tag_text, font=f_badge, fill=WHITE)

        # Daily cozy quote (y = 1004..1084)
        quote = pick_quote(year, month, active_day)
        quote_y_center = 1044
        qb = draw.textbbox((0, 0), quote, font=f_quote)
        qw = qb[2] - qb[0]
        qh = qb[3] - qb[1]
        if qw <= inner_w - 16:
            draw.text(((w - qw) // 2, quote_y_center - qh // 2 - 4), quote, font=f_quote, fill=INK)
        else:
            split_at = quote.find("——")
            if split_at == -1:
                split_at = quote.find("，", max(0, len(quote) // 2 - 6))
                if split_at != -1:
                    split_at += 1
            lines = [quote[:split_at].strip(), quote[split_at:].strip()] if split_at > 0 else [quote]
            cy = quote_y_center - (len(lines) * 40) // 2
            for line in lines:
                lb = draw.textbbox((0, 0), line, font=f_quote)
                lw = lb[2] - lb[0]
                draw.text(((w - lw) // 2, cy), line, font=f_quote, fill=INK)
                cy += 40

        # Calendar cells + crisp TODAY highlight
        for r_idx, week in enumerate(weeks):
            ry_top = grid_top + r_idx * row_h
            ry_mid = ry_top + row_h * 0.44
            for c_idx, day in enumerate(week):
                if day == 0:
                    continue
                hol_label = holidays.get((month, day))
                term_label = solar_terms.get((month, day))
                sub_label = hol_label or term_label
                is_sun = (c_idx == 0)
                is_sat = (c_idx == 6)
                is_red = is_sun or (hol_label is not None)
                is_today = (day == active_day)

                cell_cx = margin_x + col_w * (c_idx + 0.5)
                px0 = int(cell_cx - col_w * 0.38)
                px1 = int(cell_cx + col_w * 0.38)
                py0 = int(ry_top + 6)
                py1 = int(ry_top + row_h - 6)

                if is_today:
                    today_fill = VERMILION if is_red else (COBALT if is_sat else INK)
                    draw.rounded_rectangle((px0, py0, px1, py1), radius=14, fill=today_fill)
                    num_color = WHITE
                    sub_color = WHITE
                else:
                    if hol_label:
                        draw.rounded_rectangle((px0, py0, px1, py1), radius=12, fill=HOLIDAY_PILL)
                    num_color = VERMILION if is_red else (COBALT if is_sat else INK)
                    sub_color = VERMILION if hol_label else TEAL

                num_str = str(day)
                nb = draw.textbbox((0, 0), num_str, font=f_day)
                nw = nb[2] - nb[0]
                nh = nb[3] - nb[1]
                ny = int(ry_mid - nh / 2 - (10 if sub_label else 4))
                draw.text((int(cell_cx - nw / 2), ny), num_str, font=f_day, fill=num_color)

                if sub_label:
                    hb = draw.textbbox((0, 0), sub_label, font=f_hol)
                    hw = hb[2] - hb[0]
                    draw.text((int(cell_cx - hw / 2), ny + nh + 10), sub_label, font=f_hol, fill=sub_color)

        out_file = out_dir / f"{year}-{month:02d}-{active_day:02d}.png"
        canvas.convert("RGBA").save(out_file, format="PNG", compress_level=6)
        written.append(out_file.name)

    return written


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--year", type=int, default=2027)
    p.add_argument(
        "--art-dir",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "待機日曆" / "原畫",
    )
    p.add_argument(
        "--out-dir",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "待機日曆" / "每日版_2027",
    )
    p.add_argument(
        "--fonts-dir",
        type=Path,
        default=Path(__file__).resolve().parent / "downloads" / "fonts",
    )
    p.add_argument("--months", type=int, nargs="*", help="Only render specific months (1..12)")
    p.add_argument("--start-day", type=int, default=1, help="Start rendering from this day of month")
    args = p.parse_args()

    target_months = args.months or list(range(1, 13))
    jobs = []
    missing = []
    for m in target_months:
        art = find_artwork(args.art_dir, m)
        if art is None:
            missing.append(m)
        else:
            jobs.append((args.year, m, art, args.out_dir, args.fonts_dir, args.start_day))

    total = 0
    with ProcessPoolExecutor() as pool:
        for res in pool.map(render_month_days, jobs):
            total += len(res)
            print(f"  ✓ 完成 {res[0][:7]}（{len(res)} 天）", flush=True)

    print(f"\n共產出 {total} 張每日待機日曆至：{args.out_dir}")
    if missing:
        print(f"尚缺原畫月份（補圖後重跑即可自動補齊）：{missing}")


if __name__ == "__main__":
    main()
