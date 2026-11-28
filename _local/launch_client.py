# -*- coding: utf-8 -*-
"""Chay Wof_x64.exe truc tiep voi dung command line ma launcher truyen.

Launcher (ANSI) truyen chuoi GBK -> phai dung CreateProcessA voi bytes GBK
de client nhan dung tham so nhu khi launcher chay.

Chay: python launch_client.py
"""
import ctypes
import sys
from ctypes import wintypes

ROOT = r"D:\WOF"
EXE = ROOT + r"\Wof_x64.exe"

# Thu tu lay tu probe.log (2026-11-28):
#   exe MJSG <serverId> <ip> <port> <gameTitle> <blockTitle> <token> <username>
ARGS = [
    '"' + EXE + '"',
    "MJSG",
    "1",
    "127.0.0.1",
    "7753",
    "名将三国",
    "浴火重生",
    "dev-token",
    "admin",
]
CMDLINE = " ".join(ARGS).encode("gbk", errors="replace")

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


class STARTUPINFOA(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("lpReserved", wintypes.LPSTR),
        ("lpDesktop", wintypes.LPSTR),
        ("lpTitle", wintypes.LPSTR),
        ("dwX", wintypes.DWORD),
        ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD),
        ("dwYSize", wintypes.DWORD),
        ("dwXCountChars", wintypes.DWORD),
        ("dwYCountChars", wintypes.DWORD),
        ("dwFillAttribute", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD),
        ("cbReserved2", wintypes.WORD),
        ("lpReserved2", ctypes.POINTER(ctypes.c_byte)),
        ("hStdInput", wintypes.HANDLE),
        ("hStdOutput", wintypes.HANDLE),
        ("hStdError", wintypes.HANDLE),
    ]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("hProcess", wintypes.HANDLE),
        ("hThread", wintypes.HANDLE),
        ("dwProcessId", wintypes.DWORD),
        ("dwThreadId", wintypes.DWORD),
    ]


def main() -> int:
    si = STARTUPINFOA()
    si.cb = ctypes.sizeof(si)
    pi = PROCESS_INFORMATION()
    ok = kernel32.CreateProcessA(
        EXE.encode("gbk"),
        CMDLINE,
        None,
        None,
        False,
        0,
        None,
        ROOT.encode("gbk"),
        ctypes.byref(si),
        ctypes.byref(pi),
    )
    if not ok:
        err = ctypes.get_last_error()
        print(f"CreateProcessA failed: {err}")
        return 1
    print(f"started pid={pi.dwProcessId}")
    print(f"cmdline={CMDLINE.decode('gbk')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
