#!/bin/bash
set -eu
cd "$(dirname "$0")"
mkdir -p .build
test -f .build/m.tar.xz || curl -fsSL https://deb.debian.org/debian/pool/main/m/mozc/mozc_2.28.4715.102+dfsg.orig.tar.xz -o .build/m.tar.xz
echo '664f75295da013047467052e82f77678839604bea3a8f3a57e580c10f1173aac  .build/m.tar.xz' | sha256sum -c -
tar xf .build/m.tar.xz -C .build --strip-components=2 --wildcards '*/src/protocol/*' '*/src/ipc/*'
test -x .venv/bin/python || uv venv --python /usr/bin/python3 --system-site-packages .venv
uv pip install --python .venv/bin/python grpcio-tools==1.86.1 httpx==0.29.0
(cd .build && ../.venv/bin/python -m grpc_tools.protoc -I. --python_out=.. protocol/*.proto ipc/ipc.proto)
cat >.build/agentic.xml <<EOF
<component>
<name>org.freedesktop.IBus.Agentic</name>
<description>Agentic IME</description>
<exec>"$PWD/.venv/bin/python" "$PWD/engine.py"</exec>
<version>0.1</version>
<engines><engine><name>agentic-ime</name><language>ja</language><longname>Agentic IME</longname><layout>default</layout><symbol>あ</symbol></engine></engines>
</component>
EOF
cat >.build/agentic-ime.service <<EOF
[Unit]
Description=Agentic IME prediction
[Service]
ExecStart="$PWD/.venv/bin/python" "$PWD/service.py"
Restart=on-failure
[Install]
WantedBy=default.target
EOF
