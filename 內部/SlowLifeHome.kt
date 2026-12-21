// molauncher contributors: added Theme 4 Slow Life Home (Cat/Dog/Guppy artwork + Farmers' Almanac + Aries Horoscope + Quick Reading Controls), 2026-12-21. SPDX-License-Identifier: Apache-2.0
package com.saranomy.nolauncher

import android.content.Context
import android.graphics.BitmapFactory
import android.icu.util.ChineseCalendar
import android.icu.util.TimeZone as IcuTimeZone
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import java.time.LocalDate
import java.time.ZonedDateTime
import java.time.temporal.ChronoUnit

private val SlowInk = Color(0xFF18202A)
private val SlowSub = Color(0xFF4F5D6B)
private val SlowVermilion = Color(0xFFD63428)
private val SlowCobalt = Color(0xFF206694)
private val SlowTeal = Color(0xFF1C7C70)
private val SlowRule = Color(0xFFD4D0C8)

data class AlmanacInfo(
    val dayPillar: String,
    val jianchu: String,
    val clashZodiac: String,
    val solarTerm: String?,
    val yi: String,
    val ji: String
)

data class AriesHoroscope(
    val stars: String,
    val luckyColor: String,
    val luckyNumber: Int,
    val advice: String
)

object SlowLifeEngine {
    private val STEMS = arrayOf("甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸")
    private val BRANCHES = arrayOf("子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥")
    private val ZODIAC = arrayOf("鼠", "牛", "虎", "兔", "龍", "蛇", "馬", "羊", "猴", "雞", "狗", "豬")
    private val JIANCHU = arrayOf("建", "除", "滿", "平", "定", "執", "破", "危", "成", "收", "開", "閉")

    // 依傳統建除十二神對應日常讀書／生活版宜忌（務實親切、避免晦澀術語）
    private val JIANCHU_YI = arrayOf(
        "出行・啟新・立計畫",     // 建
        "整理・斷捨離・掃塵",     // 除
        "聚餐・開市・添好物",     // 滿
        "閱讀・散步・修整",       // 平
        "簽約・學習・定目標",     // 定
        "會友・專注・辦正事",     // 執
        "反思・除舊・靜心",       // 破
        "閱讀・祈福・慢行",       // 危
        "開工・學習・完稿",       // 成
        "收納・記帳・收尾",       // 收
        "出遊・訪友・開新書",     // 開
        "休養・早睡・留白"        // 閉
    )
    private val JIANCHU_JI = arrayOf(
        "急躁・硬碰硬",           // 建
        "遠行・大額消費",         // 除
        "過度操勞・爭執",         // 滿
        "大動土木・衝動決定",     // 平
        "詞訟・猶豫不決",         // 定
        "搬遷・倉促簽約",         // 執
        "開新局・衝動購物",       // 破
        "冒險・登高熬夜",         // 危
        "拖延・與人爭辯",         // 成
        "借貸・開啟新坑",         // 收
        "熬夜・情緒用事",         // 開
        "奔波・勉強社交"          // 閉
    )

    private val SOLAR_TERMS: Map<String, String> = mapOf(
        "2026-12-22" to "冬至",
        "2027-01-05" to "小寒", "2027-01-20" to "大寒",
        "2027-02-04" to "立春", "2027-02-19" to "雨水",
        "2027-03-06" to "驚蟄", "2027-03-21" to "春分",
        "2027-04-05" to "清明", "2027-04-20" to "穀雨",
        "2027-05-06" to "立夏", "2027-05-21" to "小滿",
        "2027-06-06" to "芒種", "2027-06-21" to "夏至",
        "2027-07-07" to "小暑", "2027-07-23" to "大暑",
        "2027-08-08" to "立秋", "2027-08-23" to "處暑",
        "2027-09-08" to "白露", "2027-09-23" to "秋分",
        "2027-10-08" to "寒露", "2027-10-23" to "霜降",
        "2027-11-07" to "立冬", "2027-11-22" to "小雪",
        "2027-12-07" to "大雪", "2027-12-22" to "冬至"
    )

    private val LUCKY_COLORS = arrayOf(
        "暖橘紅", "鈷海藍", "松石綠", "芥末黃", "陶土棕",
        "奶油白", "森林綠", "珊瑚橘", "靛青藍", "琥珀金"
    )

    private val ARIES_ADVICES = arrayOf(
        "衝勁滿分的一天，出發前先喝口溫茶，節奏更穩。",
        "直覺特別準，想到好玩點子就先記下來試試！",
        "別急著一次解決全部，先挑最有趣的那件開工。",
        "今天很適合獨處讀幾頁好書，替熱情充充電。",
        "說話直率是你的魅力，多加一點微笑更有魔力。",
        "小小的好運藏在日常細節裡，放慢步伐就會發現。",
        "行動力爆棚！拖了一陣子的小事今天能秒解決。",
        "遇到卡關先深呼吸十秒，換個角度馬上柳暗花明。",
        "今天適合犒賞自己一杯喜歡的飲料或甜點。",
        "保持好奇心，翻開一本平常沒看過的書會有驚喜。",
        "適時把腳步放輕，連最厲害的跑者也需要喘口氣。",
        "跟家人或好友聊聊天，好心情會立刻加倍！",
        "專注力在線，今天刷單字或讀長文效率超高。",
        "別太苛求完美，完成比完美更值得替自己拍拍手。",
        "把煩惱先擱在一旁，陪毛孩發呆十分鐘最療癒。",
        "今天貴人運不錯，開口問一聲往往能省一半工夫。",
        "靈感會在放鬆時冒出來，散個小步說不定就想通了。",
        "守住自己的好步調，不必跟著別人的鬧鐘奔跑。",
        "今天適合收尾舊任務，把桌面與心情都清乾淨。",
        "小小的勇敢會帶來大大的成就感，放心去試吧！",
        "晚上早點收起手機，留一段安靜的電子紙閱讀時光。"
    )

    val SLOW_QUOTES = listOf(
        "陽光剛剛好，橘貓在打盹、柴犬伸懶腰、魚慢慢游——今天只管慢慢過。",
        "不用急著把事情做完，孔雀魚游了一整天，也從沒趕過時間。",
        "橘貓今天的工作只有三件：曬太陽、翻個身、繼續曬太陽。",
        "柴犬把下巴靠在地板上的那一刻，整個下午的節奏都慢了下來。",
        "看著水草缸裡輕輕擺動的魚尾，雜念就會一點一點沉到底砂裡。",
        "翻開一頁書、喝一口溫茶，世界吵鬧與否都與此刻無關。",
        "偶爾像貓一樣只做喜歡的事，生活會可愛很多。",
        "小魚缸裡沒有塞車也沒有通知，只有慢慢升起的小氣泡。",
        "慢一點沒關係，好風景從來不會因為你走得慢就溜走。",
        "家裡有貓打盹、有狗陪坐、有魚悠游，尋常日子就是最好的日子。",
        "閱讀不是為了趕進度，而是為了在字裡行間喘口氣。",
        "有些答案不用硬想，散步回來或睡醒一覺自然就想通了。",
        "生活偶爾需要一點留白，就像畫紙上乾乾淨淨的暖白色。",
        "把今天收進口袋裡，帶著一點點暖意走向明天。"
    )

    private val JIAZI_ANCHOR = LocalDate.of(2000, 1, 7) // Verified 甲子日

    fun almanacFor(now: ZonedDateTime): AlmanacInfo {
        val localDate = now.toLocalDate()
        val delta = ChronoUnit.DAYS.between(JIAZI_ANCHOR, localDate)
        val idx60 = ((delta % 60) + 60).toInt() % 60
        val stemIdx = idx60 % 10
        val branchIdx = idx60 % 12
        val dayPillar = STEMS[stemIdx] + BRANCHES[branchIdx]
        val clashZodiac = ZODIAC[(branchIdx + 6) % 12]

        // 透過 ICU ChineseCalendar 取得精準農曆月份以推算月建與建除十二神
        val cal = ChineseCalendar(IcuTimeZone.getTimeZone(now.zone.id)).apply {
            timeInMillis = now.toInstant().toEpochMilli()
        }
        val lunarMonth = cal.get(ChineseCalendar.MONTH) + 1 // 1..12
        val monthBranchIdx = (lunarMonth + 1) % 12          // 正月=寅(2), 十一月=子(0)
        val jianchuIdx = (branchIdx - monthBranchIdx + 12) % 12

        val key = "%04d-%02d-%02d".format(localDate.year, localDate.monthValue, localDate.dayOfMonth)
        return AlmanacInfo(
            dayPillar = dayPillar,
            jianchu = JIANCHU[jianchuIdx],
            clashZodiac = clashZodiac,
            solarTerm = SOLAR_TERMS[key],
            yi = JIANCHU_YI[jianchuIdx],
            ji = JIANCHU_JI[jianchuIdx]
        )
    }

    fun ariesFor(date: LocalDate): AriesHoroscope {
        val seed = (date.year * 10000 + date.monthValue * 100 + date.dayOfMonth) * 2654435761L
        val h = ((seed ushr 16) xor seed).toInt().let { if (it < 0) -it else it }
        val starCount = 3 + (h % 3) // 3..5 stars (always encouraging & realistic)
        val stars = "★".repeat(starCount) + "☆".repeat(5 - starCount)
        val color = LUCKY_COLORS[(h / 7) % LUCKY_COLORS.size]
        val number = 1 + ((h / 13) % 9)
        val advice = ARIES_ADVICES[(date.dayOfYear + date.year) % ARIES_ADVICES.size]
        return AriesHoroscope(stars = stars, luckyColor = color, luckyNumber = number, advice = advice)
    }

    fun loadMonthlyArtwork(context: Context, month: Int): ImageBitmap? = runCatching {
        val path = "slowlife/%02d.jpg".format(month.coerceIn(1, 12))
        context.assets.open(path).use { stream ->
            BitmapFactory.decodeStream(stream)?.asImageBitmap()
        }
    }.getOrNull()
}

@Composable
fun SlowLifeHome(
    now: ZonedDateTime,
    fullscreenEnabled: Boolean,
    wifiConnected: Boolean,
    contrastValue: Int,
    globalRefreshMode: Int,
    quoteOffset: Int,
    onCycleQuote: () -> Unit,
    onCycleContrast: () -> Unit,
    onToggleRefreshMode: () -> Unit,
    onToggleWifi: () -> Unit,
    onOpenTransfer: () -> Unit,
    topHeader: @Composable () -> Unit,
    hero: @Composable () -> Unit,
    favoritesDock: @Composable () -> Unit
) {
    val context = LocalContext.current
    val today = now.toLocalDate()
    val almanac = remember(today, now.zone) { SlowLifeEngine.almanacFor(now) }
    val aries = remember(today) { SlowLifeEngine.ariesFor(today) }
    val artBitmap = remember(today.monthValue) { SlowLifeEngine.loadMonthlyArtwork(context, today.monthValue) }
    val quote = remember(today, quoteOffset) {
        val list = SlowLifeEngine.SLOW_QUOTES
        list[(today.dayOfYear + quoteOffset).mod(list.size)]
    }

    Surface(color = Color.White, modifier = Modifier.fillMaxSize()) {
        val rootMod = if (fullscreenEnabled) {
            Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.displayCutout).padding(horizontal = 18.dp)
        } else {
            Modifier.fillMaxSize().padding(horizontal = 18.dp)
        }
        Column(rootMod) {
            topHeader()
            HorizontalDivider(thickness = 2.dp, color = SlowInk)
            Column(
                Modifier.weight(1f).verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(11.dp)
            ) {
                Spacer(Modifier.height(0.dp))
                hero()

                // 1. 農民曆 + 牡羊座今日運勢 雙欄卡片
                Row(
                    Modifier
                        .fillMaxWidth()
                        .border(1.5.dp, SlowInk, RoundedCornerShape(12.dp))
                        .clip(RoundedCornerShape(12.dp))
                        .padding(horizontal = 12.dp, vertical = 10.dp),
                    verticalAlignment = Alignment.Top
                ) {
                    // 左欄：農民曆
                    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                            Text("農民曆", fontSize = 15.5.sp, fontWeight = FontWeight.Bold, color = SlowInk)
                            SmallBadge("${almanac.dayPillar} · ${almanac.jianchu}日", SlowInk)
                            almanac.solarTerm?.let { SmallBadge(it, SlowTeal) }
                        }
                        Row(verticalAlignment = Alignment.Top, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                            TagCircle("宜", SlowTeal)
                            Text(
                                almanac.yi,
                                fontSize = 14.sp,
                                fontWeight = FontWeight.Medium,
                                color = SlowInk,
                                lineHeight = 19.sp
                            )
                        }
                        Row(verticalAlignment = Alignment.Top, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                            TagCircle("忌", SlowVermilion)
                            Text(
                                "${almanac.ji}（沖${almanac.clashZodiac}）",
                                fontSize = 13.5.sp,
                                color = SlowSub,
                                lineHeight = 18.sp
                            )
                        }
                    }

                    Box(
                        Modifier
                            .padding(horizontal = 10.dp)
                            .width(1.5.dp)
                            .height(78.dp)
                            .background(SlowRule)
                    )

                    // 右欄：牡羊座今日運勢
                    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                            Text("♈ 牡羊座", fontSize = 15.5.sp, fontWeight = FontWeight.Bold, color = SlowVermilion)
                            Text(aries.stars, fontSize = 13.5.sp, fontWeight = FontWeight.Bold, color = SlowVermilion)
                        }
                        Text(
                            "幸運色 ${aries.luckyColor} · 數字 ${aries.luckyNumber}",
                            fontSize = 13.5.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = SlowCobalt,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                        Text(
                            aries.advice,
                            fontSize = 13.5.sp,
                            color = SlowInk,
                            lineHeight = 18.5.sp,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                }

                // 2. 方案 A：今日慢活插畫卡（當月橘貓＋柴犬＋孔雀魚＋今日小語，點擊可換句）
                Row(
                    Modifier
                        .fillMaxWidth()
                        .border(1.5.dp, SlowInk, RoundedCornerShape(12.dp))
                        .clip(RoundedCornerShape(12.dp))
                        .clickable { onCycleQuote() }
                        .padding(10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    if (artBitmap != null) {
                        Image(
                            bitmap = artBitmap,
                            contentDescription = "慢活插畫",
                            contentScale = ContentScale.Crop,
                            modifier = Modifier
                                .width(148.dp)
                                .height(110.dp)
                                .clip(RoundedCornerShape(10.dp))
                                .border(1.5.dp, SlowInk, RoundedCornerShape(10.dp))
                        )
                    }
                    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Row(
                            Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween
                        ) {
                            Text(
                                "${today.monthValue} 月慢活日常",
                                fontSize = 14.sp,
                                fontWeight = FontWeight.Bold,
                                color = SlowTeal
                            )
                            Text("換一句 ↻", fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = SlowSub)
                        }
                        Text(
                            quote,
                            fontSize = 15.5.sp,
                            fontWeight = FontWeight.Medium,
                            color = SlowInk,
                            lineHeight = 22.sp,
                            maxLines = 4,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                }

                // 3. 方案 B：閱讀快捷控制列（顯色 / 刷新 / Wi-Fi / 無線傳書）
                Row(
                    Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    val contrastLabel = when (contrastValue) {
                        96 -> "顯色 96"
                        64 -> "顯色 64"
                        else -> "顯色 $contrastValue"
                    }
                    val refreshLabel = if (globalRefreshMode == 2) "刷新 快速" else "刷新 清楚"
                    val wifiLabel = if (wifiConnected) "Wi-Fi 開" else "Wi-Fi 關"

                    QuickBtn(contrastLabel, SlowVermilion, Modifier.weight(1f), onCycleContrast)
                    QuickBtn(refreshLabel, SlowCobalt, Modifier.weight(1f), onToggleRefreshMode)
                    QuickBtn(wifiLabel, if (wifiConnected) SlowTeal else SlowSub, Modifier.weight(1f), onToggleWifi)
                    QuickBtn("無線傳書", SlowInk, Modifier.weight(1f), onOpenTransfer)
                }

                HorizontalDivider(thickness = 1.5.dp, color = SlowInk)
                favoritesDock()
                Spacer(Modifier.height(6.dp))
            }
        }
    }
}

@Composable
private fun SmallBadge(text: String, borderColor: Color) {
    Box(
        Modifier
            .border(1.dp, borderColor, RoundedCornerShape(5.dp))
            .padding(horizontal = 5.dp, vertical = 1.dp)
    ) {
        Text(text, fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = borderColor, maxLines = 1)
    }
}

@Composable
private fun TagCircle(label: String, bg: Color) {
    Box(
        Modifier
            .clip(RoundedCornerShape(5.dp))
            .background(bg)
            .padding(horizontal = 5.dp, vertical = 1.dp),
        contentAlignment = Alignment.Center
    ) {
        Text(label, fontSize = 12.sp, fontWeight = FontWeight.Bold, color = Color.White)
    }
}

@Composable
private fun QuickBtn(label: String, accent: Color, modifier: Modifier, onClick: () -> Unit) {
    Box(
        modifier
            .height(44.dp)
            .border(1.5.dp, accent, RoundedCornerShape(10.dp))
            .clip(RoundedCornerShape(10.dp))
            .clickable(onClick = onClick)
            .padding(horizontal = 6.dp),
        contentAlignment = Alignment.Center
    ) {
        Text(
            label,
            fontSize = 14.sp,
            fontWeight = FontWeight.Bold,
            color = accent,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis
        )
    }
}
