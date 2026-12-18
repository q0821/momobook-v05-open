#!/opt/homebrew/bin/python3
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
folder_path = Path(__file__).resolve().parent
root = folder_path.parent
pack = folder_path / '內部'
sys.path.insert(0, str(pack))
from verify_v05 import RAW_REGIONS, SIZES, inspect

adb = '/opt/homebrew/bin/adb'
rk = str(pack / 'rkdeveloptool')
loader_path = pack / 'rk3566_loader_unrestricted.bin'
loader_sha256 = 'c6215f332cb0d348cd4b541416574e42828712dfd790b177457445b0c5612263'
version = 'MOMO_EPD108_A06_T111_V05'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def run(*args, timeout=180):
    p = subprocess.run(args, capture_output=True, timeout=timeout)
    output = (p.stdout + p.stderr).decode(errors='replace').strip()
    if len(args) == 2 and args[1] == 'list' and output == 'No devices in rockusb mode found':
        return ''
    require(p.returncode == 0, f'{Path(args[0]).name} {args[1]} 執行失敗，狀態 {p.returncode}：{output}')
    return output


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def wait_rockusb(rk_bin, pattern, seconds, sleep_fn=time.sleep):
    last = ''
    for _ in range(seconds):
        last = run(rk_bin, 'list')
        if last and re.fullmatch(pattern, last):
            return last
        sleep_fn(1)
    return ''


def backup(adb_bin=adb, rk_bin=rk, base_dir=None, ldr=loader_path, sleep_fn=time.sleep):
    os.umask(0o077)
    base = Path(base_dir) if base_dir is not None else (root / 'V05-recovery')
    require(hasattr(hashlib, 'file_digest'), '需要 Python 3.11 以上')
    require(ldr.is_file(), f'找不到已稽核的 RAM-only Loader：{ldr}')
    require(digest(ldr) == loader_sha256, 'RAM-only Loader SHA-256 核對失敗，已拒絕載入')
    require(shutil.disk_usage(base).free >= 2**30, 'Mac 可用空間不足 1 GiB')

    devices = run(adb_bin, 'devices', '-l').splitlines()
    rows = [x for x in devices if x and not x.startswith(('List of devices', '*'))]
    require(
        len(rows) == 1 and 'model:momoBOOK' in rows[0] and 'usb:' in rows[0] and rows[0].split()[1] == 'device',
        '請只連接一台已授權的 momoBOOK',
    )
    transport = re.search(r'transport_id:(\d+)', rows[0])
    require(transport, '無法確認 USB 連線')
    target = (adb_bin, '-t', transport[1])
    require(
        run(*target, 'shell', 'getprop', 'ro.fota.display.version') == version
        and run(*target, 'shell', 'getprop', 'ro.boot.slot_suffix') == '_b',
        '韌體版本或槽位不符（預期 V05 槽位 _b）',
    )
    level = re.search(r'(?m)^\s*level: (\d+)', run(*target, 'shell', 'dumpsys', 'battery'))
    require(level and int(level[1]) >= 80, '請先充電到 80% 以上')
    require(not run(rk_bin, 'list'), '請移除其他 RockUSB 裝置')

    folder = Path(tempfile.mkdtemp(prefix=time.strftime('%Y%m%d-%H%M%S-未完成-'), dir=base))
    print('即將重開進入原廠 Loader → Maskrom（僅載入 RAM，不寫入任何分區），請勿拔線。', flush=True)
    print('暫存位置：', folder, flush=True)

    run(*target, 'reboot', 'loader')
    loader_dev = wait_rockusb(
        rk_bin,
        r'DevNo=1\s+Vid=0x2207,Pid=0x[\da-f]+,LocationID=[\da-f]+\s+Loader',
        45,
        sleep_fn=sleep_fn,
    )
    require(loader_dev, '未偵測到單一 Rockchip Loader，未讀取分區')

    print('已進入原廠 Loader，正在切換至 BootROM Maskrom...', flush=True)
    run(rk_bin, 'reboot-maskrom')
    sleep_fn(2)
    maskrom_dev = wait_rockusb(
        rk_bin,
        r'DevNo=1\s+Vid=0x2207,Pid=0x[\da-f]+,LocationID=[\da-f]+\s+Maskrom',
        30,
        sleep_fn=sleep_fn,
    )
    require(
        maskrom_dev,
        '未偵測到 Maskrom 裝置。Apple Silicon Mac 直連 USB-C 常發生 Maskrom 列舉失敗，'
        '請長按閱讀器電源鍵 15–20 秒強制重開回原廠畫面，改經外接 USB 2.0 Hub 連接後再重試。',
    )

    print('已進入 Maskrom，正在載入已稽核 RAM-only RK3566 Loader（不寫入 eMMC）...', flush=True)
    boot_out = run(rk_bin, 'boot', str(ldr))
    (folder / 'LOADER_BOOT.txt').write_text(f'loader_sha256={loader_sha256}\n{boot_out}\n')
    sleep_fn(2)
    device = wait_rockusb(
        rk_bin,
        r'DevNo=1\s+Vid=0x2207,Pid=0x[\da-f]+,LocationID=[\da-f]+\s+(?:Loader|Maskrom)',
        15,
        sleep_fn=sleep_fn,
    )
    require(device, '載入 RAM Loader 後未偵測到 RockUSB 裝置，請長按電源鍵 15–20 秒重開')

    read_order = ['boot_b', 'lba0_8191'] + sorted(k for k in SIZES if k != 'boot_b')
    inspections = {}
    sums = {}
    try:
        try:
            cap = run(rk_bin, 'read-capability')
            (folder / 'CAPABILITY.txt').write_text(cap + '\n')
        except ValueError:
            pass

        table = run(rk_bin, 'list-partitions')
        (folder / 'GPT.txt').write_text(table + '\n')
        parts = re.findall(r'(?m)^\d+\s+\d+\s+\d+\s+(\d+)\s+(\S+)', table)
        sizes = {name: int(n) for n, name in parts}
        require(
            len(parts) == len(sizes) == 21 and all(sizes.get(k) == v * 1048576 for k, v in SIZES.items()),
            'GPT 與 V05 配置不符或無法讀取',
        )

        second = folder / 'second'
        second.mkdir()
        for dest in (folder, second):
            tag = '第一次讀取' if dest == folder else '第二次讀取'
            for name in read_order:
                print(tag, name, flush=True)
                require(run(rk_bin, 'list') == device, 'USB 連線狀態變更')
                image = dest / (name + '.img')
                if name == 'lba0_8191':
                    run(rk_bin, 'read', '0', str(RAW_REGIONS[name] * 1048576), str(image))
                else:
                    run(rk_bin, 'read-partition', name, str(image))
                info = inspect(image)
                value = digest(image)
                if dest == folder:
                    sums[name] = value
                    inspections[name] = info
                else:
                    require(sums[name] == value, name + ' 兩次讀取雜湊不同')
    finally:
        if run(rk_bin, 'list') == device:
            run(rk_bin, 'reboot')
            print('已送出正常重開指令，請確認閱讀器回到原廠畫面。', flush=True)
        else:
            print('警告：裝置連線狀態變更，無法自動重開；請長按電源鍵 15–20 秒強制重開。', file=sys.stderr, flush=True)

    (folder / 'INSPECT.json').write_text(json.dumps(inspections, ensure_ascii=False, indent=2) + '\n')
    for dest in (folder, second):
        for k, v in sums.items():
            require(digest(dest / (k + '.img')) == v, k + ' 本機複核失敗')
        (dest / 'SHA256SUMS.txt').write_text(''.join(f'{v}  {k}.img\n' for k, v in sums.items()))

    final = folder.with_name(folder.name.replace('未完成', 'V05-B-14分區+GPT', 1))
    folder.rename(final)
    print('14 個分區＋前 4 MiB 二進位 GPT/IDB 雙讀、結構驗證及 SHA-256 核對全部通過（未測試還原）。', final)
    return final


if __name__ == '__main__':
    try:
        backup()
    except (Exception, KeyboardInterrupt) as e:
        sys.exit('備份未完成，請勿刷機。' + str(e))
