# SPDX-License-Identifier: Apache-2.0
"""Data-only frontmatter validator. Invoked by absolute filename with python -I -B."""
import ctypes
import json
import os
import re
import sys
from ctypes import wintypes
import yaml


def restrict_process():
    """Bound this Windows worker's virtual memory and prevent child processes."""
    class Basic(ctypes.Structure):
        _fields_=[("ProcessTime",ctypes.c_int64),("JobTime",ctypes.c_int64),("LimitFlags",wintypes.DWORD),
                  ("MinWorkingSet",ctypes.c_size_t),("MaxWorkingSet",ctypes.c_size_t),
                  ("ActiveProcessLimit",wintypes.DWORD),("Affinity",ctypes.c_size_t),
                  ("PriorityClass",wintypes.DWORD),("SchedulingClass",wintypes.DWORD)]
    class Extended(ctypes.Structure):
        _fields_=[("Basic",Basic),("IoCounters",ctypes.c_uint64*6),("ProcessMemoryLimit",ctypes.c_size_t),
                  ("JobMemoryLimit",ctypes.c_size_t),("PeakProcessMemory",ctypes.c_size_t),("PeakJobMemory",ctypes.c_size_t)]
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.CreateJobObjectW.argtypes=[ctypes.c_void_p,wintypes.LPCWSTR]
    kernel.CreateJobObjectW.restype=wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes=[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes=[wintypes.HANDLE,wintypes.HANDLE]
    kernel.GetCurrentProcess.restype=wintypes.HANDLE
    job=kernel.CreateJobObjectW(None,None)
    limits=Extended()
    limits.Basic.LimitFlags=0x00000008|0x00000100
    limits.Basic.ActiveProcessLimit=1
    limits.ProcessMemoryLimit=128*1024*1024
    if not job or not kernel.SetInformationJobObject(job,9,ctypes.byref(limits),ctypes.sizeof(limits)):
        raise OSError("無法設定 Windows Job Object")
    if not kernel.AssignProcessToJobObject(job,kernel.GetCurrentProcess()):
        raise OSError("無法隔離技能驗證程序")


def deny_io(event,args):
    if event=="open" or event.startswith(("socket.","subprocess.","os.","ctypes.","winreg.")):
        raise PermissionError("驗證階段禁止檔案、網路與程序操作")


def validate(text):
    match=re.match(r"^---\r?\n(.{1,8192}?)\r?\n---(?:\r?\n|$)",text,re.S)
    if not match:
        raise ValueError("缺少有效的 YAML frontmatter")
    header=match[1]
    for token in yaml.scan(header):
        if isinstance(token,(yaml.tokens.AliasToken,yaml.tokens.AnchorToken,yaml.tokens.TagToken)):
            raise ValueError("不支援 YAML 錨點或自訂標籤")
    meta=yaml.safe_load(header)
    if not isinstance(meta,dict) or not isinstance(meta.get("name"),str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*",meta["name"]):
        raise ValueError("技能名稱無效")
    if len(meta["name"])>64 or not isinstance(meta.get("description"),str) or not 1<=len(meta["description"].strip())<=1024:
        raise ValueError("技能描述或名稱不符合規格")
    return {"name":meta["name"],"description":meta["description"],"allowed-tools":bool(meta.get("allowed-tools"))}


if __name__=="__main__":
    try:
        restrict_process()
        sys.addaudithook(deny_io)
        raw=sys.stdin.buffer.read(100001)
        if len(raw)>100000:
            raise ValueError("技能文件過大")
        response={"metadata":validate(raw.decode("utf8"))}
    except Exception as exc:
        response={"error":type(exc).__name__+" · "+str(exc)[:240]}
    sys.stdout.buffer.write(json.dumps(response).encode("ascii"))

