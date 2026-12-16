"""Versioned lossless JSON-text envelope, currently used only by storage research.

No production writer or reader is switched by importing this module. Legacy
TEXT passes through; a BLOB must explicitly identify this format and version.
"""
from __future__ import annotations

import hashlib
import json
import struct
from typing import Any
import zlib


MAGIC = b"ATJ\x01"
VERSION = 1
MAX_RAW_BYTES = 16 * 1024 * 1024
_HEADER = struct.Struct(">4sI32s")


class JsonStorageCodecError(RuntimeError):
    """Storage failure; must escape legacy JSON fallbacks catching ValueError."""


def pack_json_text(text: str) -> bytes:
    if not isinstance(text, str):
        raise TypeError("JSON storage codec requires text")
    raw = text.encode("utf-8")
    if len(raw) > MAX_RAW_BYTES:
        raise JsonStorageCodecError("Decoded JSON exceeds the codec size limit")
    return _HEADER.pack(MAGIC, len(raw), hashlib.sha256(raw).digest()) + zlib.compress(raw, level=6)


def unpack_json_text(value: str | bytes | bytearray | memoryview) -> str:
    if isinstance(value, str):
        return value
    if not isinstance(value, (bytes, bytearray, memoryview)):
        raise TypeError("JSON storage codec requires TEXT or a versioned BLOB")
    blob = bytes(value)
    if len(blob) < _HEADER.size:
        raise JsonStorageCodecError("Truncated JSON envelope")
    magic, length, checksum = _HEADER.unpack_from(blob)
    if magic[:3] != MAGIC[:3]:
        raise JsonStorageCodecError("Unsupported JSON envelope format")
    if magic != MAGIC:
        raise JsonStorageCodecError("Unsupported JSON envelope version")
    if length > MAX_RAW_BYTES:
        raise JsonStorageCodecError("Decoded JSON exceeds the codec size limit")
    decoder = zlib.decompressobj()
    try:
        # One extra byte detects a false size declaration without expanding an
        # unbounded stream. Do not flush or process an unconsumed tail on error.
        raw = decoder.decompress(blob[_HEADER.size:], max_length=length + 1)
    except zlib.error:
        raise JsonStorageCodecError("Invalid compressed JSON stream") from None
    if len(raw) != length or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
        raise JsonStorageCodecError("JSON envelope size or stream boundary mismatch")
    if hashlib.sha256(raw).digest() != checksum:
        raise JsonStorageCodecError("JSON envelope checksum mismatch")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise JsonStorageCodecError("JSON envelope is not valid UTF-8") from None


def load_json_payload(value: Any) -> Any:
    # Match the legacy empty-TEXT/NULL convention. Even an empty BLOB is an
    # invalid envelope, not an instruction to erase history by returning {}.
    if value is None or value == "":
        return {}
    text = unpack_json_text(value)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        if isinstance(value, str):
            raise
        raise JsonStorageCodecError("Invalid JSON inside the storage envelope") from None
