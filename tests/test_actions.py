from unittest.mock import patch

from open_vibers.actions import pick_directory


@patch("open_vibers.actions.shutil.which", return_value="/usr/bin/zenity")
@patch("open_vibers.actions.subprocess.run")
def test_pick_directory_with_zenity(mock_run, _mock_which, tmp_path):
    chosen = tmp_path / "my-root"
    chosen.mkdir()
    mock_run.return_value.returncode = 0
    mock_run.return_value.stdout = str(chosen) + "\n"

    ok, path = pick_directory()
    assert ok is True
    assert path == str(chosen.resolve())


@patch("open_vibers.actions.shutil.which", return_value="/usr/bin/zenity")
@patch("open_vibers.actions.subprocess.run")
def test_pick_directory_cancelled(mock_run, _mock_which):
    mock_run.return_value.returncode = 1
    mock_run.return_value.stdout = ""

    ok, path = pick_directory()
    assert ok is False
    assert path is None
