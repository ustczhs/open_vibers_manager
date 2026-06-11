from open_vibers.db import Database
from open_vibers.models import Tier


def test_save_project_note(tmp_path):
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(
        f"data_dir: {tmp_path / 'data'}\n"
        "session_sources:\n  kiro: /tmp\n  cursor: /tmp\n  codex: /tmp\n  opencode: /tmp\n",
        encoding="utf-8",
    )
    from open_vibers.config import get_config, reset_config

    reset_config()
    cfg = get_config(cfg_path)
    db = Database(cfg)
    pid = db.upsert_project(str(tmp_path / "proj"), has_git=False)
    db.update_project(pid, tier=Tier.GRAY)

    note = db.save_project_note(pid, "第一个想法")
    assert note.content == "第一个想法"
    assert note.updated_at is not None

    project = db.get_project(pid)
    assert project.note is not None
    assert project.note.content == "第一个想法"

    note2 = db.save_project_note(pid, "更新后的 todo")
    project2 = db.get_project(pid)
    assert project2.note.content == "更新后的 todo"
