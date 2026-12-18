#!/opt/homebrew/bin/python3
"""從官方 rockchip-linux/rkbin 元件可重現建置 RAM-only 無讀取上限 RK3566 Loader。

本腳本僅產生 471 (UsbHead + rk3566_ddr) 與 472 (修補 0xCC 上限之 rk356x_usbplug)，
刻意不含 FlashBoot/FlashData，因此只能載入 RAM (rkdeveloptool boot)，不會寫入 eMMC。
"""
import hashlib
import struct
import sys
from pathlib import Path

EXPECTED_DDR_SHA256 = "9966c21aadf00737ccecc2fad6fe3c902ff26956433029f70dfd759d4f60616a"
EXPECTED_PLUG_SHA256 = "4038b7857b840f539760decc0daf1601b8ff61cc17798101e93b11128a7f333e"

# rk356x_usbplug_v1.17.bin 中兩處比對讀取上限後跳往 memset(..., 0xCC, ...) 的條件分支：
#   0xa0a4: 54000242 (b.hs 0xa0ec) -> d503201f (nop)
#   0xa1a4: 54000b82 (b.hs 0xa314) -> d503201f (nop)
PATCHES = (
    (0xA0A4, bytes.fromhex("42020054"), bytes.fromhex("1f2003d5")),
    (0xA1A4, bytes.fromhex("820b0054"), bytes.fromhex("1f2003d5")),
)


def rk_crc32(buf: bytes) -> int:
    table = []
    for i in range(256):
        c = i << 24
        for _ in range(8):
            c = ((c << 1) ^ 0x04C10DB7) & 0xFFFFFFFF if (c & 0x80000000) else (c << 1) & 0xFFFFFFFF
        table.append(c)
    crc = 0
    for b in buf:
        crc = ((crc << 8) ^ table[((crc >> 24) ^ b) & 0xFF]) & 0xFFFFFFFF
    return crc


def pad2048(data: bytes) -> bytes:
    rem = len(data) % 2048
    return data if rem == 0 else data + b"\x00" * (2048 - rem)


def build_rkns_usbhead(ddr_padded: bytes, plug_padded: bytes) -> bytes:
    """建立 RK3566/RK3568 NEWIDB UsbHead (RKNS, 2048 bytes)，填入最新 SHA-256。"""
    head = bytearray(2048)
    head[0:4] = b"RKNS"
    struct.pack_into("<HHI", head, 8, 0x0180, 2, 1)  # entry0 offset=0x180? flags matching boot_merger

    ddr_sec = len(ddr_padded) // 512
    plug_sec = len(plug_padded) // 512

    # Entry 0: DDR init (471)
    struct.pack_into("<HHI", head, 0x78, 4, ddr_sec, 0xFFFFFFFF)
    struct.pack_into("<II", head, 0x80, 0, 1)
    head[0x90:0xB0] = hashlib.sha256(ddr_padded).digest()

    # Entry 1: UsbPlug (472)
    struct.pack_into("<HHI", head, 0xD0, 4 + ddr_sec, plug_sec, 0xFFFFFFFF)
    struct.pack_into("<II", head, 0xD8, 0, 2)
    head[0xE8:0x108] = hashlib.sha256(plug_padded).digest()

    # Header SHA-256
    head[0x600:0x620] = hashlib.sha256(head[0x000:0x600]).digest()
    return bytes(head)


def pack_entry(etype: int, name: str, data_off: int, data_size: int, delay: int = 0) -> bytes:
    # szName[20] 須至少保留 1 個 UTF-16 NUL 結尾（最多 19 字元）
    wname = name[:19].encode("utf-16-le").ljust(40, b"\x00")
    return struct.pack("<BI40sIII", 57, etype, wname, data_off, data_size, delay)


def build(ddr_path: Path, plug_path: Path, out_path: Path) -> str:
    ddr = ddr_path.read_bytes()
    plug = bytearray(plug_path.read_bytes())

    ddr_hash = hashlib.sha256(ddr).hexdigest()
    plug_hash = hashlib.sha256(plug).hexdigest()
    if ddr_hash != EXPECTED_DDR_SHA256:
        raise ValueError(f"DDR 雜湊不符: {ddr_hash}")
    if plug_hash != EXPECTED_PLUG_SHA256:
        raise ValueError(f"UsbPlug 雜湊不符: {plug_hash}")

    for off, old_bytes, new_bytes in PATCHES:
        actual = bytes(plug[off : off + len(old_bytes)])
        if actual != old_bytes:
            raise ValueError(f"UsbPlug 位移 {off:#x} 原始位元組不符: {actual.hex()}")
        plug[off : off + len(new_bytes)] = new_bytes

    ddr_padded = pad2048(ddr)
    plug_padded = pad2048(bytes(plug))
    usbhead = build_rkns_usbhead(ddr_padded, plug_padded)

    # RKBOOT Header (102 bytes) + 3 entries (3 * 57 = 171 bytes) => payloads start at 273
    hdr_size = 102
    entry_size = 57
    c471_off = hdr_size
    c472_off = c471_off + 2 * entry_size
    ldr_off = c472_off + 1 * entry_size
    data_start = ldr_off  # ldr_num = 0 (RAM-only, no FlashData/FlashBoot)

    off_head = data_start
    off_ddr = off_head + len(usbhead)
    off_plug = off_ddr + len(ddr_padded)

    header = struct.pack(
        "<4sHIIHBBBBB4sBIBBIBBIBBB57s",
        b"LDR ",
        hdr_size,
        0x00000101,           # version 1.01
        0x01000000,           # merge_version
        2026, 12, 19, 0, 0, 0,
        b"8653",              # RK3568 / RK3566 (0x33353638 LE)
        2, c471_off, entry_size,
        1, c472_off, entry_size,
        0, ldr_off, entry_size,
        0,                    # sign_flag = 0 (unsigned)
        1,                    # rc4_flag = 1 (RC4 disabled, matches 471_RC4_OFF/RC4_OFF)
        b"\x00" * 57,
    )
    assert len(header) == hdr_size

    entries = b"".join([
        pack_entry(1, "UsbHead", off_head, len(usbhead), 0),
        pack_entry(1, "rk3566_ddr_1056MHz_v", off_ddr, len(ddr_padded), 1),
        pack_entry(2, "rk356x_usbplug_v1", off_plug, len(plug_padded), 0),
    ])

    body = header + entries + usbhead + ddr_padded + plug_padded
    crc = rk_crc32(body)
    final = body + struct.pack("<I", crc)
    out_path.write_bytes(final)
    return hashlib.sha256(final).hexdigest()


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(f"用法: {sys.argv[0]} <rk3566_ddr_1056MHz_v1.26.bin> <rk356x_usbplug_v1.17.bin> <output.bin>")
    digest = build(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
    print("OK", sys.argv[3], "sha256:", digest)
