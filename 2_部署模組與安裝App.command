#!/opt/homebrew/bin/python3
"""2_部署模組與安裝App.command — 無損部署 ZRAM / Cromite WebView 模組、安裝開放桌面與 Aurora Store、停用原廠 OTA。

本腳本不寫入任何分區（不動 super / boot_b），僅透過 ADB 與 Magisk 模組掛載。
保留原廠 momoBOOK App，讓您同時使用 momoBOOK、HyRead、Hami 書城。
"""
import hashlib
import re
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
folder_path = Path(__file__).resolve().parent
pack = folder_path / '內部'
dl = pack / 'downloads'
mod_src = pack / 'module_open'

adb = '/opt/homebrew/bin/adb'

EXPECTED_APKS = {
    'Magisk-v31.1.apk': '89cefac0a318afa39fb3880c45c87b036c05bc1ebf02a7a715b7f8d7c26ac6e7',
    'arm64_SystemWebView.apk': 'dcb233a86d58ca922f8aa08dd4216c9158450866286d727a1358e502e935baa3',
    'AuroraStore-4.8.5.apk': '925f1ab362c0dab909df1329599fdcbe7b8f1191b07da4f5b270091416296c1d',
    'E-Ink-Launcher-home-0.1.8.3.apk': '2d6c28c88847042625740284bb98c1be0656f5553713d2923b55a44b556dbd70',
}

OTA_AND_FACTORY_DISABLE = (
    'com.abupdate.fota_demo_iot',
    'android.rockchip.update.service',
    'com.mgs.agingtest',
    'com.mgs.factorytest',
    'com.DeviceTest',
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def run(*args, timeout=240):
    p = subprocess.run(args, capture_output=True, timeout=timeout)
    output = (p.stdout + p.stderr).decode(errors='replace').strip()
    require(p.returncode == 0, f'{Path(args[0]).name} {args[1]} 執行失敗 (狀態 {p.returncode})：{output}')
    return output


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def find_adb_target(adb_bin):
    devices = run(adb_bin, 'devices', '-l').splitlines()
    rows = [x for x in devices if x and not x.startswith(('List of devices', '*'))]
    require(
        len(rows) == 1 and 'model:momoBOOK' in rows[0] and 'usb:' in rows[0] and rows[0].split()[1] == 'device',
        '請只連接一台已授權的 momoBOOK',
    )
    transport = re.search(r'transport_id:(\d+)', rows[0])
    require(transport, '無法確認 USB 連線')
    return (adb_bin, '-t', transport[1])


def main(adb_bin=adb, downloads_dir=dl, module_dir=mod_src, sleep_fn=time.sleep):
    print('== 1. 核對官方 APK 雜湊與裝置 Root 狀態 ==', flush=True)
    for fname, sha in EXPECTED_APKS.items():
        p = Path(downloads_dir) / fname
        require(p.is_file() and digest(p) == sha, f'{fname} 缺失或 SHA-256 不符')
    for mfile in ('module.prop', 'system.prop', 'service.sh'):
        require((Path(module_dir) / mfile).is_file(), f'缺少模組檔 {mfile}')

    target = find_adb_target(adb_bin)
    require(run(*target, 'shell', 'getprop', 'ro.boot.slot_suffix') == '_b', '目前槽位不是 _b，請先確認')
    require(run(*target, 'shell', 'getprop', 'ro.build.type') == 'userdebug', '尚未生效 userdebug，請先完成「1_解鎖與Root.command」')
    su_id = run(*target, 'shell', '/debug_ramdisk/su -c id')
    require('uid=0(root)' in su_id, f'Root 尚未就緒：{su_id}')

    print('== 2. 部署 Magisk 無損模組（1.5GB LZ4 ZRAM + Cromite WebView 153 + 遮蔽 StressTest）==', flush=True)
    run(*target, 'shell', 'rm -rf /data/local/tmp/momobook_open && mkdir -p /data/local/tmp/momobook_open')
    for mfile in ('module.prop', 'system.prop', 'service.sh'):
        run(*target, 'push', str(Path(module_dir) / mfile), f'/data/local/tmp/momobook_open/{mfile}')
    print('正在推送 Cromite SystemWebView (291 MiB)，請稍候...', flush=True)
    run(*target, 'push', str(Path(downloads_dir) / 'arm64_SystemWebView.apk'), '/data/local/tmp/momobook_open/webview.apk', timeout=300)

    mod = '/data/adb/modules/momobook_open'
    tmp = '/data/local/tmp/momobook_open'
    deploy_cmd = (
        f"/debug_ramdisk/su -c '"
        f"rm -rf {mod} && "
        f"mkdir -p {mod}/system/product/app/webview {mod}/system/priv-app/StressTest && "
        f"mv {tmp}/module.prop {mod}/module.prop && "
        f"mv {tmp}/system.prop {mod}/system.prop && "
        f"mv {tmp}/service.sh {mod}/service.sh && "
        f"mv {tmp}/webview.apk {mod}/system/product/app/webview/webview.apk && "
        f"touch {mod}/system/product/app/webview/.replace && "
        f"touch {mod}/system/priv-app/StressTest/.replace && "
        f"chown -R 0:0 {mod} && "
        f"find {mod} -type d -exec chmod 755 {{}} + && "
        f"find {mod} -type f -exec chmod 644 {{}} + && "
        f"chmod 755 {mod}/service.sh && "
        f"chcon -R u:object_r:system_file:s0 {mod} && "
        f"rm -rf /data/system/package_cache/* {tmp}'"
    )
    run(*target, 'shell', deploy_cmd, timeout=180)

    print('== 3. 安裝 Magisk App、Aurora Store 與 E-Ink Launcher ==', flush=True)
    for fname in ('Magisk-v31.1.apk', 'AuroraStore-4.8.5.apk', 'E-Ink-Launcher-home-0.1.8.3.apk'):
        print(f'安裝 {fname}...', flush=True)
        run(*target, 'install', '-r', str(Path(downloads_dir) / fname), timeout=180)

    print('== 4. 設定極簡電子紙預設桌面並停用原廠 OTA（保留 momoBOOK）==', flush=True)
    disable_cmds = ' '.join(
        f'(pm disable {pkg} || pm disable-user --user 0 {pkg} || true);'
        for pkg in OTA_AND_FACTORY_DISABLE
    )
    cfg_cmd = (
        f'/debug_ramdisk/su -c "'
        f'cmd package set-home-activity cn.modificator.launcher/.Launcher || true; '
        f'{disable_cmds} '
        f'am force-stop com.abupdate.fota_demo_iot || true; '
        f'am force-stop android.rockchip.update.service || true"'
    )
    run(*target, 'shell', cfg_cmd)
    enabled_pkgs = run(*target, 'shell', 'pm list packages -e')
    for ota_pkg in ('com.abupdate.fota_demo_iot', 'android.rockchip.update.service'):
        require(f'package:{ota_pkg}' not in enabled_pkgs, f'原廠 OTA 套件仍處於啟用狀態，請手動停用：{ota_pkg}')

    print('== 5. 重開機並驗證 ZRAM 與 Cromite WebView 153 ==', flush=True)
    run(*target, 'reboot')
    booted = False
    for _ in range(90):
        sleep_fn(2)
        try:
            t2 = find_adb_target(adb_bin)
            if run(*t2, 'shell', 'getprop', 'sys.boot_completed') == '1':
                target = t2
                booted = True
                break
        except ValueError:
            pass
    require(booted, '重開機逾時，請確認閱讀器畫面')

    # 等待 service.sh 背景 2 秒延遲啟用 ZRAM
    sleep_fn(5)
    swaps = run(*target, 'shell', "/debug_ramdisk/su -c 'cat /proc/swaps'")
    mem = run(*target, 'shell', 'free -m')
    wv = run(*target, 'shell', 'dumpsys webviewupdate')
    print('\n--- /proc/swaps ---\n' + swaps, flush=True)
    print('\n--- free -m ---\n' + mem, flush=True)
    print('\n--- WebView 狀態 ---', flush=True)
    for line in wv.splitlines():
        if 'WebView package' in line or 'relros' in line:
            print(' ', line.strip(), flush=True)

    require('zram0' in swaps, 'ZRAM 未啟用，請檢查 /cache/momobook_zram.log')
    require('153.0.8010.37' in wv, 'WebView 尚未切換至 Cromite 153，請重新開機或檢查模組狀態')

    print('\n✓ 全部部署與驗收完成！')
    print('接下來請在閱讀器連上 Wi-Fi：')
    print('  1. 開啟 Aurora Store → 選擇「匿名登入」（免 Google 帳號）')
    print('  2. 搜尋安裝「HyRead 電子書 (HyRead 3)」與「Hami 書城 (Hami Book)」')
    print('  3. 原廠「momoBOOK」已完整保留，三家書城都能直接在 E-Ink 桌面切換閱讀。')


if __name__ == '__main__':
    try:
        main()
    except (Exception, KeyboardInterrupt) as e:
        sys.exit('第二階段中止：' + str(e))
