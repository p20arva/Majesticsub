"""Local dependency discovery, media metadata, and presentation timestamps."""

import os
import re
from bisect import bisect_left
from dataclasses import dataclass
from fractions import Fraction
from math import isfinite
from pathlib import Path

VIDEO_SUFFIXES = {".mkv", ".mp4"}
PROBE_INPUT = [
    "-v", "error", "-protocol_whitelist", "file",
    "-format_whitelist", "matroska,webm,mov,mp4,m4a,3gp,3g2,mj2",
]
METADATA_FIELDS = (
    "format=format_name,start_time,duration:"
    "stream=index,codec_type,codec_name,width,height,display_aspect_ratio,r_frame_rate,"
    "avg_frame_rate,time_base,start_pts,channels,sample_rate:"
    "stream_disposition=attached_pic:stream_tags=language"
)
MAX_FRAMES = 1_000_000


class MediaError(ValueError):
    """A media path, dependency, or timestamp cannot be used."""


def _ratio(value) -> Fraction | None:
    try:
        return Fraction(str(value).replace(":", "/"))
    except (ValueError, ZeroDivisionError):
        return None


def local_file(path: Path, suffixes: set[str]) -> Path:
    def is_local(candidate: Path) -> bool:
        if not candidate.is_absolute() or str(candidate).startswith(("\\", "//")):
            return False
        if os.name == "nt":
            from ctypes import windll

            return windll.kernel32.GetDriveTypeW(str(candidate.anchor)) != 4
        return True

    if not is_local(path) or path.suffix.lower() not in suffixes:
        raise MediaError(f"Select a local file with extension {', '.join(sorted(suffixes))}.")
    resolved = path.resolve(strict=True)
    if not is_local(resolved) or not resolved.is_file():
        raise MediaError("The selected path must resolve to a local file.")
    return resolved


def local_ass(path: Path) -> Path:
    source = local_file(path, {".ass"})
    if source.stat().st_size > 16 * 1024 * 1024:
        raise MediaError("ASS preview accepts files up to 16 MiB.")
    with source.open("rb") as stream:
        prefix = stream.read(65536)
    encoding = "utf-16" if prefix.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8"
    if "[script info]" not in prefix.decode(encoding, errors="replace").casefold():
        raise MediaError("The file has no ASS Script Info header.")
    return source


@dataclass(frozen=True)
class Dependencies:
    libmpv: Path
    ffprobe: Path

    @classmethod
    def discover(cls, libmpv: str = "", ffprobe: str = "") -> "Dependencies":
        library = libmpv or os.environ.get("MAJESTICSUB_LIBMPV", "")
        probe = ffprobe or os.environ.get("MAJESTICSUB_FFPROBE", "")
        if not probe:
            filename = "ffprobe.exe" if os.name == "nt" else "ffprobe"
            for entry in os.get_exec_path():
                directory = Path(entry.strip('"'))
                candidate = directory / filename
                if directory.is_absolute() and candidate.is_file():
                    probe = str(candidate)
                    break
        if not library or not probe:
            raise MediaError("Configure a local libmpv DLL and FFprobe in Tools → Settings. See docs/MEDIA_ENGINE.md.")
        try:
            return cls(local_file(Path(library), {".dll"}), local_file(Path(probe), {".exe"}))
        except (OSError, MediaError) as error:
            raise MediaError(f"Check the local libmpv and FFprobe paths in Tools → Settings. {error}") from error


@dataclass(frozen=True)
class MediaInfo:
    container: str
    video_index: int
    codec: str
    width: int
    height: int
    display_aspect: Fraction | None
    nominal_rate: Fraction | None
    average_rate: Fraction | None
    time_base: Fraction | None
    start: Fraction
    duration: Fraction | None
    audio: tuple[str, ...]
    video: tuple[str, ...]
    probe_version: str


def parse_metadata(data: dict) -> MediaInfo:
    streams = data.get("streams", [])
    video = [
        stream for stream in streams
        if stream.get("codec_type") == "video" and not stream.get("disposition", {}).get("attached_pic")
    ]
    if not video:
        raise MediaError("The file contains no playable video stream.")
    primary = video[0]
    width, height = int(primary.get("width") or 0), int(primary.get("height") or 0)
    if not (0 < width <= 8192 and 0 < height <= 8192):
        raise MediaError("The video dimensions are missing or exceed 8192 pixels per side.")
    time_base = _ratio(primary.get("time_base"))
    if time_base is not None and time_base <= 0:
        time_base = None
    container = data.get("format", {})
    origin = _ratio(container.get("start_time"))
    if origin is None:
        origin = (_ratio(primary.get("start_pts")) or Fraction(0)) * (time_base or 1)
    duration = _ratio(container.get("duration"))
    audio = tuple(
        f"#{s['index']} {s.get('codec_name', 'unknown')} · {s.get('channels', '?')} ch"
        f" · {s.get('sample_rate', '?')} Hz · {s.get('tags', {}).get('language', 'und')}"
        for s in streams if s.get("codec_type") == "audio"
    )
    aspect = _ratio(primary.get("display_aspect_ratio"))
    return MediaInfo(
        container.get("format_name", "unknown"), int(primary["index"]), primary.get("codec_name", "unknown"),
        width, height, aspect if aspect and aspect > 0 else None,
        _ratio(primary.get("r_frame_rate")) or None, _ratio(primary.get("avg_frame_rate")) or None,
        time_base, origin, duration if duration and duration > 0 else None, audio,
        tuple(f"#{s['index']} {s.get('codec_name', 'unknown')} · {s.get('width', '?')} × {s.get('height', '?')}" for s in video),
        data.get("program_version", {}).get("version", "unknown"),
    )


class FrameIndex:
    """Decode-order independent index in presentation order and source ticks."""

    def __init__(self, time_base: Fraction | None) -> None:
        self.time_base = time_base
        self.pts: list[int] = []
        self.complete = False
        self.problem = "" if time_base else "Video time base is unavailable."

    def append(self, line: bytes) -> None:
        if self.problem or not (line == b"frame" or line.startswith(b"frame|")):
            return
        fields = dict(item.split(b"=", 1) for item in line.split(b"|")[1:] if b"=" in item)
        try:
            pts = int(fields[b"pts"])
        except (KeyError, ValueError):
            self.problem = "A decoded frame has no source presentation timestamp."
            return
        if not -(2**63) < pts < 2**63:
            self.problem = "A decoded presentation timestamp is outside the signed 64-bit range."
        elif self.pts and pts <= self.pts[-1]:
            self.problem = "Duplicate or decreasing video presentation timestamps."
        elif len(self.pts) >= MAX_FRAMES:
            self.problem = "The frame index reached its one-million-frame limit."
        else:
            self.pts.append(pts)

    def time(self, frame: int) -> Fraction:
        return self.pts[frame] * self.time_base

    def match(self, raw_time: float | None) -> int | None:
        if self.problem or raw_time is None or not isfinite(raw_time) or not self.pts:
            return None
        stamp = Fraction(raw_time)
        tick = round(stamp / self.time_base)
        index = bisect_left(self.pts, tick)
        if index < len(self.pts) and self.pts[index] == tick:
            tolerance = min(self.time_base / 2, Fraction(1, 4000))
            if abs(self.time(index) - stamp) <= tolerance:
                return index
        return None

    def at_or_after(self, raw_time: Fraction) -> int | None:
        if self.problem or not self.pts:
            return None
        candidate = bisect_left(self.pts, raw_time / self.time_base)
        if candidate < len(self.pts):
            return candidate
        return len(self.pts) - 1 if self.complete else None


def parse_timestamp(text: str) -> Fraction:
    if not re.fullmatch(r"(?:[0-9]{1,9}:){0,2}[0-9]{1,9}(?:\.[0-9]{1,9})?", text.strip()):
        raise MediaError("Enter seconds or a time such as 01:23.456.")
    pieces = text.strip().split(":")
    seconds = Fraction(pieces.pop())
    if pieces and (seconds >= 60 or (len(pieces) > 1 and int(pieces[-1]) >= 60)):
        raise MediaError("Minutes and seconds after a colon must be below 60.")
    for power, piece in enumerate(reversed(pieces), 1):
        seconds += int(piece) * 60 ** power
    return seconds


def format_timestamp(seconds: float | Fraction) -> str:
    total_ms = max(0, round(seconds * 1000))
    minutes, millis = divmod(total_ms, 60_000)
    return f"{minutes // 60:02}:{minutes % 60:02}:{millis // 1000:02}.{millis % 1000:03}"
