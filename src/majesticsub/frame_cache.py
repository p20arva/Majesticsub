"""Bounded, non-executable storage and content validation for decoded frame indexes."""

import base64
import hashlib
import os
import re
import struct
import zlib
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from threading import Event

from .media import MAX_FRAMES, FrameIndex, MediaInfo

FORMAT_VERSION = 1
TICK = struct.Struct(">q")
MAX_INDEX_BYTES = (MAX_FRAMES * TICK.size) + 65536
MAX_INT = (1 << 63) - 1


def file_stamp(stat: os.stat_result) -> tuple[int, ...]:
    # On Windows stat() and fstat() can report different ctime values for the same file.
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def fingerprint(path: Path, stamp: tuple[int, ...], cancelled: Event) -> str | None:
    """Read every byte, rejecting files that changed during the read."""
    digest = hashlib.sha256()
    with path.open("rb") as source:
        if file_stamp(os.fstat(source.fileno())) != stamp:
            return None
        while not cancelled.is_set():
            chunk = source.read(1024 * 1024)
            if not chunk:
                if file_stamp(os.fstat(source.fileno())) == file_stamp(path.stat()) == stamp:
                    return digest.hexdigest()
                return None
            digest.update(chunk)
    return None


@dataclass(frozen=True)
class CachedFrameIndex:
    video_sha256: str
    stream: int
    time_base: Fraction
    origin: Fraction
    pts: tuple[int, ...]

    def _header(self) -> tuple[int, ...]:
        return (FORMAT_VERSION, self.stream, self.time_base.numerator, self.time_base.denominator,
                self.origin.numerator, self.origin.denominator, len(self.pts))

    @staticmethod
    def _checksum(header, video_sha256, raw) -> str:
        digest = hashlib.sha256(struct.pack(">7q", *header) + bytes.fromhex(video_sha256))
        digest.update(raw)
        return digest.hexdigest()

    def to_json(self) -> dict:
        header = self._header()
        raw = bytearray(len(self.pts) * TICK.size)
        for offset, value in enumerate(self.pts):
            TICK.pack_into(raw, offset * TICK.size, value)
        return {
            "version": FORMAT_VERSION, "state": "complete", "video_sha256": self.video_sha256,
            "stream": self.stream, "time_base": list(header[2:4]), "origin": list(header[4:6]),
            "count": len(self.pts), "pts": base64.b64encode(zlib.compress(raw)).decode("ascii"),
            "sha256": self._checksum(header, self.video_sha256, raw),
        }

    @classmethod
    def from_json(cls, data: object) -> "CachedFrameIndex | None":
        if not isinstance(data, dict) or set(data) != {
            "version", "state", "video_sha256", "stream", "time_base", "origin", "count", "pts", "sha256",
        }:
            return None
        version, count, stream = data["version"], data["count"], data["stream"]
        if (type(version) is not int or version != FORMAT_VERSION or data["state"] != "complete"
                or type(count) is not int or not 1 <= count <= MAX_FRAMES
                or type(stream) is not int or not 0 <= stream < 2**31):
            return None
        pairs = data["time_base"], data["origin"]
        if any(not isinstance(pair, list) or len(pair) != 2
               or any(type(n) is not int or not -MAX_INT <= n <= MAX_INT for n in pair)
               or pair[1] <= 0 for pair in pairs) or pairs[0][0] <= 0:
            return None
        video_sha, checksum, encoded = data["video_sha256"], data["sha256"], data["pts"]
        if any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value)
               for value in (video_sha, checksum)):
            return None
        if not isinstance(encoded, str) or len(encoded) > 4 * ((MAX_INDEX_BYTES + 2) // 3):
            return None
        decoder = zlib.decompressobj()
        size = count * TICK.size
        try:
            raw = decoder.decompress(base64.b64decode(encoded, validate=True), size + 1)
        except (ValueError, zlib.error):
            return None
        if len(raw) != size or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
            return None
        if checksum != cls._checksum((version, stream, *pairs[0], *pairs[1], count), video_sha, raw):
            return None
        pts = tuple(value for value, in TICK.iter_unpack(raw))
        if pts[0] == -(2**63) or any(pts[i - 1] >= pts[i] for i in range(1, count)):
            return None
        return cls(video_sha, stream, Fraction(*pairs[0]), Fraction(*pairs[1]), pts)

    def restore(self, info: MediaInfo, digest: str, first_raw: float | None) -> FrameIndex | None:
        if (self.video_sha256, self.stream, self.time_base, self.origin) != (
            digest, info.video_index, info.time_base, info.start,
        ):
            return None
        index = FrameIndex(self.time_base)
        index.pts = list(self.pts)
        if index.match(first_raw) != 0:
            return None
        if info.duration and index.time(len(index.pts) - 1) > (
            max(self.origin, index.time(0)) + info.duration + max(1, self.time_base)
        ):
            return None
        index.complete = True
        return index
