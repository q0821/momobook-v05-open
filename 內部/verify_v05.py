"""核對此台 V05 的 14 個分區（單位為 MiB）與關鍵映像內部結構。"""
from pathlib import Path
import struct
import sys
import zlib

SIZES = dict(security=4, uboot_a=4, uboot_b=4, waveform=2, trust_a=4, trust_b=4,
             misc=4, dtbo_a=4, dtbo_b=4, vbmeta_a=1, vbmeta_b=1, boot_a=96,
             boot_b=96, baseparameter=1)

# 額外唯讀備份之非分區區段（單位 MiB）：LBA 0..8191 含二進位 Primary GPT 與 Rockchip IDB/SPL
RAW_REGIONS = dict(lba0_8191=4)

_MASK_BLOCK = b'\xcc' * 4096
_FDT_MAGIC = b'\xd0\x0d\xfe\xed'
_DTBO_MAGIC = b'\xd7\xb7\xab\x1e'
_AVB_MAGIC = b'AVB0'
_BOOT_MAGIC = b'ANDROID!'
_TRUST_MAGICS = (_FDT_MAGIC, b'BL3X', b'RKNS', b'OPTE', b'LDR ')
_UBOOT_MAGICS = (_FDT_MAGIC, b'LDR ', b'RKNS')
_COMPRESSED_MAGICS = (
    b'\x1f\x8b\x08',       # gzip
    b'\x02\x21\x4c\x18',   # lz4 legacy
    b'\x04\x22\x4d\x18',   # lz4 frame
    b'\x28\xb5\x2f\xfd',   # zstd
    b'\xfd7zXZ\x00',       # xz
    b'BZh',                # bzip2
)
_CPIO_MAGICS = (b'070701', b'070702')


def _align(value: int, page: int) -> int:
    return ((value + page - 1) // page) * page


def _check_not_masked(f, size: int, name: str) -> None:
    f.seek(0)
    for offset in range(0, size, 4096):
        block = f.read(4096)
        if len(block) != 4096 or block == _MASK_BLOCK:
            raise ValueError(f"{name} 位移 {offset} 讀取不完整或疑似 0xCC 遮蔽")


def _is_constant_bytes(buf: bytes) -> bool:
    return not buf or buf == buf[:1] * len(buf)


def _check_payload_diversity(f, start: int, length: int, label: str, min_unique: int = 16) -> None:
    """抽查有效資料區段，拒絕檔頭正確但內容全零或單一固定值填充，同時容許未壓縮核心內合法的零填充對齊頁。"""
    if length <= 0:
        return
    win = min(4096, length)
    if length >= 32768:
        offsets = [start + (length * i) // 8 for i in range(8)]
    elif length >= 16384:
        offsets = [start, start + length // 4, start + length // 2, start + (3 * length) // 4]
    else:
        offsets = [start]

    seen_diverse = 0
    for off in offsets:
        f.seek(off)
        sample = f.read(win)
        if len(sample) != win:
            raise ValueError(f"{label} 位移 {off} 讀取不足")
        if _is_constant_bytes(sample) and sample[0] not in (0x00, 0xFF):
            raise ValueError(f"{label} 位移 {off} 為單一固定值 0x{sample[0]:02x} 填充")
        if len(set(sample)) >= min_unique:
            seen_diverse += 1
    need = max(1, (len(offsets) + 1) // 2)
    if seen_diverse < need:
        raise ValueError(f"{label} 有效多樣性視窗不足 ({seen_diverse}/{len(offsets)})，疑似空白或無效填充")


def _check_gzip_stream(f, start: int, length: int, label: str, expect_cpio: bool = False) -> int:
    """串流完整解壓 gzip，驗證尾端 CRC32 與輸出開頭（ramdisk 額外驗證 CPIO 魔數）。"""
    f.seek(start)
    dec = zlib.decompressobj(16 + zlib.MAX_WBITS)
    remaining = length
    total_out = 0
    head_out = bytearray()
    try:
        while remaining > 0:
            chunk = f.read(min(remaining, 262144))
            if not chunk:
                raise ValueError(f"{label} gzip 資料提前結束")
            remaining -= len(chunk)
            out = dec.decompress(chunk)
            if len(head_out) < 64 and out:
                head_out.extend(out[: 64 - len(head_out)])
            total_out += len(out)
            if dec.eof:
                break
        tail = dec.flush()
        if len(head_out) < 64 and tail:
            head_out.extend(tail[: 64 - len(head_out)])
        total_out += len(tail)
    except zlib.error as exc:
        raise ValueError(f"{label} gzip 解壓或 CRC32 驗證失敗: {exc}") from exc
    if not dec.eof:
        raise ValueError(f"{label} gzip 串流未達結尾 (EOF)，資料可能截斷")
    if total_out < 64:
        raise ValueError(f"{label} gzip 解壓輸出異常過短")
    if expect_cpio and not any(bytes(head_out).startswith(m) for m in _CPIO_MAGICS):
        raise ValueError(f"{label} 解壓後開頭不是有效 CPIO 封存")
    return total_out


def _check_boot(f, size: int, name: str) -> dict:
    f.seek(0)
    hdr = f.read(2048)
    if len(hdr) < 2048 or not hdr.startswith(_BOOT_MAGIC):
        raise ValueError(f"{name} 開機檔頭不是 ANDROID!")

    header_version = struct.unpack_from('<I', hdr, 40)[0]
    if header_version not in (0, 1, 2, 3, 4):
        raise ValueError(f"{name} 不支援的 Android boot header_version={header_version}")

    dtb_size = 0
    dtb_off = 0
    if header_version <= 2:
        kernel_size = struct.unpack_from('<I', hdr, 8)[0]
        ramdisk_size = struct.unpack_from('<I', hdr, 16)[0]
        second_size = struct.unpack_from('<I', hdr, 24)[0]
        page_size = struct.unpack_from('<I', hdr, 36)[0]
        if page_size not in (2048, 4096, 8192, 16384):
            raise ValueError(f"{name} page_size={page_size} 異常")
        kernel_off = page_size
        ramdisk_off = kernel_off + _align(kernel_size, page_size)
        second_off = ramdisk_off + _align(ramdisk_size, page_size)
        total_end = second_off + _align(second_size, page_size)
        if header_version >= 1:
            rec_dtbo_size = struct.unpack_from('<I', hdr, 1632)[0]
            hdr_size = struct.unpack_from('<I', hdr, 1644)[0]
            if hdr_size < 1632 or hdr_size > page_size:
                raise ValueError(f"{name} header_size={hdr_size} 異常")
            total_end += _align(rec_dtbo_size, page_size)
        if header_version == 2:
            dtb_size = struct.unpack_from('<I', hdr, 1648)[0]
            dtb_off = total_end
            total_end += _align(dtb_size, page_size)
    else:
        kernel_size = struct.unpack_from('<I', hdr, 8)[0]
        ramdisk_size = struct.unpack_from('<I', hdr, 12)[0]
        hdr_size = struct.unpack_from('<I', hdr, 20)[0]
        second_size = 0
        page_size = 4096
        if hdr_size < 1580 or hdr_size > page_size:
            raise ValueError(f"{name} header_size={hdr_size} 異常")
        kernel_off = page_size
        ramdisk_off = kernel_off + _align(kernel_size, page_size)
        second_off = ramdisk_off
        total_end = ramdisk_off + _align(ramdisk_size, page_size)

    if kernel_size < 65536:
        raise ValueError(f"{name} kernel_size={kernel_size} 過小，不像有效核心")
    if total_end > size:
        raise ValueError(f"{name} 宣告總長 {total_end} 超出分區容量 {size}")

    # 驗證核心魔數與資料多樣性
    f.seek(kernel_off)
    khead = f.read(64)
    is_arm64_image = len(khead) >= 60 and khead[56:60] == b'ARM\x64'
    is_compressed = any(khead.startswith(m) for m in _COMPRESSED_MAGICS)
    is_fit = khead.startswith(_FDT_MAGIC)
    if not (is_arm64_image or is_compressed or is_fit):
        raise ValueError(f"{name} 核心區段 (位移 {kernel_off}) 未見已知 ARM64/壓縮/FIT 魔數")
    _check_payload_diversity(f, kernel_off, kernel_size, f"{name} 核心區段")
    if khead.startswith(b'\x1f\x8b\x08'):
        _check_gzip_stream(f, kernel_off, kernel_size, f"{name} 核心區段")

    # 驗證 ramdisk（若有）
    if ramdisk_size > 0:
        f.seek(ramdisk_off)
        rhead = f.read(16)
        r_ok = any(rhead.startswith(m) for m in _COMPRESSED_MAGICS + _CPIO_MAGICS)
        if not r_ok:
            raise ValueError(f"{name} ramdisk (位移 {ramdisk_off}) 未見已知壓縮或 CPIO 魔數")
        _check_payload_diversity(f, ramdisk_off, ramdisk_size, f"{name} ramdisk")
        if rhead.startswith(b'\x1f\x8b\x08'):
            _check_gzip_stream(f, ramdisk_off, ramdisk_size, f"{name} ramdisk", expect_cpio=True)

    # 驗證 second（例如 Rockchip resource RSCE 或 DTB）
    if second_size > 0:
        _check_payload_diversity(f, second_off, second_size, f"{name} second 區段", min_unique=8)

    # 驗證 header v2 DTB（FDT 0xd00dfeed）
    if dtb_size > 0:
        f.seek(dtb_off)
        dhead = f.read(8)
        if len(dhead) < 8 or not dhead.startswith(_FDT_MAGIC):
            raise ValueError(f"{name} DTB 區段 (位移 {dtb_off}) 不是有效 FDT (0xd00dfeed)")
        fdt_total = struct.unpack_from('>I', dhead, 4)[0]
        if fdt_total < 40 or fdt_total > dtb_size:
            raise ValueError(f"{name} DTB totalsize={fdt_total} 超出宣告 dtb_size={dtb_size}")

    return dict(
        kind='android_boot',
        header_version=header_version,
        page_size=page_size,
        kernel_size=kernel_size,
        ramdisk_size=ramdisk_size,
        second_size=second_size,
        dtb_size=dtb_size,
        total_end=total_end,
    )


def _check_vbmeta(f, size: int, name: str) -> dict:
    f.seek(0)
    hdr = f.read(256)
    if len(hdr) < 256 or not hdr.startswith(_AVB_MAGIC):
        raise ValueError(f"{name} 檔頭不是 AVB0")
    major, minor = struct.unpack_from('>II', hdr, 4)
    auth_size, aux_size = struct.unpack_from('>QQ', hdr, 12)
    algo = struct.unpack_from('>I', hdr, 28)[0]
    flags = struct.unpack_from('>I', hdr, 120)[0]
    release = hdr[128:176].split(b'\x00', 1)[0].decode('ascii', errors='ignore')
    if major != 1 or (256 + auth_size + aux_size) > size:
        raise ValueError(f"{name} AVB 標頭欄位異常 (v{major}.{minor}, auth={auth_size}, aux={aux_size})")
    if aux_size == 0:
        # 原廠停用 AVB 驗證之未簽章 vbmeta（avbtool --flags 2）：auth=0, aux=0, algo=0, flags 含 bit1 且帶 avbtool 字串
        if not (auth_size == 0 and algo == 0 and (flags & 2) and release.startswith('avbtool')):
            raise ValueError(f"{name} AVB 標頭欄位異常 (v{major}.{minor}, auth={auth_size}, aux={aux_size}, flags={flags})")
    else:
        _check_payload_diversity(f, 0, 256 + auth_size + aux_size, f"{name} AVB 資料")
    return dict(
        kind='avb_vbmeta',
        version=f'{major}.{minor}',
        auth_size=auth_size,
        aux_size=aux_size,
        flags=flags,
        release=release,
    )


def _check_dtbo(f, size: int, name: str) -> dict:
    f.seek(0)
    hdr = f.read(64)
    if len(hdr) < 64 or not hdr.startswith(_DTBO_MAGIC):
        raise ValueError(f"{name} 檔頭不是 Android DTBO (0xd7b7ab1e)")
    (_, total_size, header_size, entry_size, entry_count,
     entries_off, page_size, version) = struct.unpack_from('>IIIIIIII', hdr, 0)
    if (header_size < 32 or entry_size < 32 or entry_count < 1
            or total_size > size or entries_off + entry_size * entry_count > total_size):
        raise ValueError(f"{name} DTBO 標頭異常 (entries={entry_count}, total={total_size})")
    f.seek(entries_off)
    first_entry = f.read(entry_size)
    dt_size, dt_offset = struct.unpack_from('>II', first_entry, 0)
    if dt_size < 40 or dt_offset + dt_size > total_size:
        raise ValueError(f"{name} DTBO 首筆項目範圍異常 (off={dt_offset}, size={dt_size})")
    f.seek(dt_offset)
    if f.read(4) != _FDT_MAGIC:
        raise ValueError(f"{name} DTBO 首筆項目位移 {dt_offset} 不是有效 FDT (0xd00dfeed)")
    _check_payload_diversity(f, dt_offset, dt_size, f"{name} DTBO FDT")
    return dict(kind='android_dtbo', version=version, entry_count=entry_count, total_size=total_size)


def _check_fdt_or_rk(f, size: int, name: str, magics: tuple, allow_all_zero: bool = False) -> dict:
    f.seek(0)
    head = f.read(64)
    if allow_all_zero:
        f.seek(0)
        all_zero = True
        for _ in range(0, size, 65536):
            blk = f.read(65536)
            if any(blk):
                all_zero = False
                break
        if all_zero:
            return dict(kind='empty_zero', note='全零保留分區（RK3566 FIT 模式常見）')

    if not any(head.startswith(m) for m in magics):
        raise ValueError(f"{name} 檔頭 {head[:4].hex()} 不符預期格式")
    if head.startswith(_FDT_MAGIC):
        totalsize = struct.unpack_from('>I', head, 4)[0]
        if totalsize < 64 or totalsize > size:
            raise ValueError(f"{name} FIT/FDT totalsize={totalsize} 超出範圍")
        _check_payload_diversity(f, 0, totalsize, f"{name} FIT 資料")
        return dict(kind='fit_image', totalsize=totalsize)
    _check_payload_diversity(f, 0, min(size, 65536), f"{name} 映像資料")
    return dict(kind='rockchip_binary', magic=head[:4].hex())


def _check_waveform(f, size: int, name: str) -> dict:
    f.seek(0)
    head = f.read(65536)
    if _is_constant_bytes(head):
        raise ValueError(f"{name} 前 64 KiB 為單一固定值 0x{head[0]:02x}，疑似無效波形檔")
    if len(set(head)) < 16:
        raise ValueError(f"{name} 前 64 KiB 位元組多樣性不足，疑似異常")
    return dict(kind='epd_waveform', head_hex=head[:8].hex())


def _check_generic_nonzero_constant(f, size: int, name: str) -> dict:
    """security / misc / baseparameter 可合法為全零，但拒絕整顆非零單一常數填充（如全 0x55）。"""
    f.seek(0)
    first = f.read(65536)
    if first and first[0] != 0x00 and _is_constant_bytes(first):
        # 確認是否整檔都是同一個非零常數（0xFF 視同未寫入擦除態，僅針對如 0x55/0xAA 等固定測試樣本拒絕）
        if first[0] != 0xff:
            raise ValueError(f"{name} 前 64 KiB 全為非零固定值 0x{first[0]:02x}")
    if name == 'baseparameter.img' and first.startswith(b'BASP'):
        return dict(kind='rk_baseparameter', magic='BASP')
    return dict(kind='raw_partition', all_zero_prefix=(not any(first)))


def _check_lba0_8191(f, size: int, name: str) -> dict:
    """驗證 LBA 0..8191 (4 MiB)：二進位 Primary GPT (CRC32 + 21 分區表) 與 LBA 0x40 IDB/SPL。"""
    f.seek(512)
    gpt_hdr = f.read(512)
    if len(gpt_hdr) < 92 or not gpt_hdr.startswith(b'EFI PART'):
        raise ValueError(f"{name} LBA 1 找不到 EFI PART 二進位 GPT 標頭")
    hdr_size = struct.unpack_from('<I', gpt_hdr, 12)[0]
    hdr_crc = struct.unpack_from('<I', gpt_hdr, 16)[0]
    if hdr_size < 92 or hdr_size > 512:
        raise ValueError(f"{name} GPT header_size={hdr_size} 異常")
    hdr_for_crc = bytearray(gpt_hdr[:hdr_size])
    hdr_for_crc[16:20] = b'\x00\x00\x00\x00'
    if (zlib.crc32(hdr_for_crc) & 0xFFFFFFFF) != hdr_crc:
        raise ValueError(f"{name} GPT 標頭 CRC32 驗證失敗")

    entries_lba = struct.unpack_from('<Q', gpt_hdr, 72)[0]
    num_entries, entry_size, entries_crc = struct.unpack_from('<III', gpt_hdr, 80)
    if entries_lba < 2 or entry_size < 128 or num_entries < 21:
        raise ValueError(f"{name} GPT 分區表參數異常 (lba={entries_lba}, num={num_entries}, esz={entry_size})")
    entries_off = entries_lba * 512
    entries_len = num_entries * entry_size
    if entries_off + entries_len > size:
        raise ValueError(f"{name} GPT 分區表超出讀取範圍")
    f.seek(entries_off)
    entries_raw = f.read(entries_len)
    if (zlib.crc32(entries_raw) & 0xFFFFFFFF) != entries_crc:
        raise ValueError(f"{name} GPT 分區表項目 CRC32 驗證失敗")

    found = {}
    for i in range(num_entries):
        ent = entries_raw[i * entry_size : (i + 1) * entry_size]
        if ent[:16] == b'\x00' * 16:
            continue
        first_lba, last_lba = struct.unpack_from('<QQ', ent, 32)
        pname = ent[56:128].decode('utf-16-le', errors='ignore').split('\x00', 1)[0]
        if pname and last_lba >= first_lba:
            found[pname] = (last_lba - first_lba + 1) * 512
    if len(found) != 21 or any(found.get(k) != v * 1048576 for k, v in SIZES.items()):
        raise ValueError(f"{name} 二進位 GPT 分區數 ({len(found)}) 或容量與 V05 不符")

    # 檢查 LBA 0x40 (offset 32768) Rockchip IDB/SPL (RK3566 NEWIDB 為 RKNS)
    idb_off = 0x40 * 512
    f.seek(idb_off)
    idb_head = f.read(64)
    if not idb_head.startswith(b'RKNS'):
        raise ValueError(f"{name} LBA 0x40 未見 RKNS IDB/SPL 魔數 (實際 {idb_head[:4].hex()})")
    _check_payload_diversity(f, idb_off + 2048, 65536, f"{name} IDB/SPL 區段")

    return dict(kind='gpt_and_idbloader', gpt_partitions=len(found), idb_magic='RKNS')


def inspect(path, partition_name: str = None) -> dict:
    """檢驗單一分區映像或 LBA 區段並回傳解析摘要；驗證失敗時拋出 ValueError。"""
    path = Path(path)
    all_sizes = {**SIZES, **RAW_REGIONS}
    stem = partition_name if partition_name is not None else path.stem
    if stem not in all_sizes:
        raise ValueError(f"未知的分區名稱: {path.name}")
    size = all_sizes[stem] * 1048576
    if path.stat().st_size != size:
        raise ValueError(f"{path.name} 大小不符 (實際 {path.stat().st_size}，預期 {size})")

    with path.open('rb') as f:
        _check_not_masked(f, size, path.name)
        if stem == 'lba0_8191':
            info = _check_lba0_8191(f, size, path.name)
        elif stem in ('boot_a', 'boot_b'):
            info = _check_boot(f, size, path.name)
        elif stem in ('vbmeta_a', 'vbmeta_b'):
            info = _check_vbmeta(f, size, path.name)
        elif stem in ('dtbo_a', 'dtbo_b'):
            info = _check_dtbo(f, size, path.name)
        elif stem in ('uboot_a', 'uboot_b'):
            info = _check_fdt_or_rk(f, size, path.name, _UBOOT_MAGICS, allow_all_zero=False)
        elif stem in ('trust_a', 'trust_b'):
            info = _check_fdt_or_rk(f, size, path.name, _TRUST_MAGICS, allow_all_zero=True)
        elif stem == 'waveform':
            info = _check_waveform(f, size, path.name)
        else:
            info = _check_generic_nonzero_constant(f, size, path.name)
    info['name'] = path.name
    info['size'] = size
    return info


def check(path) -> None:
    """維持與備份腳本相容的介面，驗證失敗時拋出 ValueError。"""
    inspect(path)


if __name__ == '__main__':
    target_dir = Path(sys.argv[1])
    for name in list(RAW_REGIONS) + list(SIZES):
        p = target_dir / (name + '.img')
        if name in RAW_REGIONS and not p.exists():
            continue
        info = inspect(p)
        print(f"OK {info['name']}: {info['kind']}")
