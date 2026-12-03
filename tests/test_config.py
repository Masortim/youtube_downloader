"""Unit tests for app.config."""

from pathlib import Path

from app.config import AppSettings, SettingsManager


def test_settings_save_and_reload(tmp_path: Path) -> None:
    cfg_file = tmp_path / "settings.json"
    mgr = SettingsManager(config_path=cfg_file)
    assert mgr.settings.default_mode == "video"

    mgr.settings.default_mode = "audio"
    mgr.settings.audio_bitrate = "192"
    mgr.settings.theme = "light"
    mgr.settings.download_dir = str(tmp_path / "dl")
    mgr.save()

    reloaded = SettingsManager(config_path=cfg_file).settings
    assert reloaded.default_mode == "audio"
    assert reloaded.audio_bitrate == "192"
    assert reloaded.theme == "light"
    assert reloaded.download_dir == str(tmp_path / "dl")


def test_settings_corrupted_file_falls_back(tmp_path: Path) -> None:
    cfg_file = tmp_path / "settings.json"
    cfg_file.write_text("{not valid json", encoding="utf-8")
    mgr = SettingsManager(config_path=cfg_file)
    assert isinstance(mgr.settings, AppSettings)
    assert mgr.settings.video_quality == "1080p"
