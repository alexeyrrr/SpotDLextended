"""Tests for cross-platform path translation, first-run onboarding, and settings menu."""
import json
import ntpath
import posixpath

from spotdlextended import settings as settings_mod


def test_translate_path_windows(monkeypatch):
    monkeypatch.setattr(settings_mod.os, "name", "nt")
    monkeypatch.setattr(settings_mod.os, "path", ntpath)
    monkeypatch.setenv("USERPROFILE", r"C:\Users\Alexey")
    monkeypatch.setattr(ntpath, "expanduser", lambda p: p.replace("~", r"C:\Users\Alexey"))

    assert settings_mod.translate_path_to_os("%USERPROFILE%/Music/") == r"C:\Users\Alexey\Music"
    assert settings_mod.translate_path_to_os("~/Music/") == r"C:\Users\Alexey\Music"
    assert settings_mod.translate_path_to_os("B:/Music") == r"B:\Music"
    assert settings_mod.translate_path_to_os("/mnt/b/Music") == r"B:\Music"
    assert settings_mod.translate_path_to_os("/mnt/c") == "C:\\"


def test_translate_path_wsl(monkeypatch):
    monkeypatch.setattr(settings_mod.os, "name", "posix")
    monkeypatch.setattr(settings_mod.os, "path", posixpath)
    monkeypatch.setattr(posixpath, "expanduser", lambda p: p.replace("~", "/home/alexey"))
    monkeypatch.setattr(posixpath, "exists", lambda p: p == "/mnt/b")

    assert settings_mod.translate_path_to_os("B:/Music") == "/mnt/b/Music"
    assert settings_mod.translate_path_to_os(r"B:\Music") == "/mnt/b/Music"
    assert settings_mod.translate_path_to_os("/mnt/b/Music/") == "/mnt/b/Music"
    assert settings_mod.translate_path_to_os("%USERPROFILE%/Music/") == "/home/alexey/Music"


def test_first_run_onboarding_and_settings_menu(monkeypatch, tmp_path):
    settings_file = tmp_path / "settings.json"
    sockseek_conf = tmp_path / "sockseek.conf"
    monkeypatch.setattr(settings_mod, "SETTINGS_DIR", tmp_path)
    monkeypatch.setattr(settings_mod, "SETTINGS_FILE", settings_file)
    monkeypatch.setattr(settings_mod, "_all_sockseek_config_files", lambda: [sockseek_conf])
    monkeypatch.setattr(settings_mod, "_get_sockseek_config_dir", lambda: tmp_path)

    # Onboarding: enter custom dir, keep extended=True (empty -> Y), set creds
    answers = iter(["B:/Music", "", "myuser", "mypass"])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(answers))

    cfg = settings_mod.get_settings()
    assert cfg["download_dir"] == "B:/Music"
    assert cfg["get_extended_mixes"] is True
    assert cfg["full_overwrite"] is False
    assert cfg["playlist_only"] is False
    assert settings_file.exists()
    assert "username = myuser" in sockseek_conf.read_text(encoding="utf-8")
    assert "concurrent-jobs = 5" in sockseek_conf.read_text(encoding="utf-8")

    # Settings menu: toggle options 2, 3, 4; set mapping 5; update creds 6; exit 0
    menu_inputs = iter([
        "2",
        "3",
        "4",
        "5", "/mnt/b/ -> B:/",
        "6", "newuser", "newpass",
        "0",
    ])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(menu_inputs))
    updated = settings_mod.edit_settings_menu(cfg)

    saved = json.loads(settings_file.read_text(encoding="utf-8"))
    assert updated["get_extended_mixes"] is False
    assert saved["full_overwrite"] is True
    assert saved["playlist_only"] is True
    assert saved["rekordbox_path_mapping"] == {"/mnt/b/": "B:/"}
    conf_text = sockseek_conf.read_text(encoding="utf-8")
    assert "username = newuser" in conf_text
    assert "password = newpass" in conf_text
    assert "concurrent-jobs = 5" in conf_text
