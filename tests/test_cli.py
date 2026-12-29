"""The program installs, starts, and answers on the command line."""

import subprocess
import sys

import pytest

import permits_etl
from permits_etl.cli import main


def test_version_option_prints_the_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["--version"])
    assert stop.value.code == 0
    assert capsys.readouterr().out.strip() == f"permits-etl {permits_etl.__version__}"


def test_python_dash_m_starts_the_program() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "permits_etl", "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert result.stdout.startswith("permits-etl ")


def test_no_command_stops_with_exit_code_2() -> None:
    with pytest.raises(SystemExit) as stop:
        main([])
    assert stop.value.code == 2


def test_help_mentions_the_run_command(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["--help"])
    assert stop.value.code == 0
    assert "run" in capsys.readouterr().out


def test_s3_without_a_bucket_name_gives_a_clear_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("AWS_BUCKET", raising=False)
    assert main(["run", "--target", "s3"]) == 1
    assert "Which bucket?" in capsys.readouterr().err
