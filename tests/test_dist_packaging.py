# -*- coding: utf-8 -*-
# 分发版：standards 目录定位与打包后 CLI 自调用。

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review import frameworks, web


def test_standards_dir_env_override(tmp_path, monkeypatch):
    monkeypatch.setenv("TIA_REVIEW_STANDARDS", str(tmp_path))
    assert frameworks._resolve_standards_dir() == tmp_path.resolve()


def test_frozen_standards_dir_prefers_external_directory(tmp_path, monkeypatch):
    monkeypatch.delenv("TIA_REVIEW_STANDARDS", raising=False)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "bundle"), raising=False)
    (tmp_path / "app").mkdir()
    monkeypatch.setattr(sys, "executable", str(tmp_path / "app" / "tia-review.exe"))
    (tmp_path / "app" / "standards").mkdir()
    assert frameworks._resolve_standards_dir() == tmp_path / "app" / "standards"


def test_frozen_standards_dir_falls_back_to_bundle(tmp_path, monkeypatch):
    monkeypatch.delenv("TIA_REVIEW_STANDARDS", raising=False)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "bundle"), raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "app" / "tia-review.exe"))
    assert frameworks._resolve_standards_dir() == tmp_path / "bundle" / "standards"


def test_frozen_cli_reuses_own_executable(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\app\tia-review.exe")
    assert web._cli_command(["version-check"]) == [
        r"C:\app\tia-review.exe", "--cli", "version-check"]


def test_source_cli_uses_python_module(monkeypatch):
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    command = web._cli_command(["version-check"])
    assert command[0] == sys.executable
    assert command[1:3] == ["-m", "tia_review"]
