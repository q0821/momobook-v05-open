#!/opt/homebrew/bin/python3
"""5_安裝KOReader與EinkBro.command — 安裝官方 arm64 版 KOReader 與 EinkBro，並設定 KOReader 繁中開源字型與 AOT 加速。

純 ADB 操作，不動任何系統分區。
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
fonts_dir = dl / 'fonts'

adb = '/opt/homebrew/bin/adb'

EXPECTED_APKS = {
    'koreader-android-arm64-v2026.07.1.apk': '89cecbe06eacd2ff7d91e37152d6beeb52809f2ca38060b6515ed8b00d152412',
    'EinkBro-v16.7.1-arm64.apk': '95f75e7d77004ff63d1dc6d02fbd889a0fb4e5a3ccd5accdb19fb5138feda1fc',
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


def main(adb_bin=adb, downloads_dir=dl):
    print('== 1. 核對官方 KOReader 與 EinkBro APK 雜湊 ==', flush=True)
    for fname, sha in EXPECTED_APKS.items():
        p = Path(downloads_dir) / fname
        require(p.is_file() and digest(p) == sha, f'{fname} 缺失或 SHA-256 不符')

    target = find_adb_target(adb_bin)

    print('== 2. 安裝 KOReader v2026.07.1 (arm64) 與 EinkBro v16.7.1 (arm64) ==', flush=True)
    for fname in EXPECTED_APKS:
        print(f'  安裝 {fname}...', flush=True)
        run(*target, 'install', '-r', '-g', str(Path(downloads_dir) / fname), timeout=180)

    print('== 3. 授予 KOReader 儲存存取並推送繁中開源字型（SIL OFL 1.1）==', flush=True)
    run(*target, 'shell', 'appops set org.koreader.launcher MANAGE_EXTERNAL_STORAGE allow', check=False)
    run(*target, 'shell', 'mkdir -p /sdcard/Books /sdcard/koreader/fonts')

    if fonts_dir.is_dir():
        for font_file in sorted(fonts_dir.glob('*.ttf')):
            print(f'  推送字型 {font_file.name}...', flush=True)
            run(*target, 'push', str(font_file), f'/sdcard/koreader/fonts/{font_file.name}')

    # 若已安裝 HyRead，順便複製其內附的 SIL OFL 1.1 思源宋體（絕不複製商業字型）
    run(
        *target,
        'shell',
        "/debug_ramdisk/su -c 'if [ -f /data/data/com.hyread.reader.v3/files/source_han_regular.otf ]; then cp -f /data/data/com.hyread.reader.v3/files/source_han_regular.otf /sdcard/koreader/fonts/; fi'",
        check=False,
    )

    print('== 4. 進行 AOT speed 預編譯加速啟動 ==', flush=True)
    for pkg in ('org.koreader.launcher', 'info.plateaukao.einkbro'):
        run(*target, 'shell', f'cmd package compile -m speed -f {pkg}', check=False)

    print('\n✓ KOReader 與 EinkBro 安裝完成！')
    print('  - KOReader：電子書請放進 /sdcard/Books（或用 momotune／molauncher 區網無線傳書），字型選單已內建粉圓／芫荽')
    print('  - EinkBro：開起一次後，可在 momotune 或 molauncher 設定把 EinkBro 刷新模式設為「快速 (DU)」捲動更順暢')


if __name__ == '__main__':
    try:
        main()
    except (Exception, KeyboardInterrupt) as e:
        sys.exit('安裝 KOReader 與 EinkBro 中止：' + str(e))
