"""Read the manifest version and extract the matching release notes."""

import os
import re
from pathlib import Path

import yaml

manifest = yaml.safe_load(Path("home_assistant_updater/config.yaml").read_text(encoding="utf-8"))
version = manifest["version"]
if not re.fullmatch(r"[1-9]\d*\.\d+\.\d+", version):
    raise SystemExit("Expected a stable manifest version")
ref_type = os.environ["REF_TYPE"]
if ref_type == "tag" and os.environ["REF_NAME"] != "v" + version:
    raise SystemExit("Release tag differs from the app manifest")
changelog = Path("CHANGELOG.md").read_text(encoding="utf-8")
notes = re.search(rf"^## {re.escape(version)}\n(.+?)(?=^## |\Z)", changelog, re.M | re.S)
if not notes:
    raise SystemExit("Missing changelog entry")
Path("release-notes.md").write_text(notes[1].strip() + "\n", encoding="utf-8")
suffix = version if ref_type == "tag" else "candidate-" + os.environ["COMMIT_SHA"][:12]
print(f"tag={suffix}")
