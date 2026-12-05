"""Windows Data Protection API wrapper for user-bound profile encryption."""

from __future__ import annotations

import base64
import ctypes
from ctypes import wintypes


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]


def _blob(data: bytes) -> tuple[_DataBlob, ctypes.Array[ctypes.c_char]]:
    buffer = ctypes.create_string_buffer(data)
    blob = _DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    return blob, buffer


def protect(data: bytes) -> str:
    """Encrypt bytes so only the current Windows user can decrypt them."""
    if not data:
        raise ValueError("Cannot protect empty data.")
    if not hasattr(ctypes, "windll"):
        raise OSError("Windows DPAPI is required for applicant profile encryption.")
    source, _source_buffer = _blob(data)
    encrypted = _DataBlob()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DataBlob),
        wintypes.LPCWSTR,
        ctypes.POINTER(_DataBlob),
        wintypes.LPVOID,
        wintypes.LPVOID,
        wintypes.DWORD,
        ctypes.POINTER(_DataBlob),
    ]
    crypt32.CryptProtectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [wintypes.HLOCAL]
    kernel32.LocalFree.restype = wintypes.HLOCAL
    if not crypt32.CryptProtectData(
        ctypes.byref(source),
        "Housing Hunter applicant profile",
        None,
        None,
        None,
        0,
        ctypes.byref(encrypted),
    ):
        raise ctypes.WinError()
    try:
        value = ctypes.string_at(encrypted.pbData, encrypted.cbData)
        return "dpapi:" + base64.b64encode(value).decode("ascii")
    finally:
        kernel32.LocalFree(encrypted.pbData)


def unprotect(value: str) -> bytes:
    """Decrypt a DPAPI value for the current Windows user."""
    if not value.startswith("dpapi:") or not hasattr(ctypes, "windll"):
        raise ValueError("Value is not a decryptable Windows DPAPI profile.")
    try:
        raw = base64.b64decode(value[6:], validate=True)
    except ValueError as exc:
        raise ValueError("Encrypted profile is invalid.") from exc
    source, _source_buffer = _blob(raw)
    decrypted = _DataBlob()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DataBlob),
        ctypes.POINTER(wintypes.LPWSTR),
        ctypes.POINTER(_DataBlob),
        wintypes.LPVOID,
        wintypes.LPVOID,
        wintypes.DWORD,
        ctypes.POINTER(_DataBlob),
    ]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [wintypes.HLOCAL]
    kernel32.LocalFree.restype = wintypes.HLOCAL
    if not crypt32.CryptUnprotectData(
        ctypes.byref(source), None, None, None, None, 0, ctypes.byref(decrypted)
    ):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(decrypted.pbData, decrypted.cbData)
    finally:
        kernel32.LocalFree(decrypted.pbData)
