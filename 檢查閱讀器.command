#!/opt/homebrew/bin/python3
import ctypes as c
import sys

def report(count, matches, errors):
    print(f"libusb 偵測到 {count} 個 USB 裝置，符合 momoBOOK 文件傳輸模式的有 {matches} 個，讀取失敗 {errors} 個。")
    if matches == 1:
        print("已辨識閱讀器。尚未測試分區讀取。")
        return 0
    print("尚未確認單一閱讀器，請保持目前連線。")
    return 1

def main():
    u = c.CDLL('/opt/homebrew/opt/libusb/lib/libusb-1.0.dylib')
    u.libusb_get_device_list.restype = c.c_ssize_t
    devices = c.POINTER(c.c_void_p)()
    rc = u.libusb_init(None)
    if rc:
        sys.exit(f"libusb 初始化失敗 {rc}")
    try:
        n = u.libusb_get_device_list(None, c.byref(devices))
        if n < 0:
            sys.exit(f"列舉失敗 {n}")
        try:
            matches = errors = 0
            for i in range(n):
                d = (c.c_uint16 * 9)()
                if u.libusb_get_device_descriptor(c.c_void_p(devices[i]), c.byref(d)):
                    errors += 1
                elif (d[4], d[5]) == (8711, 23):
                    matches += 1
            return report(n, matches, errors)
        finally:
            u.libusb_free_device_list(devices, 1)
    finally:
        u.libusb_exit(None)

if __name__ == '__main__':
    sys.exit(main())
