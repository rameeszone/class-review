#!/usr/bin/env bash
# Download the model files the app needs into models/ and verify their SHA-256 (decision D3).
# Used locally, in CI and in the Docker build. Python is used for the download so no curl is needed.
# Usage: scripts/fetch_models.sh [TARGET_DIR]      (default: models)
set -euo pipefail
target="${1:-models}"
mkdir -p "$target"

python - "$target" <<'EOF'
import hashlib, sys, urllib.request
from pathlib import Path

MODELS = {
    "face_detection_yunet_2023mar.onnx": (
        "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/"
        "face_detection_yunet_2023mar.onnx",
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    ),
}
target = Path(sys.argv[1])
for name, (url, sha256) in MODELS.items():
    path = target / name
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == sha256:
        print(f"{name}: present, checksum OK")
        continue
    data = urllib.request.urlopen(url, timeout=60).read()
    digest = hashlib.sha256(data).hexdigest()
    if digest != sha256:
        sys.exit(f"{name}: checksum mismatch (got {digest})")
    path.write_bytes(data)
    print(f"{name}: downloaded, checksum OK")

# Local speech recognition model (B12, D7): faster-whisper "base", pinned to one repository revision so
# every build gets the same files. Chosen by a timing test: 56 min of audio in 4.5 min on 2 CPUs.
from huggingface_hub import snapshot_download

whisper_dir = target / "whisper-base"
if not (whisper_dir / "model.bin").exists():
    snapshot_download(
        repo_id="Systran/faster-whisper-base",
        revision="ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66",
        local_dir=str(whisper_dir),
        allow_patterns=["config.json", "model.bin", "tokenizer.json", "vocabulary.txt"],
    )
    print("whisper-base: downloaded (pinned revision)")
else:
    print("whisper-base: present")
EOF
