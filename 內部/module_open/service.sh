#!/system/bin/sh
# 背景延遲啟用 1.5 GiB LZ4 ZRAM（使用絕對路徑與相容參數順序）
(
  sleep 2
  if [ -e /sys/block/zram0/disksize ] && ! /system/bin/grep -q zram0 /proc/swaps; then
    /system/bin/swapoff /dev/block/zram0 2>/dev/null
    echo 1 > /sys/block/zram0/reset 2>/dev/null
    echo lz4 > /sys/block/zram0/comp_algorithm 2>/dev/null
    echo 1610612736 > /sys/block/zram0/disksize
    /system/bin/mkswap /dev/block/zram0 >/dev/null 2>&1
    /system/bin/swapon -p 32767 /dev/block/zram0
  fi
  /system/bin/cat /proc/swaps > /cache/momobook_zram.log 2>&1
) &
