#!/usr/bin/env bash
set -euo pipefail
taskroot=/var/tmp/pbe-m0-20261205
mkdir -p "$taskroot"
python3 -m venv --without-pip "$taskroot/venv"
curl --fail --location --silent --show-error https://bootstrap.pypa.io/get-pip.py -o "$taskroot/get-pip.py"
sha256sum "$taskroot/get-pip.py"
"$taskroot/venv/bin/python" "$taskroot/get-pip.py"
"$taskroot/venv/bin/python" -m pip install psutil==7.2.2 rocksdict==0.3.29 protobuf==7.36.2 opentelemetry-sdk==1.46.1 opentelemetry-exporter-otlp-proto-http==1.46.1
"$taskroot/venv/bin/python" -m pip freeze
export RUSTUP_HOME="$taskroot/rustup"
export CARGO_HOME="$taskroot/cargo"
curl --fail --location --silent --show-error https://static.rust-lang.org/rustup/dist/x86_64-unknown-linux-gnu/rustup-init -o "$taskroot/rustup-init"
curl --fail --location --silent --show-error https://static.rust-lang.org/rustup/dist/x86_64-unknown-linux-gnu/rustup-init.sha256 -o "$taskroot/rustup-init.sha256"
(cd "$taskroot" && sha256sum --check rustup-init.sha256)
chmod +x "$taskroot/rustup-init"
"$taskroot/rustup-init" -y --no-modify-path --profile minimal --default-toolchain 1.94.0
"$CARGO_HOME/bin/rustc" -Vv
