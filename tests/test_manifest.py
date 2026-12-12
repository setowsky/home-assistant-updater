from pathlib import Path

import yaml


def test_repository_and_app_metadata():
    root = Path(__file__).resolve().parents[1]
    add_on = root / "home_assistant_updater"
    repository = yaml.safe_load((root/"repository.yaml").read_text(encoding="utf-8"))
    config = yaml.safe_load((add_on/"config.yaml").read_text(encoding="utf-8"))
    build = yaml.safe_load((add_on/"build.yaml").read_text(encoding="utf-8"))
    assert repository["url"] == config["url"]
    assert config["slug"] == add_on.name
    assert set(config["arch"]) == set(build["build_from"]) == {"amd64","aarch64"}
    assert config["ingress"] and config["panel_admin"] and not config.get("ports")
    assert config["hassio_role"] == "manager" and config["homeassistant_api"]
    assert config["version"] in (root/"CHANGELOG.md").read_text(encoding="utf-8")
    assert config["version"] in (add_on/"CHANGELOG.md").read_text(encoding="utf-8")
