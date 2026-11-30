"""Project cache validation without Qt or external media tools."""

import base64
import json
import os
import struct
import zlib
from dataclasses import replace
from fractions import Fraction
from threading import Event

import pytest

from majesticsub.frame_cache import CachedFrameIndex, file_stamp, fingerprint
from majesticsub.media import parse_metadata
from majesticsub.project import Project, load_project, save_project


def test_episode_index_project_size(tmp_path):
    path = tmp_path / "episode.msub"
    pts = tuple(round(n * Fraction(1001, 24)) for n in range(35_000))
    cache = CachedFrameIndex("a" * 64, 0, Fraction(1, 1000), Fraction(0), pts)
    project = Project("Translation", video_path="episode.mkv", ass_path="episode.ass", frame_index=cache)
    save_project(path, project)
    assert load_project(path) == project
    assert path.stat().st_size < 130_000


@pytest.mark.parametrize("changes", [
    {"state": "partial"}, {"version": 99}, {"count": 0}, {"count": 1_000_001},
    {"count": True}, {"stream": -1}, {"time_base": [1, 0]}, {"origin": [2**64, 1]},
    {"pts": "invalid!"}, {"sha256": "0" * 64}, {"video_sha256": "z" * 64},
])
def test_corrupt_index_does_not_hide_valid_project(tmp_path, changes):
    path = tmp_path / "corrupt index.msub"
    cache = CachedFrameIndex("a" * 64, 0, Fraction(1, 1000), Fraction(0), (0, 42, 83))
    project = Project("Translation", video_path="episode.mkv", ass_path="episode.ass", frame_index=cache)
    save_project(path, project)
    data = json.loads(path.read_bytes())
    data["frame_index"].update(changes)
    path.write_text(json.dumps(data), encoding="utf-8")
    assert load_project(path) == replace(project, frame_index=None)


@pytest.mark.parametrize("ticks", [(0, 0, 1), (0, 2, 1), (-(2**63), 0, 1), tuple(range(30_000))])
def test_malformed_tick_stream_with_matching_checksum_is_rejected(ticks):
    cache = CachedFrameIndex("a" * 64, 0, Fraction(1, 1000), Fraction(0), (0, 1, 2))
    raw = struct.pack(f">{len(ticks)}q", *ticks)
    data = cache.to_json()
    data["pts"] = base64.b64encode(zlib.compress(raw)).decode()
    data["sha256"] = cache._checksum(cache._header(), cache.video_sha256, raw)
    assert CachedFrameIndex.from_json(data) is None


def test_schema_three_media_and_text_upgrade(tmp_path):
    path = tmp_path / "legacy.msub"
    path.write_text(json.dumps({
        "schema_version": 3, "translated_text": "Translation", "screenshot": None,
        "video_path": "episode.mp4", "ass_path": "episode.ass",
    }), encoding="utf-8")
    project = load_project(path)
    assert project == Project("Translation", video_path="episode.mp4", ass_path="episode.ass")
    save_project(path, project)
    assert json.loads(path.read_bytes())["schema_version"] == 4


def test_fingerprint_reads_changed_content_with_same_size_and_mtime(tmp_path):
    path = tmp_path / "video.mp4"
    path.write_bytes(b"original")
    stamp = path.stat()
    original = fingerprint(path, file_stamp(stamp), Event())
    path.write_bytes(b"replaced")
    os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    current = path.stat()
    assert file_stamp(stamp) == file_stamp(current)
    new_digest = fingerprint(path, file_stamp(current), Event())
    assert original and new_digest and new_digest != original


def test_restore_requires_matching_stream_and_timeline():
    info = parse_metadata({
        "streams": [{"index": 0, "codec_type": "video", "width": 160, "height": 90, "time_base": "1/1000"}],
        "format": {"start_time": "-0.16", "duration": "2"},
    })
    cache = CachedFrameIndex("a" * 64, 0, Fraction(1, 1000), Fraction(-4, 25), (-160, -60, 40))
    restored = cache.restore(info, cache.video_sha256, -.16)
    assert restored.complete and restored.time(1) == Fraction(-3, 50)
    for altered in (
        replace(info, video_index=1), replace(info, time_base=Fraction(1, 60)), replace(info, start=Fraction(0)),
    ):
        assert cache.restore(altered, cache.video_sha256, -.16) is None
    assert cache.restore(info, "b" * 64, -.16) is None
    assert cache.restore(info, cache.video_sha256, -.06) is None
    assert replace(cache, pts=(-160, 5000)).restore(info, cache.video_sha256, -.16) is None
