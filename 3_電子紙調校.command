#!/opt/homebrew/bin/python3
"""3_電子紙調校.command — 整合 ilshang2/momobook-tune（v0.5.2）彩色電子紙調校與 HyRead 閃退修復。

純 ADB／Root 設定，不寫入任何分區；所有調整皆可透過 momotune.sh reset / contrast default / fast off 一鍵還原。
"""
import hashlib
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
folder_path = Path(__file__).resolve().parent
pack = folder_path / '內部'
dl = pack / 'downloads'

adb = '/opt/homebrew/bin/adb'
momotune_apk = dl / 'momotune-0.5.2.apk'
momotune_apk_sha = 'd03f5313a924245e22846ef671b0ff2bbfd2569040c335efcea6b2daa0546a1c'
momotune_sh = dl / 'momotune.sh'
momotune_sh_sha = '8eefea9486e6187a5afdfd7b09e6972bf12b46964d92900c119c7b16763f1132'

# 常見繁中閱讀 App（若已安裝即進行 speed AOT 預編譯；若已開啟過一次則設定每 10 頁全刷清殘影）
READER_PKGS = (
    'com.hyread.reader.v3',
    'com.moan.momoeinkreader',
    'com.cht.hamibook',
    'com.hamibook.reader',
    'com.readmoo.mooreader.v2',
    'org.koreader.launcher',
    'tw.ebookservice.voler',
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def run(*args, timeout=180, check=True):
    p = subprocess.run(args, capture_output=True, timeout=timeout)
    output = (p.stdout + p.stderr).decode(errors='replace').strip()
    if check:
        require(p.returncode == 0, f'{Path(args[0]).name} {args[1]} 執行失敗 (狀態 {p.returncode})：{output}')
    return p.returncode, output


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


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


def main(adb_bin=adb, apk_path=momotune_apk, sh_path=momotune_sh, contrast=80, enable_fast=True, enable_autolight=True):
    print('== 1. 核對 momotune 官方檔案雜湊與裝置狀態 ==', flush=True)
    require(Path(apk_path).is_file() and digest(apk_path) == momotune_apk_sha, 'momotune-0.5.2.apk 缺失或 SHA-256 不符')
    require(Path(sh_path).is_file() and digest(sh_path) == momotune_sh_sha, 'momotune.sh 缺失或 SHA-256 不符')
    require(32 <= int(contrast) <= 128, 'contrast 僅接受 32–128')

    target = find_adb_target(adb_bin)
    _, su_id = run(*target, 'shell', '/debug_ramdisk/su -c id')
    require('uid=0(root)' in su_id, f'Root 尚未就緒：{su_id}')

    print('== 2. 安裝 momotune v0.5.2 App 並推送 momotune.sh ==', flush=True)
    run(*target, 'install', '-r', str(apk_path))
    run(*target, 'shell', 'pm grant tw.momotune android.permission.WRITE_SECURE_SETTINGS', check=False)
    # 預先授權 momotune App 使用 Magisk Root（免手動進 Magisk 開關）
    _, dump = run(*target, 'shell', 'dumpsys package tw.momotune')
    m_uid = re.search(r'userId=(\d+)', dump)
    if m_uid:
        uid = m_uid.group(1)
        run(
            *target,
            'shell',
            f"/debug_ramdisk/su -c '/debug_ramdisk/magisk --sqlite \"REPLACE INTO policies (uid,policy,until,logging,notification) VALUES ({uid},2,0,1,0);\"'",
            check=False,
        )
    run(*target, 'push', str(sh_path), '/data/local/tmp/momotune.sh')
    run(*target, 'shell', 'chmod 755 /data/local/tmp/momotune.sh')

    print(f'== 3. 套用彩色版 RKCFA 硬體對比（{contrast}；原廠為 64）==', flush=True)
    _, out = run(*target, 'shell', f"/debug_ramdisk/su -c 'sh /data/local/tmp/momotune.sh contrast {int(contrast)}'")
    print(out, flush=True)

    if enable_fast:
        print('== 4. 開啟不升壓翻頁加速（CPU >= 1104 MHz / GPU >= 600 MHz，開機自動套用）==', flush=True)
        _, out = run(*target, 'shell', "/debug_ramdisk/su -c 'sh /data/local/tmp/momotune.sh fast on'")
        print(out, flush=True)

    if enable_autolight:
        print('== 5. 開啟原廠隱藏自動調光＋自動色溫（重開機後生效）==', flush=True)
        _, out = run(*target, 'shell', 'sh /data/local/tmp/momotune.sh light auto on')
        print(out, flush=True)

    print('== 6. 偵測已安裝閱讀 App（AOT 加速、每 10 頁自動全刷、HyRead Cromite 繪本防閃退）==', flush=True)
    _, pkg_out = run(*target, 'shell', 'pm list packages')
    installed = set()
    for line in pkg_out.splitlines():
        if line.startswith('package:'):
            installed.add(line.split(':', 1)[1].strip())

    # 順便動態偵測任何含 hami 關鍵字的套件（避免 Hami 書城套件名變動）
    extra_hami = sorted(p for p in installed if 'hami' in p.lower() and p not in READER_PKGS)
    targets = [p for p in list(READER_PKGS) + extra_hami if p in installed]

    for pkg in targets:
        print(f'  - AOT speed 預編譯：{pkg}', flush=True)
        run(*target, 'shell', f'cmd package compile -m speed -f {pkg}', check=False)
        rc, gout = run(*target, 'shell', f'sh /data/local/tmp/momotune.sh app {pkg} ghost 10', check=False)
        if rc == 0:
            print(f'    {gout}', flush=True)
        else:
            print(f'    （略過殘影設定：請先在閱讀器開啟過一次 {pkg} 後，再到 momotune App 裡設定即可）', flush=True)

    if 'com.hyread.reader.v3' in installed:
        print('  - 套用 HyRead Cromite WebView PartitionAllocDanglingPtr 繪本防閃退修復...', flush=True)
        fix_cmd = (
            "/debug_ramdisk/su -c '"
            "echo \"_ --disable-features=PartitionAllocDanglingPtr\" > /data/local/tmp/webview-command-line && "
            "chmod 644 /data/local/tmp/webview-command-line && "
            "am set-debug-app --persistent com.hyread.reader.v3'"
        )
        run(*target, 'shell', fix_cmd)

    print('\n== 7. 目前 momotune 狀態 ==', flush=True)
    _, st = run(*target, 'shell', 'sh /data/local/tmp/momotune.sh status', check=False)
    print(st, flush=True)
    print('\n✓ 電子紙調校完成！（自動調光將於下次重開機生效；所有設定隨時可用 momotune App 或 reset 還原）')


if __name__ == '__main__':
    try:
        main()
    except (Exception, KeyboardInterrupt) as e:
        sys.exit('電子紙調校中止：' + str(e))
