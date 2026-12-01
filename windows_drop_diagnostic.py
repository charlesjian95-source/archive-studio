"""Send a native Windows file drop to a hidden window in the current process."""
import ctypes
from ctypes import wintypes
from pathlib import Path
import struct


def post_file_drop(hwnd, paths):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel.GlobalLock.restype = ctypes.c_void_p
    kernel.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel.GlobalUnlock.restype = wintypes.BOOL
    kernel.GlobalFree.argtypes = [wintypes.HGLOBAL]
    kernel.GlobalFree.restype = wintypes.HGLOBAL
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user.PostMessageW.restype = wintypes.BOOL

    # DROPFILES points to a double-null-terminated list of UTF-16 paths.
    header = struct.Struct("<IiiII")
    names = "\0".join(str(Path(path).absolute()) for path in paths)
    data = header.pack(header.size, 0, 0, False, True) + (names + "\0\0").encode("utf-16-le")
    handle = kernel.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    buffer = kernel.GlobalLock(handle)
    if not buffer:
        error = ctypes.get_last_error()
        kernel.GlobalFree(handle)
        raise ctypes.WinError(error)
    ctypes.memmove(buffer, data, len(data))
    kernel.GlobalUnlock(handle)
    if not user.PostMessageW(hwnd, 0x0233, handle, 0):  # WM_DROPFILES
        error = ctypes.get_last_error()
        kernel.GlobalFree(handle)
        raise ctypes.WinError(error)
    # After a successful post, WindowsDrop releases the handle via DragFinish.
