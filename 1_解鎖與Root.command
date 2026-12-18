#!/opt/homebrew/bin/python3
"""1_解鎖與Root.command — 以本機已驗證原廠 boot_b.img 植入 Magisk v31.1（不動 super 分區）。

安全閘門：
1. 核對原廠備份 boot_b.img、RAM-only Loader、Magisk v31.1 APK 三者釘選 SHA-256。
2. 核對單台已授權 V05 槽位 _b、電量 >= 80%，需人工輸入 YES 確認。
3. 在裝置端執行官方 boot_patch.sh 並注入 overlay.d/bootstrap.rc，拉回 Mac 補齊至 96 MiB 後通過 verify_v05 結構檢查。
4. 經 Maskrom 寫入 boot_b 後「立刻讀回 96 MiB 比對 SHA-256」；完全一致才送出重開機，否則留在 Maskrom。
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True
folder_path = Path(__file__).resolve().parent
root = folder_path.parent
pack = folder_path / '內部'
sys.path.insert(0, str(pack))
from verify_v05 import SIZES, inspect

adb = '/opt/homebrew/bin/adb'
rk = str(pack / 'rkdeveloptool')
loader_path = pack / 'rk3566_loader_unrestricted.bin'
loader_sha256 = 'c6215f332cb0d348cd4b541416574e42828712dfd790b177457445b0c5612263'

stock_boot_b = root / 'V05-recovery' / '20261219-010148-V05-B-14分區+GPT-d4_6kunz' / 'boot_b.img'
stock_boot_sha256 = 'a73d653741ff8d56816307651cabb729d59af69be4fdb246f37fa99351da6d5f'

magisk_apk = pack / 'downloads' / 'Magisk-v31.1.apk'
magisk_sha256 = '89cefac0a318afa39fb3880c45c87b036c05bc1ebf02a7a715b7f8d7c26ac6e7'
bootstrap_rc = pack / 'module_open' / 'bootstrap.rc'

version = 'MOMO_EPD108_A06_T111_V05'
boot_size = SIZES['boot_b'] * 1048576  # 100,663,296 bytes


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


def extract_magisk_tools(apk_path: Path, dest: Path):
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(apk_path) as z:
        for member in z.namelist():
            if member.startswith('assets/') and not member.endswith('/') and '/dexopt/' not in member:
                out = dest / Path(member).name
                out.write_bytes(z.read(member))
                out.chmod(0o755)
            elif member.startswith('lib/arm64-v8a/lib') and member.endswith('.so'):
                short = Path(member).name[3:-3]  # libmagiskboot.so -> magiskboot
                out = dest / short
                out.write_bytes(z.read(member))
                out.chmod(0o755)
    for req in ('boot_patch.sh', 'util_functions.sh', 'magiskboot', 'magiskinit', 'magisk', 'init-ld', 'busybox', 'magiskpolicy'):
        require((dest / req).is_file(), f'Magisk APK 缺少必要元件：{req}')


def pad_to_partition(src: Path, dst: Path, target_size: int):
    raw = src.read_bytes()
    require(0 < len(raw) <= target_size, f'修補後映像大小異常：{len(raw)} bytes')
    with dst.open('wb') as f:
        f.write(raw)
        if len(raw) < target_size:
            f.write(b'\x00' * (target_size - len(raw)))


def main(
    adb_bin=adb,
    rk_bin=rk,
    stock_boot=stock_boot_b,
    ldr=loader_path,
    magisk=magisk_apk,
    work_dir=None,
    confirm_fn=None,
    sleep_fn=time.sleep,
):
    os.umask(0o077)
    work = Path(work_dir) if work_dir is not None else (pack / 'work')
    work.mkdir(parents=True, exist_ok=True)

    print('== 1. 事前雜湊與裝置安全檢查 ==', flush=True)
    require(stock_boot.is_file() and digest(stock_boot) == stock_boot_sha256, '原廠 boot_b.img 缺失或 SHA-256 不符，中止操作')
    require(ldr.is_file() and digest(ldr) == loader_sha256, 'RAM-only Loader 缺失或 SHA-256 不符，中止操作')
    require(magisk.is_file() and digest(magisk) == magisk_sha256, 'Magisk-v31.1.apk 缺失或 SHA-256 不符，中止操作')
    require(bootstrap_rc.is_file(), f'找不到 {bootstrap_rc}')
    require(shutil.disk_usage(work).free >= 512 * 1048576, 'Mac 可用空間不足 512 MiB')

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
        '韌體版本或槽位不符（僅支援 V05 槽位 _b）',
    )
    level = re.search(r'(?m)^\s*level: (\d+)', run(*target, 'shell', 'dumpsys', 'battery'))
    require(level and int(level[1]) >= 80, '請先充電到 80% 以上')
    require(not run(rk_bin, 'list'), '請移除其他 RockUSB 裝置')

    print('即將以原廠 boot_b.img 修補 Magisk v31.1，並寫入本機 boot_b（不動 super、不改其他分區）。')
    print('建議經外接 USB 2.0 Hub 連接，全程請勿拔線。')
    ans = confirm_fn() if confirm_fn is not None else input('請輸入大寫 YES 確認繼續（其他任意鍵取消）：').strip()
    require(ans == 'YES', '使用者取消操作，未做任何寫入')

    print('== 2. 於裝置端執行官方 Magisk v31.1 boot_patch.sh 並注入 overlay.d/bootstrap.rc ==', flush=True)
    with tempfile.TemporaryDirectory() as td:
        magisk_dir = Path(td) / 'magisk_patch'
        extract_magisk_tools(magisk, magisk_dir)
        run(*target, 'shell', 'rm -rf /data/local/tmp/magisk_patch && mkdir -p /data/local/tmp/magisk_patch')
        for item in sorted(magisk_dir.iterdir()):
            run(*target, 'push', str(item), f'/data/local/tmp/magisk_patch/{item.name}')
        run(*target, 'push', str(bootstrap_rc), '/data/local/tmp/magisk_patch/bootstrap.rc')
        run(*target, 'push', str(stock_boot), '/data/local/tmp/magisk_patch/boot_b.img')

        patch_cmd = (
            'cd /data/local/tmp/magisk_patch && chmod 755 * && '
            'BOOTMODE=true KEEPVERITY=true KEEPFORCEENCRYPT=false PATCHVBMETAFLAG=true '
            'sh ./boot_patch.sh ./boot_b.img && '
            'rm -rf work_rc && mkdir work_rc && cd work_rc && '
            '../magiskboot unpack ../new-boot.img && '
            '../magiskboot cpio ramdisk.cpio "add 0644 overlay.d/bootstrap.rc ../bootstrap.rc" && '
            '../magiskboot repack ../new-boot.img ../boot_b_magisk_raw.img'
        )
        patch_log = run(*target, 'shell', patch_cmd, timeout=300)
        (work / 'patch.log').write_text(patch_log + '\n')
        print(patch_log, flush=True)

        raw_patched = work / 'boot_b_magisk_raw.img'
        padded_patched = work / 'boot_b_magisk.img'
        run(*target, 'pull', '/data/local/tmp/magisk_patch/boot_b_magisk_raw.img', str(raw_patched))

    print('== 3. 本機補齊 96 MiB 並執行寫前結構驗證 ==', flush=True)
    pad_to_partition(raw_patched, padded_patched, boot_size)
    info = inspect(padded_patched, partition_name='boot_b')
    expected_sha = digest(padded_patched)
    require(expected_sha != stock_boot_sha256, '修補後映像與原廠相同，修補未生效')
    (work / 'boot_b_magisk.sha256').write_text(f'{expected_sha}  boot_b_magisk.img\n')
    print(f'修補檔結構驗證通過：{info}', flush=True)
    print(f'目標寫入 SHA-256：{expected_sha}', flush=True)

    print('== 4. 進入 Maskrom 寫入 boot_b 並立即讀回 96 MiB 比對 ==', flush=True)
    run(*target, 'reboot', 'loader')
    loader_dev = wait_rockusb(rk_bin, r'DevNo=1\s+Vid=0x2207,Pid=0x[\da-f]+,LocationID=[\da-f]+\s+Loader', 45, sleep_fn=sleep_fn)
    require(loader_dev, '未偵測到原廠 Loader，尚未寫入任何資料')

    run(rk_bin, 'reboot-maskrom')
    sleep_fn(2)
    maskrom_dev = wait_rockusb(rk_bin, r'DevNo=1\s+Vid=0x2207,Pid=0x[\da-f]+,LocationID=[\da-f]+\s+Maskrom', 30, sleep_fn=sleep_fn)
    require(maskrom_dev, '未偵測到 Maskrom（建議使用 USB 2.0 Hub），尚未寫入任何資料；長按電源鍵 15–20 秒可重開')

    run(rk_bin, 'boot', str(ldr))
    sleep_fn(2)
    device = wait_rockusb(rk_bin, r'DevNo=1\s+Vid=0x2207,Pid=0x[\da-f]+,LocationID=[\da-f]+\s+(?:Loader|Maskrom)', 15, sleep_fn=sleep_fn)
    require(device, '載入 RAM Loader 後裝置失聯，尚未寫入任何資料')

    table = run(rk_bin, 'list-partitions')
    parts = re.findall(r'(?m)^\d+\s+\d+\s+\d+\s+(\d+)\s+(\S+)', table)
    sizes = {name: int(n) for n, name in parts}
    require(len(parts) == len(sizes) == 21 and sizes.get('boot_b') == boot_size, 'GPT 與 V05 不符，拒絕寫入')

    print('正在寫入 boot_b（96 MiB）...', flush=True)
    run(rk_bin, 'write-partition', 'boot_b', str(padded_patched), timeout=300)

    verify_img = work / 'boot_b_readback.img'
    print('正在讀回 boot_b 核對 SHA-256...', flush=True)
    run(rk_bin, 'read-partition', 'boot_b', str(verify_img), timeout=300)
    actual_sha = digest(verify_img)
    if actual_sha != expected_sha:
        raise ValueError(
            f'讀回驗證不一致！未執行重開機，裝置仍留在 Maskrom。'
            f'期望 {expected_sha}，實際 {actual_sha}。請直接執行「還原原廠boot_b.command」刷回原廠映像。'
        )
    print('✓ 寫回與讀回 96 MiB SHA-256 完全一致！正在重開機...', flush=True)
    run(rk_bin, 'reboot')

    print('== 5. 等待開機完成並補齊 /data/adb/magisk 環境 ==', flush=True)
    booted = False
    for _ in range(90):
        sleep_fn(2)
        try:
            devs = run(adb_bin, 'devices', '-l').splitlines()
            rws = [x for x in devs if x and not x.startswith(('List of devices', '*')) and 'model:momoBOOK' in x and x.split()[1] == 'device']
            if len(rws) == 1:
                tr = re.search(r'transport_id:(\d+)', rws[0])
                if tr:
                    t2 = (adb_bin, '-t', tr[1])
                    if run(*t2, 'shell', 'getprop', 'sys.boot_completed') == '1':
                        target = t2
                        booted = True
                        break
        except ValueError:
            pass
    require(booted, '等待開機逾時；請確認閱讀器畫面（若異常可執行「還原原廠boot_b.command」）')

    # 等待 bootstrap.rc 的 sys.boot_completed=1 指令完成授權
    sleep_fn(3)
    bt = run(*target, 'shell', 'getprop', 'ro.build.type')
    su_id = run(*target, 'shell', '/debug_ramdisk/su -c id')
    require(bt == 'userdebug', f'ro.build.type 預期 userdebug，實際為 {bt}')
    require('uid=0(root)' in su_id, f'Root 驗證失敗：{su_id}')
    print(f'✓ ro.build.type={bt}，Root 正常：{su_id}', flush=True)

    setup_env = (
        '/debug_ramdisk/su -c "'
        'mkdir -p /data/adb/magisk /data/adb/modules && '
        'cp -f /data/local/tmp/magisk_patch/busybox '
        '/data/local/tmp/magisk_patch/magiskboot '
        '/data/local/tmp/magisk_patch/magiskinit '
        '/data/local/tmp/magisk_patch/magiskpolicy '
        '/data/local/tmp/magisk_patch/magisk '
        '/data/local/tmp/magisk_patch/init-ld '
        '/data/local/tmp/magisk_patch/bootctl '
        '/data/local/tmp/magisk_patch/util_functions.sh '
        '/data/local/tmp/magisk_patch/boot_patch.sh '
        '/data/local/tmp/magisk_patch/addon.d.sh '
        '/data/local/tmp/magisk_patch/module_installer.sh '
        '/data/local/tmp/magisk_patch/uninstaller.sh '
        '/data/local/tmp/magisk_patch/app_functions.sh '
        '/data/local/tmp/magisk_patch/main.jar '
        '/data/adb/magisk/ && '
        'chown -R 0:0 /data/adb/magisk && '
        'chmod -R 755 /data/adb/magisk && '
        'chcon -R u:object_r:system_file:s0 /data/adb/magisk && '
        'rm -rf /data/local/tmp/magisk_patch"'
    )
    run(*target, 'shell', setup_env)
    print('✓ 第一階段完成（已解鎖 Root 並補齊 /data/adb/magisk）。請繼續執行「2_部署模組與安裝App.command」。', flush=True)
    return expected_sha


if __name__ == '__main__':
    try:
        main()
    except (Exception, KeyboardInterrupt) as e:
        sys.exit('第一階段中止：' + str(e))
