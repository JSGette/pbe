#!/usr/bin/env bash
set -euo pipefail
taskroot=/var/tmp/pbe-m0-20261205
export RUSTUP_HOME="$taskroot/rustup" CARGO_HOME="$taskroot/cargo"
export PATH="$CARGO_HOME/bin:$PATH"
export CARGO_TARGET_DIR="$taskroot/native-target"
repo=/mnt/c/Users/jgett/.codex/worktrees/pbe-m0-20261205/pbe
cp /mnt/c/Users/jgett/Documents/Codex/2026-12-05/https-github-com-jsgette-pbe-https/work/tools/bazel-9.3.3-linux-x86_64 "$taskroot/bazel-9.3.3"
chmod +x "$taskroot/bazel-9.3.3"
cargo build --locked --release --manifest-path "$repo/research/native/Cargo.toml"
"$taskroot/venv/bin/python" "$repo/research/poc/test_primitives.py"
