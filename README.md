# momoBOOK 7 吋彩色版（V05）安全備份與精簡開放式改機指南

本專案整理自 **momoBOOK 7 吋彩色版（Kaleido 3）** 的實機唯讀備份與無損開放式改機全流程。所有工具皆針對 **macOS（Apple Silicon 實測通過）** 與 **Magisk systemless（不動 `super`／`/system` 分區）** 設計，並將「先取得可複核的原廠備份、寫入後強制讀回比對 SHA-256、隨時可刷回原廠 `boot_b`」作為最高原則。

> [!WARNING]
> **適用範圍與風險聲明**
> - 本工具與雜湊驗證僅對應實機型號：**momoBOOK 7 吋彩色版（`ME0701-C-N`，主板 `EPD108_A06`，Rockchip RK3566，2 GB RAM / 64 GB eMMC，Android 11）**，韌體 **`MOMO_EPD108_A06_T111_V05`**、啟用槽位 **`_b`**。
> - **切勿直接套用於黑白版（`EPD108_A03`）或其他韌體版本／槽位**，也**絕對不要拿別台機器或另一槽位的 `boot.img` 刷進自己的閱讀器**。
> - 改機屬非官方行為，會影響 momo／海柏特原廠保固，且官方未公開提供 V05 完整線刷包；操作前請務必完成備份並另存一份至外接硬碟或雲端。

---

## 一、實機完成狀態與達成功能

本機實測路徑為：**開機先透過原廠 Wi-Fi 更新至 V05（切至槽位 `_b`）→ 重置進工程模式開 ADB → 完整備份 → 無損 Root 與模組部署**，已完成全部實機驗收：

- **原廠備份（純唯讀、雙讀驗收）**：14 個關鍵分區＋前 4 MiB（`LBA 0–8191`，含二進位 Primary GPT 與 `RKNS` IDB/SPL），雙輪共 30 份映像（466 MiB），通過結構驗證與逐位元組比對（核心 `boot_b.img` 達成四讀一致）。
- **Magisk v31.1 Root（無損 systemless）**：僅修補本機原廠 `boot_b.img`，完全不動 `super`（`system`/`vendor`/`product`/`odm`）與 `boot_a`。
- **1.5 GiB LZ4 ZRAM**：解決原廠 2 GB RAM 且 Swap 為 0 的記憶體瓶頸（實測 `Swap: 1535 MiB`，Priority `32767`）。
- **Cromite SystemWebView 153（`153.0.8010.37`）**：透過 Magisk 無損取代原廠過舊的 Chromium 83，避免現代書城 App／圖書館網頁白畫面。
- **極簡電子紙桌面＋免 Google 商店生態**：安裝 **E-Ink Launcher** 與 **Aurora Store（v4.8.5）**，**完整保留原廠 momoBOOK**，可匿名安裝 **HyRead 3**、**Hami 書城**、Kobo、Readmoo、KOReader 等 App。
- **停用原廠 OTA 防切槽**：停用系統自動更新服務，避免 A/B 更新自動切槽導致改機失效。

---

## 二、目錄結構與 Git 規劃

外層目錄採「**程式碼／文件可進 Git，實機備份與外部下載留在外層**」分離設計：

```text
momobook/
├── momoBOOK工具/                     # 可直接 git init 進版控（已附 .gitignore）
│   ├── README.md                     # 本教學與避坑總整理
│   ├── 使用說明.md                    # 精簡指令速查
│   ├── HANDOFF.md                    # 完整研究、稽核與實機驗收歷程
│   ├── .gitignore                    # 自動排除 *.img / *.bin / *.apk / downloads / work / log
│   ├── 檢查閱讀器.command              # 唯讀檢查 USB 裝置列舉
│   ├── 備份14分區.command              # 唯讀 Maskrom 雙讀備份（14 分區＋前 4 MiB GPT/IDB）
│   ├── 1_解鎖與Root.command            # 修補本機 boot_b、寫入並讀回 96 MiB 核對 SHA-256
│   ├── 2_部署模組與安裝App.command      # 純 ADB 部署 ZRAM/WebView 模組與安裝 App
│   ├── 3_電子紙調校.command            # 選配：整合 momobook-tune（對比/翻頁加速/自動調光/殘影/HyRead 修復）
│   ├── 4_安裝molauncher桌面.command    # 選配：安裝專屬彩色電子紙桌面並安全移除舊桌面（防雙 HOME 當機）
│   ├── 5_安裝KOReader與EinkBro.command # 選配：安裝官方 arm64 KOReader + EinkBro 並推送繁中開源字型
│   ├── 套用待機圖.command              # 選配：同步 2026–2027 彩色待機日曆並安裝每日自動換圖排程
│   ├── 還原原廠boot_b.command          # 緊急／復原：寫回原廠 boot_b.img 並讀回核對
│   └── 內部/
│       ├── verify_v05.py             # 14 分區＋二進位 GPT/IDB 完整結構驗證器
│       ├── build_rk3566_loader.py    # 從官方 rkbin 可重現建置 RAM-only RK3566 Loader
│       ├── render_standby_calendar.py # 月曆版 Kaleido 3 待機圖排版器（1264×1680）
│       ├── generate_daily_2027.py    # 每日版 2027（＋2026 年底）台灣假日／二十四節氣待機日曆產生器
│       ├── build_anki_decks.py       # 彩色電子紙專屬 AnkiDroid 牌組產生器（400 張英／日／小二英文）
│       ├── anki_data/                # 4 套 Anki 牌組題庫資料
│       ├── SlowLifeHome.kt           # molauncher 專屬「主題 4 · 慢活日常（農民曆 × 牡羊座）」原始碼
│       ├── molauncher_theme4_slowlife.patch # 主題 4 整合至 HomeTheme / DashboardActivity 補丁
│       ├── molauncher_eink_root_fallback.patch # 修補 molauncher targetSdk 34 隱藏 API 改走 Root fallback
│       ├── license.txt               # rkdeveloptool 授權條款
│       ├── module_open/              # Magisk 無損模組原始檔（bootstrap.rc / system.prop / service.sh）
│       ├── 開發紀錄/                  # 設計規格與實作歷程
│       ├── (本機忽略) rkdeveloptool    # 本機編譯之 Pine64 rkdeveloptool
│       ├── (本機忽略) rk3566_loader_unrestricted.bin
│       ├── (本機忽略) downloads/       # 官方上游 APK（不進版控）
│       └── (本機忽略) work/            # 修補暫存檔與日誌（不進版控）
├── V05-recovery/                     # 實機私人備份映像（絕對不進 Git，請異地備份）
└── 參考資料/                          # 社群 PDF、截圖與第三方工具包（不進 Git）
```

---

## 三、完整操作流程（macOS）

### 事前準備

1. **硬體與連線**
   - 閱讀器充飽電至 **80% 以上**。
   - **Apple Silicon Mac 強烈建議使用外接 USB 2.0 Hub**（或 USB-A 轉 USB-C 線經 Hub 連接），避免 Maskrom 模式 USB 列舉失敗。
   - 操作期間**只連接這一台 momoBOOK**，執行備份或寫入時切勿拔線。
2. **Mac 端工具**
   ```bash
   brew install libusb cmake pkg-config python
   brew install --cask android-platform-tools
   ```
   - `rkdeveloptool` 採用開源 [pine64-org/quartz-bsp/rkdeveloptool](https://gitlab.com/pine64-org/quartz-bsp/rkdeveloptool) 編譯置於 `內部/rkdeveloptool`。
3. **先更新至 V05，再開啟隱藏工程模式與 ADB**
   - **本機實測是開機先連 Wi-Fi 跑原廠系統更新到 V05**，才進行重置與進工程模式。彩色版出廠舊版（如 V02）進工程模式可能不會開啟 ADB，先升到 V05 才會開（更新後啟動槽位會切到 `_b`，而 `_a` 保留舊版；**改機完成後就必須停用 OTA**）。
   - 在閱讀器執行「**設定 → 系統重置**」（會清除本機資料）。
   - 重開停在歡迎畫面（**不要按「開始」**），依序點擊螢幕角落兩輪：**右上 → 左下 → 右下 → 右上 → 左下 → 右下** 進入 MMI 工程模式。
   - 連接 Mac，切換 USB 模式為「文件傳輸」並允許 USB 偵錯授權；在終端機確認：
     ```bash
     /opt/homebrew/bin/adb devices -l
     ```
     應顯示單一台 `model:momoBOOK` 且狀態為 `device`。
4. **重建上游二進位元件（若從全新 Git clone 開始）**
   - **RAM-only RK3566 Loader**：從官方 `rockchip-linux/rkbin` 取得 `bin/rk35/rk3566_ddr_1056MHz_v1.26.bin` 與 `bin/rk35/rk356x_usbplug_v1.17.bin`，執行：
     ```bash
     python3 內部/build_rk3566_loader.py <ddr.bin> <usbplug.bin> 內部/rk3566_loader_unrestricted.bin
     ```
     產物釘選 SHA-256：`c6215f332cb0d348cd4b541416574e42828712dfd790b177457445b0c5612263`（刻意不含 `FlashBoot`，只能載入 RAM，無法寫入 Flash）。
   - **官方開源 APK**（放入 `內部/downloads/`，腳本皆有釘選 SHA-256 核對）：
     - Magisk `v31.1`（`topjohnwu/Magisk`）
     - Cromite `arm64_SystemWebView.apk` `v153.0.8010.37`（`uazo/cromite`）
     - Aurora Store `v4.8.5`（F-Droid 官方 `com.aurora.store_77.apk`）
     - E-Ink Launcher `v0.1.8.3`（`Modificator/E-Ink-Launcher` `app-home-release.apk`）

---

### Step 1：唯讀備份原廠分區（必做，先備份再動手）

在 macOS 原生終端機執行：

```bash
./檢查閱讀器.command
./備份14分區.command
```

- 流程會核對 V05 槽位 `_b` 與電量 ≥ 80%，進入原廠 Loader → Maskrom → 載入 RAM-only Loader → 雙讀 **14 分區＋前 4 MiB 二進位 GPT／IDB（共 30 份映像，466 MiB）** → 跑完 [verify_v05.py](內部/verify_v05.py) 結構驗證與兩輪 SHA-256 比對 → 自動重開機。
- 完成後資料夾會自動命名為 `../V05-recovery/YYYYMMDD-HHMMSS-V05-B-14分區+GPT-xxxxxx/`。
- **請立刻把這個備份資料夾複製一份到外接硬碟或雲端保存！**（若顯示「未完成」的資料夾，禁止用於還原。）

---

### Step 2：解鎖與植入 Magisk v31.1（僅寫入 `boot_b`）

確認 Step 1 備份完成且閱讀器正常開機後執行：

```bash
./1_解鎖與Root.command
```

- 依提示確認資訊後輸入大寫 `YES`。
- 腳本會在裝置上執行官方 `boot_patch.sh` 修補本機原廠 `boot_b.img`、注入 `overlay.d/bootstrap.rc`，拉回 Mac 補齊至 96 MiB 並通過結構驗證後才寫入 `boot_b`。
- **安全閘門**：寫入後會立刻讀回整顆 96 MiB 核對 SHA-256，**完全一致才重開機**；開機後自動驗收 `ro.build.type=userdebug`、`uid=0(root)` 並補齊 `/data/adb/magisk/`。

---

### Step 3：部署 ZRAM／WebView 模組與安裝 App（純 ADB，不動分區）

```bash
./2_部署模組與安裝App.command
```

- 推送並掛載 `/data/adb/modules/momobook_open`（1.5 GiB LZ4 ZRAM、LMKD PSI 記憶體參數、Cromite WebView 153＋`.replace`、遮蔽原廠常駐 `StressTest`）。
- 安裝 Magisk App、Aurora Store、E-Ink Launcher 並設為預設桌面，停用原廠 OTA，**保留原廠 momoBOOK**。
- 自動重開並驗收 `/proc/swaps`（`zram0`）與 `dumpsys webviewupdate`（`153.0.8010.37`）。

---

### Step 4：在閱讀器上安裝書城 App

1. 拔除傳輸線、連上 Wi-Fi。
2. 開啟 **Aurora Store** → 選擇 **「匿名登入」**（免 Google 帳號）。
   - 若安裝時遇到系統攔截，可進 Aurora Store 設定 → 安裝程式改選 **Root 安裝程式**（Magisk 彈窗選允許）。
3. 搜尋安裝所需的書城（例如 **HyRead 3**、**Hami 書城**），搭配原本保留的 **momoBOOK** 即可同時使用。

---

### Step 5（選配）：彩色電子紙進階調校（整合 `ilshang2/momobook-tune`）

```bash
./3_電子紙調校.command
```

- 純 ADB／Root 設定、不動分區，隨時可透過 `momotune.sh reset`／`contrast default`／`fast off` 一鍵還原：
  - 安裝官方 **`momotune` v0.5.2 App**（可直接在閱讀器調單一 App 的刷新模式／DPI／每 N 頁全刷清殘影）。
  - 設定 Rockchip 彩色驅動隱藏硬體對比 **`persist.vendor.rkcfa.contgain = 80`**（原廠 `64`，顯著改善 Kaleido 3 偏淡）。
  - 開啟不升壓翻頁加速（`fast on`，CPU ≥ `1104 MHz`／GPU ≥ `600 MHz`，仍在最低 `825 mV` 電壓檔，翻頁快約 31%）。
  - 開啟原廠隱藏的**自動調光＋自動色溫**（`light auto on`，重開機生效）。
  - 自動對已安裝的 HyRead／Hami 書城／momoBOOK 進行 AOT `speed` 預編譯、設定每 10 頁自動全刷，並對 HyRead 套用 **Cromite WebView `PartitionAllocDanglingPtr` 繪本防閃退修復**。

---

### Step 6（選配）：換裝 `tbdavid2019/molauncher` 專屬彩色電子紙桌面

若想要整合「經典儀表板／預言家日報／中華民國辦公日曆」3 種主題、即時天氣、粉圓／芫荽字型、頂部一鍵「全刷」，並把 `momobook-tune` 調校介面直接收進桌面設定頁：

1. 本機使用 JDK 17 ＋ Android SDK（Platform 34）自 [tbdavid2019/molauncher](https://github.com/tbdavid2019/molauncher) 編譯 `./gradlew --no-daemon :app:assembleDebug`，將產出的 `app-debug.apk` 複製至 `內部/downloads/molauncher-debug.apk`。
2. 執行安裝與切換腳本：
   ```bash
   ./4_安裝molauncher桌面.command
   ```
   - 腳本會自動授予 `appwidget`、`WRITE_SECURE_SETTINGS`、`MANAGE_EXTERNAL_STORAGE` 與 Magisk Root 權限，切換預設桌面為 `local.momobook.dashboard/com.saranomy.nolauncher.DashboardActivity`，**並自動以 Root 解除安裝原本的 `E-Ink Launcher`（`cn.modificator.launcher`）及檢查絕不可殘留 `ResolverActivity`，防止雙第三方 HOME 桌面造成 `system_server` 反覆重啟**（若舊桌面啟用過鎖屏「裝置管理員」而出現 `DELETE_FAILED_DEVICE_POLICY_MANAGER`，腳本會自動開啟設定頁引導停用）。

---

### 緊急救磚／還原原廠 `boot_b`

若改機後想恢復原廠開機映像，或發生無法開機情況：

```bash
./還原原廠boot_b.command
```

- 輸入大寫 `RESTORE` 確認。
- 支援**一般開機（ADB）**與**已在 Maskrom 模式（無法進系統時）**兩種入口，寫回本機原廠 `boot_b.img` 並讀回核對 SHA-256 完全一致才重開機。
- 若要完全回到出廠狀態，開機後於閱讀器「**設定 → 系統重置**」清除資料即可（或先在 Magisk 停用／移除模組）。

---

## 四、本次實戰踩過的雷（完整避坑紀錄）

| # | 踩到的雷 / 現象 | 真正的技術原因 | 解法與防呆設計 |
|---|---|---|---|
| 1 | **原廠 Loader 讀 `boot_b` 全部都是 `0xCC`**（兩次實測逐位元組相同，找不到 `ANDROID!`） | Rockchip U-Boot（`cmd/rockusb.c` `RKUSB_READ_LIMIT_ADDR`）與官方未修補 `usbplug` 皆寫死 **32 MiB（`0x10000` sectors）讀取上限**，超過不報錯而是靜默 `memset(buf, 0xcc, ...)`；`boot_b` 起於 136 MiB。 | 切進 BootROM **Maskrom** 載入移除上限的 **RAM-only RK3566 Loader**（本專案以官方 `rkbin` `v1.26`＋`v1.17` 僅改 2 條 `b.hs` 為 `nop` 可重現建置）。 |
| 2 | **Apple Silicon Mac 直連 USB-C 進 Maskrom 找不到裝置** | Apple Silicon USB-C 控制器直連 Rockchip BootROM 常發生列舉失敗（`!registered, !matched`）。 | 改經**外接 USB 2.0 Hub** 連接即可穩定辨識；若卡在 Maskrom 黑畫面，**長按電源鍵 15–20 秒**強制重開回 Android。 |
| 3 | **社群教學寫死「還原 `boot_a.img`」** | 本機實測 `boot_a`（`builder@ubuntu18-builder`）與 `boot_b`（`wangyuhua@ubuntu`，V05）為**不同版本**，且目前啟用槽位為 `_b`；刷錯槽會導致系統不相容。 | 全流程檢查 `ro.boot.slot_suffix == _b`，只讀寫 `boot_b`，絕不跨槽混用。 |
| 4 | **修補後 `boot_b` 直接寫回與讀回 SHA-256 不一致** | `magiskboot repack` 產出約 78 MiB，而 `read-partition` 會讀出整顆 96 MiB，尾端殘留舊資料會導致雜湊比對失敗。 | 寫入前先將修補檔以 `0x00` 補齊至精準 `100,663,296` bytes（96 MiB），再執行結構驗證、寫入與 96 MiB 完整讀回核對。 |
| 5 | **`rkdeveloptool read` 長度參數單位陷阱** | Pine64 版 `rkdeveloptool` 的 `read` 第二參數為**位元組數**（4 MiB 須傳 `4194304`），不同於部分 Rockchip 工具傳 sector 數（`8192`）。 | 讀原始碼確認後固定傳位元組數，並由 `verify_v05.py` 強制檢查檔案大小與 GPT CRC32。 |
| 6 | **離線驗證過鬆或過嚴的兩面坑** | ① 只看 `ANDROID!` 與雙讀相同會放過全零／全 `0x55`；② 嚴格要求每 4 KiB 皆非全零又會誤殺 29.5 MiB 未壓縮 ARM64 核心內合法的零填充對齊頁；③ 原廠停用 AVB 的 `vbmeta` 合法為 `flags=2, auth=0, aux=0`。 | `verify_v05.py` 改採 8 視窗多樣性＋整段 gzip ramdisk CRC32 解壓＋CPIO 驗證＋DTB FDT 檢查＋合法 `AVB0 flags=2` 判斷＋`trust` 空保留區相容。 |
| 7 | **雞生蛋安裝鎖與 `Magisk environment incomplete`** | 原廠 `MoanFunApi` 檢查 `ro.build.type == "user"` 會擋 `adb install`，未裝 Magisk App 前 `su` 又拒絕 UID 2000；離線修補亦會漏掉 `/data/adb/magisk/` 導致模組不載入。 | 用 `overlay.d/bootstrap.rc` 在首開即解除安裝鎖並授權 UID 2000，開機後立刻從 Magisk APK 補齊全部檔案至 `/data/adb/magisk/` 並修正 `chown`/`chcon`。 |
| 8 | **ZRAM `service.sh` 與 WebView 掛載失效** | `swapon` 參數順序或 PATH 不對會靜默失敗；原廠 `/product/app/webview/oat/` 殘留 v83 快取會干擾新版 WebView；Android 11 下非 root 讀 `/proc/swaps` 會 `Permission denied`。 | `service.sh` 背景延遲並用 `/system/bin/swapon -p 32767 /dev/block/zram0`；WebView 模組目錄放空 `.replace` 並清 `package_cache`；驗收改由 `su` 讀 `/proc/swaps`。 |
| 9 | **巢狀引號導致 `su -c` 內變數被提前展開** | `adb shell '/debug_ramdisk/su -c "... \"$MOD\" ..."'` 會讓外層 shell 把 `$MOD` 展開為空字串（變成複製到 `/`）。 | 腳本改用明確絕對路徑＋單引號包覆，完全避免 shell 巢狀展開。 |
| 10 | **彩色版 Kaleido 3 畫面偏灰／偏淡** | Kaleido 3 彩膜物理底色較暗，且 Rockchip CFA 彩色處理器真正的硬體對比參數 `persist.vendor.rkcfa.contgain`（原廠 64）未開放於原廠介面。 | 調高前光、切回清楚模式（GC16），並透過 `3_電子紙調校.command` 將 `persist.vendor.rkcfa.contgain` 設為 `80`（盲測最佳，或依喜好試 `96`）。 |
| 11 | **同時保留兩個第三方 HOME 桌面導致 `system_server` 反覆重啟（實機踩到！）** | 墨案／momoBOOK 系統在兩個 `isDefault=true` HOME 並存時，`resolve-activity` 會變成 `ResolverActivity`，觸發 `RootWindowContainer.allResumedActivitiesIdle` `NullPointerException` 導致 `system_server` 每十幾秒崩潰重啟；且若舊桌面（E-Ink Launcher）曾開過「裝置管理員（鎖屏）」，`pm uninstall` 會被 `DELETE_FAILED_DEVICE_POLICY_MANAGER` 擋住。 | ① `set-home-activity` 須填完整類別名 `local.momobook.dashboard/com.saranomy.nolauncher.DashboardActivity`；② 若已在重啟迴圈來不及點設定，先以 Root 執行 `pm disable cn.modificator.launcher/.Launcher` 立刻止血，再停用裝置管理員並卸載；③ `4_安裝molauncher桌面.command` 已補上自動偵測與強制驗證絕無 `ResolverActivity`。 |
| 12 | **HyRead 搭配 Cromite WebView 看繪本閃退** | Cromite 新版啟用 `PartitionAllocDanglingPtr` 與 HyRead 繪本檢視器衝突。 | `3_電子紙調校.command` 會自動寫入 `/data/local/tmp/webview-command-line` 停用該旗標並對 `com.hyread.reader.v3` 套用持久化設定。 |
| 13 | **`molauncher` 內「閱讀增豔 (90/62/75)」點了無反應** | `molauncher` 的 `targetSdk = 34`，透過反射呼叫 Android 隱藏 API `ServiceManager.getService("eink")` 在 Android 11 會被系統擋掉而靜默失敗。 | 本專案編譯版已修補 `EinkController.kt` 與 `DevicePanelProfile.kt`（反射失敗時自動 fallback 到 Root `service call eink 5` 與 `/system/bin/getprop`），「閱讀增豔／原廠」、「全刷」與單 App DPI 皆可正常運作；或直接使用 `momotune.sh color ...`。 |

---

## 五、務必小心的事項（安全邊界）

1. **不可復原邊界**：本機 14 分區＋前 4 MiB 備份**不含 `super`（6 GiB）與 `userdata`（51.2 GiB）**。日後安裝任何模組或 App，**絕不可直接修改 `/system`、`/product`、`/vendor`（也就是 `super`）**，一律只走 Magisk systemless 模組。
2. **嚴禁開啟原廠系統更新（OTA）**：OTA 更新會寫入另一個槽位並切換啟動槽，輕則改機與 Root 全部失效，重則在已修改狀態下觸發異常。`2_部署模組與安裝App.command` 已停用 `com.abupdate.fota_demo_iot` 與 `android.rockchip.update.service`，請勿重新啟用。
3. **寫入讀回不符時絕不重開機**：只要留在 Maskrom 模式，就能直接重寫或執行 `還原原廠boot_b.command`；一旦在映像損毀狀態下重開機，可能必須依賴硬體救援。
4. **硬體與系統禁區（切勿亂寫）**：
   - 嚴禁寫入 `persist.sys.mogu.refresh_type=4`（畫面會凍住）、`persist.vendor.rkcfa.decolor=1`（整機變純黑白）及面板電壓 `pmic_vcom`。
   - 嚴禁同時啟用兩個第三方 HOME 桌面 App（會造成 `system_server` 當機重啟）。
5. **備份異地留存**：本機雙讀兩份目前在同一顆 Mac 硬碟上，請務必將 `V05-recovery/20261219-010148-V05-B-14分區+GPT-d4_6kunz/` 複製一份到雲端或外接硬碟。
6. **不要把第三方未稽核 Loader 當成安全檔**：即使檔名相同，務必只使用從官方 `rockchip-linux/rkbin` 可重現建置、或已逐位元組比對稽核過的 RAM-only Loader。

---

## 六、之後可以做的自由選擇（進階客製化）

系統已經是乾淨的 Magisk 無損架構，日後任何時候都可以依需求自由調整，不用重刷底層：

### 1. 調整 Kaleido 3 色彩對比與鮮豔度（免重刷，隨時可回復原廠）

- **最推薦（Rockchip CFA 硬體對比，每幀生效且重開機保留）**：
  ```bash
  # 盲測最佳對比 80（可依喜好試 72–96；還原原廠設為 64 或 resetprop -p --delete）
  /opt/homebrew/bin/adb shell "/debug_ramdisk/su -c 'setprop persist.vendor.rkcfa.contgain 80'"
  ```
- **官方飽和度／亮度／深度（合法範圍 `0–100`，原廠為 `80 / 60 / 70`，透過 `momotune.sh` 呼叫 `eink` 服務安全寫入）**：
  ```bash
  # 提高飽和度與深度（還原原廠用 color default）
  /opt/homebrew/bin/adb shell "sh /data/local/tmp/momotune.sh color saturation 95"
  /opt/homebrew/bin/adb shell "sh /data/local/tmp/momotune.sh color depth 85"
  /opt/homebrew/bin/adb shell "sh /data/local/tmp/momotune.sh full"
  ```

### 2. 更換喜歡的桌面（Launcher）

切記**同時只保留一個第三方 HOME 桌面**（換新桌面後移除舊的）：
- **`tbdavid2019/molauncher`（推薦，整合 `4_安裝molauncher桌面.command`）**：專為 momoBOOK 黑白／彩色版打造，含 3 種主題（儀表板／預言家日報／民國辦公日曆）、即時天氣、粉圓／芫荽字型、頂部一鍵全刷與內建 `momobook-tune` 調校介面。
- **`E-Ink Launcher`（`Modificator/E-Ink-Launcher`）**：極簡純白方格，體積僅 300 KB。
- **`NoLauncher` / `inkOS`**：極簡清單或文字風電子紙桌面。

安裝新桌面後，執行即可切換預設 Home（別忘記 `adb uninstall` 移除舊桌面）：
```bash
/opt/homebrew/bin/adb shell "/debug_ramdisk/su -c 'cmd package set-home-activity <套件名>/<Activity名>'"
```

### 3. 商店生態選擇：Aurora Store vs. 精簡版 Google Play（MindTheGapps）

- **目前方案（Aurora Store，推薦）**：不掛 GMS，省下約 200–250 MB 常駐 RAM，對 2 GB 機型最順暢，適合 HyRead、Hami 書城、momoBOOK、KOReader。
- **若日後某個 App 強制依賴 Google Play 服務／帳號登入／內購**：可參考 `kywk` 第 04 篇，從 `MindTheGapps-11.0.0-arm64` 僅抽 9 個核心檔案併入 `/data/adb/modules/momobook_open/` 無損掛載（不喜歡隨時移除模組即可復原）。

### 4. 進一步省電與記憶體瘦身（皆可隨時 `pm enable` 復原）

```bash
# 若不用原廠懸浮球（常駐約 19 MB）或系統內建動態桌布／保護程式：
/opt/homebrew/bin/adb shell "/debug_ramdisk/su -c 'pm disable-user --user 0 com.moan.floatball'"
/opt/homebrew/bin/adb shell "/debug_ramdisk/su -c 'pm disable-user --user 0 com.android.dreams.basic'"
/opt/homebrew/bin/adb shell "/debug_ramdisk/su -c 'pm disable-user --user 0 com.android.wallpaper.livepicker'"
```

### 5. 額外備份 `super` 分區（選配）

目前 14 分區＋GPT 足以復原所有只動 `boot_b` 的修改；若日後想連 6 GiB 系統分區都留底，只需在 Maskrom 載入同一份 RAM-only Loader，確認 Mac 有至少 13 GiB 可用空間後執行 `rkdeveloptool read-partition super super.img` 即可（同樣建議雙讀核對 SHA-256）。

---

## 七、參考資料、備註與上游專案

### 社群技術文章與工具包（附來源與適用備註）

| 來源 | 連結 | 備註與適用性 |
|---|---|---|
| `kywk`〈momoBOOK 開放式改機〉系列 | https://kywk.github.io/moco/utilities/android/momobook/ | **獨立深度逆向來源（黑白版 `EPD108_A03` V04、Apple Silicon Mac）**。不可直接套用其黑白版映像，但本專案受惠極深：確認 `uboot_b` 32 MiB `0xCC` 機制、Apple Silicon 進 Maskrom 需改經 **USB 2.0 Hub**、官方 `rkbin` `rk3566_ddr_1056MHz_v1.26`＋`rk356x_usbplug_v1.17` 配方、`overlay.d/bootstrap.rc`、`/data/adb/magisk` 補齊、ZRAM `service.sh` 與 Cromite WebView `.replace` 做法。 |
| 知珩〈momoBOOK 彩色機開放式改機實戰〉 | https://vocus.cc/article/6b1e52eefd89780001975f01 | **彩色版 `EPD108_A06` V02→V05 案例（Windows 環境）**。文中連結至 `LZ-cpu326/momobook-open`（與 `polinli/momobook-open` 共用同一 commit，三者屬同一單一來源案例，不可視為多份獨立證據）；確認彩色機須先升至 V05 才能從工程模式開 ADB。 |
| 企鵝開放系統工具包（`local.penguin.library`）／`@lln_ming` 新手改造說明書 PDF | （社群流傳壓縮檔，未收錄於本 repo） | **僅作概念與 Kaleido 3 顯色參數參考，未直接執行其腳本**。注意事項：① 原版說明書還原寫死刷回 `boot_a.img`，不適用於 V05 `_b` 槽位；② 內附 `rk356x_spl_loader_patched.bin` 經我們與 Radxa 官方原檔 `rk356x_spl_loader_ddr1056_v1.10.111.bin` 逐位元組比對，證實僅改 8 bytes（解除 32 MiB 上限＋重算 CRC32，無惡意程式），但本專案改由 Rockchip 官方 `rkbin`（明確對應 RK3566）可重現建置；③ 內含的 `persist.sys.mogu.color_*` Kaleido 3 顯色參數已整理於第六節供選配。 |
| `ilshang2/momobook-tune` | https://github.com/ilshang2/momobook-tune | **彩色版 `ME0701-C-N` V05 專屬電子紙調校專案（Apache-2.0，附實測數據與預編 APK）**。解鎖原廠隱藏的每 App 刷新／DPI／全刷間隔、自動調光＋色溫、不升壓翻頁加速（CPU `1104MHz`／GPU `600MHz`，快 31%）與隱藏 RKCFA 硬體彩色對比 `persist.vendor.rkcfa.contgain`，並記錄 `refresh_type=4`、`rkcfa.decolor=1` 與雙 HOME 桌面當機避坑。本專案 `3_電子紙調校.command` 直接整合此專案。 |
| `tbdavid2019/molauncher` | https://github.com/tbdavid2019/molauncher | **2026-12-19 已全面更新支援黑白（`A03`）與彩色（`A06` / Kaleido 3）雙版本（AGPL-3.0）**（早先舊版曾僅限黑白版）。提供 3 主題電子紙閱讀桌面、台灣假日辦公日曆、Open-Meteo 天氣、粉圓／芫荽字型、頂部一鍵全刷，並整合 `momobook-tune` 設定介面與 HyRead Cromite WebView 繪本閃退修復；需本機以 JDK 17 ＋ Android SDK 34 編譯 APK（見 `4_安裝molauncher桌面.command`）。 |

### 官方與開源上游元件

- Rockchip 官方 `rkbin`：https://github.com/rockchip-linux/rkbin
- PINE64 `rkdeveloptool`：https://gitlab.com/pine64-org/quartz-bsp/rkdeveloptool
- Magisk（`v31.1`）：https://github.com/topjohnwu/Magisk
- Cromite SystemWebView（`v153.0.8010.37`）：https://github.com/uazo/cromite
- Aurora Store（`v4.8.5`）：https://gitlab.com/AuroraOSS/AuroraStore ／ F-Droid `com.aurora.store`
- KOReader（`v2026.07.1`）：https://github.com/koreader/koreader
- EinkBro（`v16.7.1`）：https://github.com/plateaukao/einkbro
- E-Ink Launcher（`v0.1.8.3`）：https://github.com/Modificator/E-Ink-Launcher

---

## 八、AI 協作與開發歷程備註

- **前期嘗試（Codex）**：完成了早期本機環境檢查、共用區備份與 `rkdeveloptool` 編譯，但在原廠 Loader 兩次讀出全 `0xCC` 後卡關，未能找出可靠的無遮蔽唯讀備份方案與完整結構驗證機制。
- **後續突破與完賽（Antigravity）**：接手 [HANDOFF.md](HANDOFF.md) 後完成公開技術資料查證、定位 Rockchip 32 MiB `RKUSB_READ_LIMIT_ADDR` 根因、下載 Radxa 官方原檔逐位元組稽核第三方 Loader、改以 Rockchip 官方 `rkbin` 撰寫可重現建置腳本產出 RAM-only RK3566 Loader、補強 14 分區＋二進位 GPT／IDB 結構驗證與離線模擬測試，最終順利完成實機 30 份雙讀備份、Magisk v31.1 無損解鎖、1.5 GiB ZRAM 與 Cromite WebView 153 實機驗收。
