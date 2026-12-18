# momoBOOK 彩色版 V05 原廠備份與研究交接

更新時間 2026-12-19 01:48（台北）。專案目錄結構：可進版控的程式碼與文件置於 `~/Downloads/momobook/momoBOOK工具`（完整教學與避坑總結見 `README.md`），實機備份置於外層 `~/Downloads/momobook/V05-recovery`，外部參考檔置於 `~/Downloads/momobook/參考資料`。

**目前狀態：原廠備份與精簡開放式改機皆已實機完成並驗收通過！**
- **原廠備份**：14／14 分區＋前 4 MiB 二進位 GPT／IDB（`lba0_8191.img`），雙讀共 30 份映像（466 MiB）保存於 `../V05-recovery/20261219-010148-V05-B-14分區+GPT-d4_6kunz/`（`boot_b` 達成四讀一致 `a73d6537...`）。
- **開放式改機（實機驗收通過，不動 `super`）**：
  - `1_解鎖與Root.command`：以本機原廠 `boot_b.img` 植入官方 Magisk v31.1＋`overlay.d/bootstrap.rc`，補齊 96 MiB 並寫入 `boot_b`、讀回 96 MiB SHA-256 完全一致（`35482bc80f543cd03dda6291e232bc3cf60e8a6dc7f34be687323f25e84325c3`），開機確認 `ro.build.type=userdebug`、`uid=0(root)`、補齊 `/data/adb/magisk/`。
  - `2_部署模組與安裝App.command`：無損掛載 `/data/adb/modules/momobook_open`（1.5 GiB LZ4 ZRAM、Cromite WebView `153.0.8010.37`＋`.replace`、LMKD PSI、遮蔽 StressTest），安裝 Magisk App、Aurora Store 4.8.5、E-Ink Launcher，保留原廠 momoBOOK，停用原廠 OTA。
  - 實機驗收：`Swap: 1535 MiB`（`/dev/block/zram0`，Priority `32767`）；`Current WebView package: (com.android.webview, 153.0.8010.37)`（`relros 2/2`）。
- **已備妥退路**：`還原原廠boot_b.command`（支援 ADB 或直接從 Maskrom 刷回原廠 `boot_b.img` 並讀回驗證，已通過離線模擬，尚未實機觸發還原）。
- **待使用者自行處理**：將 `V05-recovery/20261219-010148-V05-B-14分區+GPT-d4_6kunz/` 異地備份至外接硬碟或雲端；於閱讀器透過 Aurora Store 安裝 HyRead 3 與 Hami 書城。

## 2026-12-19 01:05 最新進度摘要

### 1. 公開研究與來源稽核結論
- **`0xCC` 遮蔽根因已證實**：Rockchip U-Boot（`cmd/rockusb.c` `RKUSB_READ_LIMIT_ADDR`）與官方未修補 `usbplug` 均設 32 MiB（`0x10000` sectors）讀取上限，超過即靜默 `memset(buf, 0xcc, ...)`。對照本機 `GPT.txt`，`boot_b` 起於 LBA `278528`（136 MiB），故原廠 Loader 必然全為 `0xCC`。
- **官方韌體與維修**：`MOMO_EPD108_A06_T111_V05` 無公開官方線刷包／OTA 包／原廠唯讀匯出工具；授權維修商海柏特（宏碁旗下）明載檢修可能清除資料，無證據可指定刷回 V05；墨案 Moaan 官網無公開客製線刷包。
- **社群來源整理**：
  - [方格子知珩（2026-12-13）](https://vocus.cc/article/6b1e52eefd89780001975f01) 連結 `LZ-cpu326/momobook-open`，證實其與 `polinli/momobook-open` 屬**同一單一來源案例**（彩色 `EPD108_A06` V02→V05、Windows）。
  - [kywk 技術系列](https://kywk.github.io/moco/utilities/android/momobook/01-%E7%A1%AC%E9%AB%94%E6%9E%B6%E6%A7%8B%E8%88%87%E5%B0%81%E9%8E%96%E6%A9%9F%E5%88%B6%E5%88%86%E6%9E%90/) 為獨立技術來源（黑白 `EPD108_A03` V04 槽位 `_b`、Apple Silicon Mac），反組譯證實 `uboot_b` 32 MiB 限制、Fastboot 無 `fetch`、以及 Apple Silicon 直連 Maskrom 易列舉失敗須改用 USB 2.0 Hub。兩者皆尚未記錄實機回刷還原驗收。
- **既有企鵝工具包 Loader 稽核**：下載 Radxa 官方原檔 `rk356x_spl_loader_ddr1056_v1.10.111.bin`（SHA-256 `d7cfd619870cebe5a69e365796709d5ba1fc0294a84ae63357a9d189074dc100`）與本機 `rk356x_spl_loader_patched.bin`（`4fbec301...`）逐位元組比對，僅 8 bytes 差異（`usbplug +0x94b8` 將 `mov w9, #0x10000` 改為 `mov w9, #-1`＋尾端 CRC32），無惡意植入，但 `UsbHead` 內 `usbplug` 雜湊未同步更新且基底為 `rk3568` DDR v1.10。

### 2. 自建可稽核 RAM-only RK3566 Loader 與強化驗證工具
- **`momoBOOK工具/內部/build_rk3566_loader.py`**：從 Rockchip 官方 `rockchip-linux/rkbin`（`RK3566MINIALL.ini`）釘選下載 `rk3566_ddr_1056MHz_v1.26.bin`（`9966c21a...`）與 `rk356x_usbplug_v1.17.bin`（`4038b785...`），僅將兩處 `b.hs` 改為 `nop`（`0xa0a4`、`0xa1a4`），重算完整 `RKNS` `UsbHead` SHA-256 與 Rockchip CRC32，且 `loader num = 0`（不含 FlashBoot，僅能載入 RAM）。
- **產出檔**：`momoBOOK工具/內部/rk3566_loader_unrestricted.bin`（162,069 bytes，SHA-256 `c6215f332cb0d348cd4b541416574e42828712dfd790b177457445b0c5612263`），已通過 `rkdeveloptool unpack` 與本機彩色版 V05 實機 Maskrom 載入驗證（證實本機未燒死 Secure Boot OTP）。
- **`momoBOOK工具/內部/verify_v05.py`**：升級為完整結構驗證（Android Boot v0–v4 含 ARM64／整段 gzip CRC32＋CPIO／DTB FDT、`AVB0` 含原廠 `flags=2` 未簽章、`DTBO`+`FDT`、`FIT`、`trust` 空保留區、`waveform`、以及 `lba0_8191.img` 二進位 Primary GPT CRC32＋21 分區＋`RKNS` IDB/SPL）。

### 3. 正式備份成果與驗收紀錄
- **正式備份目錄**：`V05-recovery/20261219-010148-V05-B-14分區+GPT-d4_6kunz/`（主目錄 15 檔＋`second/` 15 檔，共 30 份映像）。
- **本機獨立驗收**：
  - `shasum -a 256 -c SHA256SUMS.txt`：主目錄與 `second/` 均 15/15 通過。
  - `cmp` 主目錄 vs `second/`：15/15 逐位元組完全一致。
  - 跨工作階段比對前兩次中間實測：13 檔達成**三讀一致**，`boot_b.img` 達成**四讀一致**（`a73d653741ff8d56816307651cabb729d59af69be4fdb246f37fa99351da6d5f`）。
  - 確認 `boot_a.img`（`fe153f28...`，`builder@ubuntu18-builder`）與 `boot_b.img`（`a73d6537...`，`wangyuhua@ubuntu`）不同槽位不同版本，絕不可混用。
  - 舊的 4 個未完成暫存目錄（約 520 MiB）已於 2026-12-19 01:07 經使用者確認刪除，比對紀錄與雜湊已留存於 `V05-recovery/README.md`。
- **尚未涵蓋與後續前提**：
  - 備份不含 `super`（6 GiB）與 `userdata`（51.2 GiB）；建議先將 `20261219-010148-V05-B-14分區+GPT-d4_6kunz/` 異地備份至外接硬碟或雲端。
  - 後續若討論改機（如 Magisk Root＋ZRAM＋新版 WebView＋客製桌面），須嚴守「只修改 `boot_b` 並採 Magisk systemless 模組、不動 `super`、寫入後立即讀回比對 SHA-256 才重開、停用原廠 OTA 避免切槽」，且須經使用者明確確認才可寫入裝置。

---

## 一、實機與環境（歷史交接留存）

- 【本機紀錄】momoBOOK 7 吋彩色版，Android 11，完整韌體 `MOMO_EPD108_A06_T111_V05`，當時開機槽位 `_b`（`boot_b`）。見 `V05-recovery/layout.txt`。本次整理未重新連線。
- 【社群資料】對應產品型號 ME0701-C-N，主板 EPD108_A06，Kaleido 3，Rockchip RK3566，2 GB RAM，64 GB eMMC。未逐項實機驗證。黑白版 EPD108_A03 的經驗不能直接套用。
- 【使用者回報及歷史紀錄】Apple Silicon MacBook Pro，macOS。閱讀器已重置，曾進入 MMI2，選擇文件傳輸並完成 ADB 授權。最後確認仍為原廠系統，未 Root、未刷機。

## 二、目標與驗收條件

保留這台閱讀器改機前的原始映像。範圍依 `momoBOOK工具/內部/verify_v05.py`，每輪 229 MiB，兩輪共 458 MiB。

| 分區 | 每個容量 |
|---|---:|
| `security`、`uboot_a`、`uboot_b`、`trust_a`、`trust_b`、`misc`、`dtbo_a`、`dtbo_b` | 4 MiB |
| `waveform` | 2 MiB |
| `vbmeta_a`、`vbmeta_b`、`baseparameter` | 1 MiB |
| `boot_a`、`boot_b` | 96 MiB |

1. 保存原機版本、當時槽位、分區名稱及容量。現有 GPT 文字清單不能取代二進位分區表。
2. 每個分區獨立讀取兩次，保存兩組共 28 份映像。逐一核對容量、位元組及 SHA-256，保留可複核的清單。
3. 排除空白、固定填充值及遮蔽資料，依分區用途判讀。另驗證 Android 開機映像的內部結構，不能只看檔頭或兩次雜湊相同。
4. 不拿其他機器或另一槽的映像代替。14 個分區未涵蓋 `super` 和 `userdata` 等資料，不能保證整機還原。實際還原尚未驗證。

## 三、兩次實機測試及失敗證據

2026-12-18，使用者在 Mac 原生終端機執行自製工具，使用 ADB、libusb、rkdeveloptool 及原廠 Loader。兩次都取得 GPT，讀取第一個分區 `boot_b` 後因檔頭錯誤停止，未進入第二輪。這是兩次相同失敗，不能算完成雙讀驗收。

- 第一次（22:18）存於 `V05-recovery/20261218-221827-未完成-a_f8kquk/`，使用者回報 USB-C 直連。
- 第二次（23:27）存於 `V05-recovery/20261218-232705-未完成-ydzfo0fy/`，原計畫透過 Hub 交叉測試，實際接法未確認。
- 【已驗證】兩份 `GPT.txt` 經 cmp 比對相同，21 個分區名稱與容量符合原機配置。兩份 `boot_b.img` 也逐位元組相同，每份 100,663,296 位元組，全為 `0xCC`，找不到 `ANDROID!`。兩次的 SHA-256 均為

```text
147fd7595e44d44973fd62fd7ca752f58424d4548fc62a8ee046bbae455812dc
```

- 獨立計算相同大小的全 `0xCC` 資料得到相同雜湊。【推測】符合社群描述的讀取遮蔽現象，根因尚未獨立證實。不要重跑相同流程。
- `V05-recovery/shared/` 的 15 份可讀共享檔案已核對 SHA-256。`Android/data/.nomedia` 無權讀取。共享檔案不能用來復原開機分區。
- 工作階段曾遇 ADB 監聽權限受限、libusb 列舉為零。原生終端機曾列舉 16 個 USB 裝置，其中 1 台符合。不可從沙盒結果推定裝置離線。
- 【離線測試】自製驗證程式可拒絕全 `0xCC`，卻會接受正確檔頭後全零或全 `0x55` 的合成樣本。工具包原版腳本的遮蔽抽查也曾因 od 重複行縮寫而誤判通過。兩者均不能單獨作為可還原的證明。

## 四、GitHub 來源與相容性

以下為 2026-12-18 查到的固定版本。後續研究應標明查詢日期與版本。

1. `LZ-cpu326/momobook-open`
2. `polinli/momobook-open`

兩者共用提交 `0f40240369e26b10af4d7904d0588852f6179200`，README 和 SHA256SUMS.md 相同，算一份案例。作者自述使用彩色 EPD108_A06，從 V02 更新至 V05，該台 boot_a 為 V02、boot_b 為 V05。不能據此推定本機 boot_a 也是 V02。文章有還原說明，尚未找到獨立的完整還原驗收紀錄。

3. `tbdavid2019/molauncher`，提交 `67d4f79d4794868439fe2aa2b1b1ac370ba3f538`。

[硬體相容性說明第 81 行](https://github.com/tbdavid2019/molauncher/blob/67d4f79d4794868439fe2aa2b1b1ac370ba3f538/docs/EINK_DESIGN.md#L81) 明確限制底層工具僅供黑白版使用。可共用桌面設計不代表底層工具通用，也不代表原廠系統可直接安裝。

## 五、企鵝工具包來源查核

工具包有南極企鵝桌面、西子灣貓咪主題及顯色切換，套件名稱 `local.penguin.library`。以下為本機檔案的 SHA-256。

```text
6eb46ce446b79b3c319275accfec3dec7cca6f6012f20fcc8662bf401a8d70c3  momobook-open-pack.zip
7cfc164144abe50f1a80c3fbfd97c2c6dcd1ab7934be8ef4a63266aa0cc6050e  momoBOOK 開放系統工具包/momobook-open-pack.zip
4fbec301cf73bbc7efa206ab31a6eeb26d89393e1d63e36f3fd1f213bc2c83ac  momobook-open-pack/downloads/rk356x_spl_loader_patched.bin
```

- 兩份 ZIP 內的 Loader 與解壓檔均為 453,056 位元組，雜湊相同。沒有在本次專案中執行這份 Loader。
- 這份檔案與兩個彩色版專案公開成品的完整 SHA-256 不同。與 molauncher 的成品同名，未取得可比對的成品雜湊。
- 尚未找到可獨立核對的發布者、簽章或相容性證明。相同檔名或多份相同副本不足以證明來源與安全性。原始 ZIP 及解壓後曾修改的腳本須分開辨識。

## 六、文件、社群及官方線索

- 本機 `momoBOOK改造說明書_新手完全看得懂版_v6.pdf` 共 23 頁，文件署名 Threads `@lln_ming`，封面日期 2026-12-17。第 4 頁自述還原成功，第 9 頁區分改機前後存檔，第 15、19 頁說明彩色機 ADB 連線，第 23 頁聲明未提供原廠韌體。未列可核對的 V05 還原紀錄。
- [Threads 分享連結](https://www.threads.com/share/EMco9Qz1b) 當時無法直接讀取。使用者另貼文章提到彩色 A06 及讀取遮蔽。尚未證實貼文、PDF、企鵝工具包及 GitHub 的作者關係。
- [官方說明](https://momobook.momoshop.com.tw/manual) 有系統更新問答。[官方維修說明](https://www.momoshop.com.tw/edm/cmmedm.jsp?npn=1vEIkvHyxq26) 列出海柏特授權維修及資料清除風險。未確認能提供指定版本或原機分區匯出。
- [彩色機開箱](https://www.readwithpro.com/blog/momobook-7-color-999-unboxing) 有相同版本的更新畫面，不能當成韌體下載或還原證據。

## 七、請接手的 AI 優先研究

1. 搜尋完整版本號對應的原廠韌體、OTA 更新包或官方復原工具，區分差分更新與完整映像。
2. 尋找彩色版 V05 槽位 B 的獨立備份與還原案例，核對實機型號、版本及驗收紀錄。
3. 查證企鵝工具包的發布者、原始碼及版本歷史。
4. 依現有 SHA-256 查證來源及簽章，分清原始材料與最終成品。
5. 查證 momoBOOK、墨案 Moaan 或海柏特能否復原指定版本，是否清除資料。
6. 尋找原廠支援、無須變更安全機制的唯讀匯出方式。
7. 評估上述 14 個分區可支援的復原範圍，列出無法復原的情況及缺少的資料。
8. 實際搜尋官方文件、GitHub Issues、Threads、Facebook、Mobile01、PTT、Reddit 與墨案社群。查無結果時說明範圍及限制。

## 八、研究限制

只做公開資料搜尋、來源查核及風險分析。不要執行工具包、重開裝置、刷機、Root、安裝或寫入分區。不要上傳私人映像、序號或原始備份。不要把同源專案視為獨立證據，也不要把作者自述當成實機驗證。遇到與先前紀錄矛盾的資訊，保留兩方來源並標示待查事項。

## 九、回報格式及本機入口

請用繁體中文分項回報，附查證日期及原始網址。

1. 已查證的事實。
2. 新找到的資料與來源。
3. 各項證據的可信程度。
4. 與本機版本的相容性。
5. 未解決的問題。
6. 建議的安全下一步及重新測試的前提。

若能唯讀存取專案，先看以下檔案。

- `HANDOFF.md`
- `V05-recovery/README.md`
- `V05-recovery/layout.txt`
- `momoBOOK工具/使用說明.md`
- `momoBOOK工具/內部/開發紀錄/IMPLEMENTATION_PLAN.md`
- `momoBOOK工具/備份14分區.command`（僅閱讀）
- `momoBOOK工具/內部/verify_v05.py`

## 附錄，先前交接與測試原文

以下是歷史紀錄。舊文中的操作步驟已停用，不要依此重跑。

````text
# momoBOOK V05 刷機前交接
2026-12-18 22:15 台北時間，已確認新路徑 ~/Downloads/momobook。新工作階段請將本交接保存為專案根目錄 HANDOFF.md，若已存在先核對最新進度。

## 停點
使用者要保留本機能刷回的原始映像。已確認只備份 README 指定的 14 個分區，單份 229 MiB，雙讀 458 MiB，存入 V05-recovery。尚未取得任何分區映像，未刷機，未驗證還原。備份後先回報，等使用者明確同意才寫入、Root 或安裝。不做整碟備份。

## 先讀
- momoBOOK工具/使用說明.md 及 momoBOOK工具/備份14分區.command
- momoBOOK工具/內部/開發紀錄/IMPLEMENTATION_PLAN.md
- V05-recovery/README.md 及 layout.txt
- 原始 README.md、momoBOOK改造說明書_新手完全看得懂版_v6.pdf、momobook-open-pack.zip

## 前次實機與驗證
- 7 吋彩色版，Android 11，MOMO_EPD108_A06_T111_V05，當時槽位 _b。已重置，未登入，進入 MMI2，選文件傳輸後 ADB 已授權。README 的 boot_a 還原說明不適用當時槽位。14 分區不含 userdata 和 super，無法保證完整還原。
- 前工作階段 libusb 列舉為 0。使用者在 Mac 原生終端機執行檢查閱讀器.command，16 個 USB 裝置中 1 台符合，錯誤 0。僅驗證一般模式。已編譯 rkdeveloptool，無須為此重裝 Homebrew 工具。
- 改名後重新驗證共享區 15 個檔案與清單，SHA-256 相符。Android/data/.nomedia 無權讀取。改名後模擬雙讀 28 檔通過，遮蔽與雙讀不一致均拒絕。未驗證 Loader、實機分區讀取或刷回。

## 下一步
1. 重新確認單台 ADB、V05、槽位 B、電量至少 80%、可用空間至少 1 GiB。先檢查有無新備份，避免重跑。
2. 由使用者在原生終端機執行 momoBOOK工具/備份14分區.command。會重開至內建 Loader，期間勿拔線。不要混用解壓包的 01_backup.sh，該腳本會載入未核實的修補版 Loader。若遮蔽、失聯或重開失敗，保留輸出，先確認裝置狀態，不自動重試。
3. 成功後確認正常開機，逐份核對兩組映像、SHA-256、大小及原始 boot_b.img，記錄實際位置。未完成的目錄不可用於刷回。更新 V05-recovery/README.md 與專案交接。

## 2026-12-18 22:17 台北時間，Mac 本機接續
- 交接原文已用 cmp 核對。df -h 顯示可用 14 GiB。shasum -a 256 -c 複核 MANIFEST.sha256 兩項及 shared 內 source.txt 列出的 15 份檔案均通過。
- 本工作階段 adb devices -l 啟動監聽失敗（Operation not permitted），檢查閱讀器.command 列舉 0 台 USB，沙盒外檢查遭拒。無法判定原生終端機的連線或電量。
- 22:17:49 查 V05-recovery 有 0 份 img。本工作階段未送重開或分區寫入指令。已請使用者從原生終端機執行自製檢查與備份。接續先看最新輸出與目錄，避免重跑，依上方步驟驗證。

## 最新停點，2026-12-18 22:18 台北時間
原生終端機實機讀取已嘗試一次。GPT 核對成功，boot_b 全為 0xCC，備份中止，有效 0／14。詳見 V05-recovery/README.md。待確認正常開機，勿重跑或刷寫。

## 2026-12-18 22:20 台北時間，使用者確認
閱讀器已正常重開回原廠畫面。有效備份仍為 0／14。未重跑，未刷寫。現有工具包未找到原廠開機映像，待查證原廠支援的唯讀匯出方式。

## 2026-12-18 23:17 台北時間，Mac 離線驗證
- 兩個 momobook-open 專案共用提交 0f40240369e26b10af4d7904d0588852f6179200，按一份案例計。未執行外部腳本。
- 檢查閱讀器.command 在本工作階段列舉 0 個 USB，不能判定裝置是否連線。未重開、未讀寫實機分區。
- Python 直接呼叫 verify_v05.check。上次 GPT 對應 14 項共 229 MiB，既有 boot_b.img 全 0xCC，檔頭檢查拒絕，second 無映像。有效 0／14。
- 記憶體合成樣本均為 96 MiB，前八位元組 ANDROID!。其餘全 0xCC 在位移 4096 被拒絕，其餘全零或全 0x55 均被接受。現行程式未驗證開機映像內部結構，相同無效內容也會有相同雜湊。未修改程式。取得可信唯讀來源後仍須獨立雙讀並驗證映像結構，未驗證還原。

## 2026-12-18 23:28 台北時間，第二次實機備份中止
兩次 boot_b 映像逐位元組相同，皆全為 0xCC，無有效分區備份。詳見 V05-recovery/README.md。先確認第二次正常重開，停止重跑原流程，待有可信唯讀來源再評估。

- 【使用者回報】2026-12-18 23:28 台北時間 第二次備份中止後，閱讀器已正常重新開機。有效分區備份仍為 0／14，兩份映像均不可用於還原。

````
