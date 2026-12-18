#!/opt/homebrew/bin/python3
"""還原原廠boot_b.command — 將本機已驗證原廠 V05 boot_b.img 寫回並讀回核對 SHA-256。

支援兩種入口：
- 一般開機狀態（ADB 連線）→ 自動切 Loader → Maskrom
- 已在 Maskrom 狀態（緊急救磚）→ 直接載入 RAM-only Loader 寫回原廠 boot_b
"""
import hashlib
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
folder_path = Path(__file__).resolve().parent
root = folder_path.parent
pack = folder_path / '內部'

adb = '/opt/homebrew/bin/adb'
rk = str(pack / 'rkdeveloptool')
loader_path = pack / 'rk3566_loader_unrestricted.bin'
loader_sha256 = 'c6215f332cb0d348cd4b541416574e42828712dfd790b177457445b0c5612263'

stock_boot_b = root / 'V05-recovery' / '20261219-010148-V05-B-14分區+GPT-d4_6kunz' / 'boot_b.img'
stock_boot_sha256 = 'a73d653741ff8d56816307651cabb729d59af69be4fdb246f37fa99351da6d5f'
boot_size = 96 * 1048576


def require(ok, message):
    if not ok:
        raise ValueError(message)


def run(*args, timeout=240):
    p = subprocess.run(args, capture_output=True, timeout=timeout)
    output = (p.stdout + p.stderr).decode(errors='replace').strip()
    if len(args) == 2 and args[1] == 'list' and output == 'No devices in rockusb mode found':
        return ''
    require(p.returncode == 0, f'{Path(args[0]).name} {args[1]} 執行失敗 (狀態 {p.returncode})：{output}')
    return output


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def wait_rockusb(rk_bin, pattern, seconds, sleep_fn=time.sleep):
    for _ in range(seconds):
        out = run(rk_bin, 'list')
        if out and re.fullmatch(pattern, out):
            return out
        sleep_fn(1)
    return ''


def main(adb_bin=adb, rk_bin=rk, stock_boot=stock_boot_b, ldr=loader_path, confirm_fn=None, sleep_fn=time.sleep):
    require(stock_boot.is_file() and digest(stock_boot) == stock_boot_sha256, '原廠 boot_b.img 缺失或 SHA-256 不符')
    require(ldr.is_file() and digest(ldr) == loader_sha256, 'RAM-only Loader 缺失或 SHA-256 不符')

    print('即將把本機原廠 V05 boot_b.img 寫回閱讀器的 boot_b 分區。')
    ans = confirm_fn() if confirm_fn is not None else input('請輸入大寫 RESTORE 確認還原（其他任意鍵取消）：').strip()
    require(ans == 'RESTORE', '使用者取消還原')

    cur = run(rk_bin, 'list')
    already_ready = False
    if re.fullmatch(r'DevNo=1\s+Vid=0x2207,Pid=0x[\da-f]+,LocationID=[\da-f]+\s+Maskrom', cur):
        print('偵測到裝置已在 Maskrom 模式，直接準備寫回...', flush=True)
        # 嘗試是否已載入 RAM Loader；若 list-partitions 失敗則補載入 RAM Loader
        try:
            run(rk_bin, 'list-partitions')
            already_ready = True
        except ValueError:
            already_ready = False
    elif re.fullmatch(r'DevNo=1\s+Vid=0x2207,Pid=0x[\da-f]+,LocationID=[\da-f]+\s+Loader', cur):
        print('偵測到裝置在 Loader 模式，切換至 Maskrom...', flush=True)
        run(rk_bin, 'reboot-maskrom')
        sleep_fn(2)
        require(wait_rockusb(rk_bin, r'DevNo=1\s+Vid=0x2207,Pid=0x[\da-f]+,LocationID=[\da-f]+\s+Maskrom', 30, sleep_fn=sleep_fn), '未偵測到 Maskrom（建議使用 USB 2.0 Hub）')
    else:
        devices = run(adb_bin, 'devices', '-l').splitlines()
        rows = [x for x in devices if x and not x.startswith(('List of devices', '*'))]
        require(len(rows) == 1 and 'model:momoBOOK' in rows[0] and rows[0].split()[1] == 'device', '請連接一台已授權的 momoBOOK 或先進入 Maskrom')
        tr = re.search(r'transport_id:(\d+)', rows[0])
        require(tr, '無法確認 USB 連線')
        target = (adb_bin, '-t', tr[1])
        require(run(*target, 'shell', 'getprop', 'ro.boot.slot_suffix') == '_b', '目前槽位不是 _b，拒絕盲刷 boot_b')
        run(*target, 'reboot', 'loader')
        require(wait_rockusb(rk_bin, r'DevNo=1\s+Vid=0x2207,Pid=0x[\da-f]+,LocationID=[\da-f]+\s+Loader', 45, sleep_fn=sleep_fn), '未偵測到 Loader')
        run(rk_bin, 'reboot-maskrom')
        sleep_fn(2)
        require(wait_rockusb(rk_bin, r'DevNo=1\s+Vid=0x2207,Pid=0x[\da-f]+,LocationID=[\da-f]+\s+Maskrom', 30, sleep_fn=sleep_fn), '未偵測到 Maskrom（建議使用 USB 2.0 Hub）')

    if not already_ready:
        run(rk_bin, 'boot', str(ldr))
        sleep_fn(2)
        require(wait_rockusb(rk_bin, r'DevNo=1\s+Vid=0x2207,Pid=0x[\da-f]+,LocationID=[\da-f]+\s+(?:Loader|Maskrom)', 15, sleep_fn=sleep_fn), '載入 RAM Loader 失敗')

    table = run(rk_bin, 'list-partitions')
    parts = re.findall(r'(?m)^\d+\s+\d+\s+\d+\s+(\d+)\s+(\S+)', table)
    sizes = {name: int(n) for n, name in parts}
    require(len(parts) == len(sizes) == 21 and sizes.get('boot_b') == boot_size, 'GPT 與 V05 不符，拒絕寫入')

    print('正在寫回原廠 boot_b.img（96 MiB）...', flush=True)
    run(rk_bin, 'write-partition', 'boot_b', str(stock_boot), timeout=300)

    with tempfile.TemporaryDirectory() as td:
        verify_img = Path(td) / 'boot_b_verify.img'
        print('正在讀回核對 SHA-256...', flush=True)
        run(rk_bin, 'read-partition', 'boot_b', str(verify_img), timeout=300)
        actual = digest(verify_img)
        if actual != stock_boot_sha256:
            raise ValueError(f'讀回驗證不一致！未重開機（期望 {stock_boot_sha256}，實際 {actual}），請重新執行還原。')

    print('✓ 原廠 boot_b.img 寫回與讀回 SHA-256 完全一致！正在重開機...', flush=True)
    run(rk_bin, 'reboot')
    print('還原完成。若要完全回到出廠狀態，開機後請於「設定 → 系統重置」清除資料。')


if __name__ == '__main__':
    try:
        main()
    except (Exception, KeyboardInterrupt) as e:
        sys.exit('還原中止：' + str(e))
