#!/opt/homebrew/bin/python3
"""套用待機圖.command — 同步 2027 彩色待機日曆（每日版 365 天＋月曆版）至 momoBOOK，
立即套用預覽圖，並安裝「每日自動換圖」Magisk 背景排程（零喚醒鎖、不耗電）。
"""
import datetime
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
folder_path = Path(__file__).resolve().parent
cal_dir = folder_path.parent / '待機日曆'
daily_dir = cal_dir / '每日版_2027'
adb = '/opt/homebrew/bin/adb'

AUTO_DAILY_SCRIPT = """#!/system/bin/sh
# momoBOOK 2026-2027 每日自動切換彩色待機日曆（被動檢查、不持喚醒鎖、不耗電）
PIDFILE="/data/local/tmp/standby_calendar.pid"
[ -f "$PIDFILE" ] && kill "$(cat "$PIDFILE" 2>/dev/null)" 2>/dev/null || true
(
  exec </dev/null >/dev/null 2>&1
  while [ "$(getprop sys.boot_completed)" != "1" ]; do
    sleep 5
  done
  STATE="/data/adb/.standby_calendar_day"
  while true; do
    TODAY="$(date +%Y-%m-%d)"
    YM="$(date +%Y-%m)"
    case "$TODAY" in
      202[6-9]-*|203[0-9]-*)
        LAST=""
        [ -f "$STATE" ] && LAST="$(cat "$STATE" 2>/dev/null)"
        if [ "$TODAY" != "$LAST" ]; then
          SRC=""
          if [ -f "/sdcard/Wallpaper/daily_2027/$TODAY.png" ]; then
            SRC="/sdcard/Wallpaper/daily_2027/$TODAY.png"
          else
            for f in /sdcard/Wallpaper/"$YM"-*.png; do
              if [ -f "$f" ]; then
                SRC="$f"
                break
              fi
            done
          fi
          if [ -n "$SRC" ]; then
            mkdir -p /data/mogu
            cp "$SRC" /data/mogu/1315464001.png && \\
            chown u0_a98:u0_a98 /data/mogu/1315464001.png && \\
            chmod 777 /data/mogu/1315464001.png && \\
            restorecon /data/mogu/1315464001.png && \\
            setprop persist.sys.mogu.wallpaper data/mogu/1315464001.png && \\
            echo "$TODAY" > "$STATE"
          fi
        fi
        ;;
    esac
    sleep 900
  done
) </dev/null >/dev/null 2>&1 &
echo $! > "$PIDFILE"
"""


def require(ok, message):
    if not ok:
        raise ValueError(message)


def run(*args, timeout=300, check=True):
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


def main():
    target = find_adb_target(adb)
    _, su_id = run(*target, 'shell', '/debug_ramdisk/su -c id')
    require('uid=0(root)' in su_id, f'Root 尚未就緒：{su_id}')

    daily_pngs = sorted(list(daily_dir.glob('2026-*.png')) + list(daily_dir.glob('2027-*.png'))) if daily_dir.is_dir() else []
    monthly_pngs = sorted(cal_dir.glob('2027-*.png')) if cal_dir.is_dir() else []
    require(daily_pngs or monthly_pngs, f'找不到待機日曆 PNG（請先檢查 {cal_dir}）')

    # 決定立即套用的預覽圖（若指定參數則用參數；若已進入 2027 優先套用今天；否則套用 2027-01-01 預覽）
    if len(sys.argv) > 1:
        chosen = Path(sys.argv[1]).expanduser().resolve()
        require(chosen.is_file(), f'找不到檔案：{chosen}')
    else:
        today_str = datetime.date.today().strftime('%Y-%m-%d')
        today_file = daily_dir / f'{today_str}.png'
        if today_file.is_file():
            chosen = today_file
        elif (daily_dir / '2027-01-01.png').is_file():
            chosen = daily_dir / '2027-01-01.png'
        elif daily_pngs:
            chosen = daily_pngs[0]
        else:
            chosen = monthly_pngs[0]

    run(*target, 'shell', 'mkdir -p /sdcard/Wallpaper/daily_2027')

    if daily_pngs:
        _, existing_out = run(*target, 'shell', 'ls /sdcard/Wallpaper/daily_2027 2>/dev/null || true', check=False)
        existing = {x.strip() for x in existing_out.splitlines() if x.strip()}
        to_push = [p for p in daily_pngs if p.name not in existing]
        if not to_push:
            print(f'== 1. 每日待機日曆已全部在閱讀器上（共 {len(daily_pngs)} 張，略過重複推送）==', flush=True)
        elif len(to_push) == len(daily_pngs):
            print(f'== 1. 同步 {len(daily_pngs)} 張每日待機日曆至 /sdcard/Wallpaper/daily_2027/（約需 1–2 分鐘）==', flush=True)
            run(*target, 'push', str(daily_dir) + '/.', '/sdcard/Wallpaper/daily_2027/', timeout=300)
        else:
            print(f'== 1. 增量補推 {len(to_push)} 張新的每日待機日曆至 /sdcard/Wallpaper/daily_2027/ ==', flush=True)
            for p in to_push:
                run(*target, 'push', str(p), f'/sdcard/Wallpaper/daily_2027/{p.name}')

    if monthly_pngs:
        _, m_out = run(*target, 'shell', 'ls /sdcard/Wallpaper 2>/dev/null || true', check=False)
        m_existing = {x.strip() for x in m_out.splitlines() if x.strip()}
        m_push = [p for p in monthly_pngs if p.name not in m_existing]
        if m_push:
            print(f'== 2. 同步 {len(m_push)} 張月曆版備用圖至 /sdcard/Wallpaper/ ==', flush=True)
            for p in m_push:
                run(*target, 'push', str(p), f'/sdcard/Wallpaper/{p.name}')
        else:
            print(f'== 2. 月曆版備用圖已同步（共 {len(monthly_pngs)} 張，略過重複推送）==', flush=True)

    print(f'== 3. 立即套用待機畫面：{chosen.name} ==', flush=True)
    run(*target, 'push', str(chosen), '/data/local/tmp/standby_apply.png')
    apply_cmd = (
        "/debug_ramdisk/su -c '"
        "mkdir -p /data/mogu && "
        "cp /data/local/tmp/standby_apply.png /data/mogu/1315464001.png && "
        "chown u0_a98:u0_a98 /data/mogu/1315464001.png && "
        "chmod 777 /data/mogu/1315464001.png && "
        "restorecon /data/mogu/1315464001.png && "
        "setprop persist.sys.mogu.wallpaper data/mogu/1315464001.png && "
        "rm -f /data/local/tmp/standby_apply.png'"
    )
    run(*target, 'shell', apply_cmd)

    print('== 4. 安裝「每日自動換圖」背景排程（Magisk service.d，零喚醒鎖不耗電）==', flush=True)
    tmp_sh = folder_path / '內部' / 'work' / 'momobook-daily-standby.sh'
    tmp_sh.parent.mkdir(parents=True, exist_ok=True)
    tmp_sh.write_text(AUTO_DAILY_SCRIPT, encoding='utf-8', newline='\n')
    run(*target, 'push', str(tmp_sh), '/data/local/tmp/momobook-daily-standby.sh')
    install_sh = (
        "/debug_ramdisk/su -c '"
        "mkdir -p /data/adb/service.d && "
        "rm -f /data/adb/service.d/momobook-monthly-standby.sh /data/adb/.standby_calendar_ym /data/adb/.standby_calendar_day && "
        "mv /data/local/tmp/momobook-daily-standby.sh /data/adb/service.d/momobook-daily-standby.sh && "
        "chown 0:0 /data/adb/service.d/momobook-daily-standby.sh && "
        "chmod 755 /data/adb/service.d/momobook-daily-standby.sh'"
    )
    run(*target, 'shell', install_sh)
    try:
        subprocess.run(
            [*target, 'shell', "/debug_ramdisk/su -c 'setsid sh /data/adb/service.d/momobook-daily-standby.sh </dev/null >/dev/null 2>&1 &'"],
            capture_output=True,
            timeout=5,
        )
    except subprocess.TimeoutExpired:
        pass

    print(f'\n✓ 全部同步完成！目前已直接套用今天的「{chosen.name}」。')
    print('  - 現在按一下電源鍵休眠，就能看到今天的專屬彩色待機日曆！')
    print('  - 從今天起（含 2026 年底倒數到 2027 全年），系統每天都會自動切換成當天的 YYYY-MM-DD.png。')
    print('  - 若日後想關閉自動換圖：刪除 /data/adb/service.d/momobook-daily-standby.sh 即可。')


if __name__ == '__main__':
    try:
        main()
    except (Exception, KeyboardInterrupt) as e:
        sys.exit('套用待機圖中止：' + str(e))
