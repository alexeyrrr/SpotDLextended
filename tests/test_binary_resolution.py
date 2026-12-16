"""Tests for frozen/local binary resolution (sockseek and ffmpeg)."""
import sys

from spotdlextended.downloader import Downloader


def test_frozen_binary_resolution_windows_and_posix(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)

    # Windows frozen mode looks for .exe in _MEIPASS
    monkeypatch.setattr("spotdlextended.downloader.os.name", "nt")
    sockseek_exe = tmp_path / "sockseek.exe"
    ffmpeg_exe = tmp_path / "ffmpeg.exe"
    sockseek_exe.write_bytes(b"")
    ffmpeg_exe.write_bytes(b"")
    assert Downloader.get_sockseek_path() == str(sockseek_exe)
    assert Downloader.get_ffmpeg_path() == str(ffmpeg_exe)

    # POSIX frozen mode looks for extensionless binaries in _MEIPASS
    monkeypatch.setattr("spotdlextended.downloader.os.name", "posix")
    sockseek_bin = tmp_path / "sockseek"
    ffmpeg_bin = tmp_path / "ffmpeg"
    sockseek_bin.write_bytes(b"")
    ffmpeg_bin.write_bytes(b"")
    assert Downloader.get_sockseek_path() == str(sockseek_bin)
    assert Downloader.get_ffmpeg_path() == str(ffmpeg_bin)


def test_unfrozen_ffmpeg_fallback(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert Downloader.get_ffmpeg_path() == "ffmpeg"
