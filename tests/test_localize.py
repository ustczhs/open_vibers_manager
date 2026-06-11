from open_vibers.summarizer.localize import (
    build_localize_user_prompt,
    is_predominantly_english,
    items_need_localization,
)


def test_is_predominantly_english_detects_full_english():
    assert is_predominantly_english(
        "Updated README with hobot_audio, run modes, and onboarding guide"
    )
    assert is_predominantly_english(
        "Added 'high' excitement mode with pulsing red heart overlays"
    )
    assert is_predominantly_english("Verifying README content accuracy")


def test_is_predominantly_english_allows_chinese_primary():
    assert not is_predominantly_english("更新 README 安装说明与 hobot_audio 配置")
    assert not is_predominantly_english("实现 shader 渲染与 TCP 命令处理")
    assert not is_predominantly_english("部署到 X5 设备并验证 high 命令返回 ok")


def test_items_need_localization():
    assert items_need_localization(["更新 README", "Fix refresh cursor bug"])
    assert not items_need_localization(["更新 README", "修复 pipeline 游标"])


def test_build_localize_user_prompt_preserves_order():
    prompt = build_localize_user_prompt(["A", "B"])
    assert "1. A" in prompt
    assert "2. B" in prompt
    assert "顺序一一对应" in prompt
