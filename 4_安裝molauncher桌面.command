#!/opt/homebrew/bin/python3
"""4_安裝molauncher桌面.command — 安裝 tbdavid2019/molauncher 專屬彩色電子紙桌面，並安全移除舊桌面避免雙 HOME 當機。

重要避坑（ilshang2/momobook-tune 與 tbdavid2019/molauncher 均確認）：
momoBOOK 系統同時保留兩個第三方 HOME 桌面 App 會導致 system_server 反覆重啟。
本腳本會在設定 molauncher 為預設桌面後，自動解除安裝原本的 E-Ink Launcher (cn.modificator.launcher)。
"""
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
folder_path = Path(__file__).resolve().parent
pack = folder_path / '內部'
dl = pack / 'downloads'

adb = '/opt/homebrew/bin/adb'
molauncher_apk = dl / 'molauncher-debug.apk'
NEW_PKG = 'local.momobook.dashboard'
NEW_HOME = 'local.momobook.dashboard/com.saranomy.nolauncher.DashboardActivity'
OLD_LAUNCHERS = ('cn.modificator.launcher',)
OLD_ADMIN_RECEIVERS = {
    'cn.modificator.launcher': 'cn.modificator.launcher/cn.modificator.launcher.model.AdminReceiver',
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def run(*args, timeout=180, check=True):
    p = subprocess.run(args, capture_output=True, timeout=timeout)
    output = (p.stdout + p.stderr).decode(errors='replace').strip()
    if check:
        require(p.returncode == 0, f'{Path(args[0]).name} {args[1]} 執行失敗 (狀態 {p.returncode})：{output}')
    return p.returncode, output


def find_adb_target(adb_bin):
    _, out = run(adb_bin, 'devices', '-l')
    rows = [x for x in out.splitlines() if x and not x.startswith(('List of devices', '*'))]
    require(
        len(rows) == 1 and 'model:momoBOOK' in rows[0] and 'usb:' in rows[0] and rows[0].split()[1] == 'device',
        '請只連接一台已授權的 momoBOOK',
    )
    tr = re.search(r'transport_id:(\d+)', rows[0])
    require(tr, '無法確認 USB 連線')
    return (adb_bin, '-t', tr[1])


def main(adb_bin=adb, apk_path=molauncher_apk):
    print('== 1. 檢查 molauncher APK 與裝置 Root 狀態 ==', flush=True)
    require(Path(apk_path).is_file(), f'找不到 {apk_path}（請先編譯 tbdavid2019/molauncher）')
    target = find_adb_target(adb_bin)
    _, su_id = run(*target, 'shell', '/debug_ramdisk/su -c id')
    require('uid=0(root)' in su_id, f'Root 尚未就緒：{su_id}')

    print('== 2. 安裝 molauncher（local.momobook.dashboard）並授予必要權限 ==', flush=True)
    run(*target, 'install', '-r', str(apk_path))
    run(*target, 'shell', f"/debug_ramdisk/su -c 'appwidget grantbind --package {NEW_PKG} --user 0'", check=False)
    run(*target, 'shell', f'pm grant {NEW_PKG} android.permission.WRITE_SECURE_SETTINGS', check=False)
    run(*target, 'shell', f'appops set {NEW_PKG} MANAGE_EXTERNAL_STORAGE allow', check=False)

    # 預先授權 molauncher 使用 Magisk Root（讓內建 RKCFA 對比／翻頁加速／全刷控制免彈窗）
    _, dump = run(*target, 'shell', f'dumpsys package {NEW_PKG}')
    m_uid = re.search(r'userId=(\d+)', dump)
    if m_uid:
        uid = m_uid.group(1)
        run(
            *target,
            'shell',
            f"/debug_ramdisk/su -c '/debug_ramdisk/magisk --sqlite \"REPLACE INTO policies (uid,policy,until,logging,notification) VALUES ({uid},2,0,1,0);\"'",
            check=False,
        )

    print('== 3. 切換預設桌面並移除舊的第三方 HOME 桌面（防雙桌面當機）==', flush=True)
    run(*target, 'shell', f"/debug_ramdisk/su -c 'cmd package set-home-activity {NEW_HOME}'")

    _, pkg_out = run(*target, 'shell', 'pm list packages')
    for old in OLD_LAUNCHERS:
        if f'package:{old}' in pkg_out:
            print(f'  - 移除舊桌面 {old}（避免雙 HOME 衝突）...', flush=True)
            rc, out = run(*target, 'shell', f"/debug_ramdisk/su -c 'pm uninstall {old}'", check=False)
            if rc != 0 and 'DELETE_FAILED_DEVICE_POLICY_MANAGER' in out:
                admin = OLD_ADMIN_RECEIVERS.get(old)
                if admin:
                    print('    偵測到舊桌面啟用了「裝置管理員（鎖屏權限）」，嘗試解除...', flush=True)
                    run(*target, 'shell', f"/debug_ramdisk/su -c 'dpm remove-active-admin --user 0 {admin}'", check=False)
                    rc, out = run(*target, 'shell', f"/debug_ramdisk/su -c 'pm uninstall {old}'", check=False)
            if rc != 0 and 'DELETE_FAILED_DEVICE_POLICY_MANAGER' in out:
                # 先停用舊桌面的 Launcher Activity，避免雙 HOME 導致設定頁還沒點完就重開機
                run(*target, 'shell', f"/debug_ramdisk/su -c 'pm disable {old}/.Launcher'", check=False)
                rc_ui, ui_out = run(
                    *target,
                    'shell',
                    'am start -n com.android.settings/.Settings\\$DeviceAdminSettingsActivity',
                    check=False,
                )
                if rc_ui != 0 or 'Error' in ui_out:
                    rc_ui2, ui_out2 = run(
                        *target,
                        'shell',
                        'am start -n com.android.settings/.DeviceAdminSettings',
                        check=False,
                    )
                    if rc_ui2 != 0 or 'Error' in ui_out2:
                        run(*target, 'shell', 'am start -a android.settings.SECURITY_SETTINGS', check=False)
                print('\n⚠️  Android 保護機制不允許直接卸載啟用中「裝置管理員」的 App。', flush=True)
                print('   已在閱讀器畫面開啟「裝置管理員應用程式」設定頁：', flush=True)
                print('   請在閱讀器上點選「E-Ink Launcher」→「停用此裝置管理員應用程式」', flush=True)
                input('   點完停用後，請回到這裡按 Enter 繼續自動移除並完成安裝...')
                rc, out = run(*target, 'shell', f"/debug_ramdisk/su -c 'pm uninstall {old}'", check=False)
            if rc != 0:
                run(*target, 'shell', f"/debug_ramdisk/su -c 'pm uninstall --user 0 {old}'")
            else:
                print(f'    {out}', flush=True)

    # 強制驗證：絕不能留下 ResolverActivity（否則重開機 system_server 會 NPE 反覆重啟）
    _, resolved = run(
        *target,
        'shell',
        'cmd package resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.HOME',
    )
    require(
        NEW_HOME in resolved and 'ResolverActivity' not in resolved,
        f'預設桌面未正確鎖定至 molauncher（請勿重開機，目前解析為：{resolved}）',
    )

    print('== 4. AOT speed 預編譯並立即切換至 molauncher 首頁 ==', flush=True)
    run(*target, 'shell', f'cmd package compile -m speed -f {NEW_PKG}', check=False)
    run(*target, 'shell', 'am start -a android.intent.action.MAIN -c android.intent.category.HOME')

    print('\n✓ molauncher 專屬彩色電子紙桌面已安裝並啟用！')
    print('  - 頂部有「主題」、「全刷」、「重整」、「全部」按鈕，支援經典儀表板／預言家日報／民國辦公日曆 3 種主題')
    print('  - 進入「全部 → 設定」即可直接調彩色對比 (64/80/96)、單 App 刷新/DPI/殘影、自動調光與翻頁加速')
    print('  - 建議重新開機一次，讓先前開啟的自動調光與新桌面完整套用。')


if __name__ == '__main__':
    try:
        main()
    except (Exception, KeyboardInterrupt) as e:
        sys.exit('安裝 molauncher 中止：' + str(e))
