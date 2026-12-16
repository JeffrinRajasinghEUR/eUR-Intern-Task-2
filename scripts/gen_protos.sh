#!/usr/bin/env sh
# Generate Python gRPC stubs from proto/device.proto into <output_dir>.
# Used by the Dockerfiles (build time) and by developers/tests (locally).
# Generated files are git-ignored and never committed.
set -eu
OUT="${1:?usage: gen_protos.sh <output_dir>}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${PYTHON:-python}"

mkdir -p "$OUT"
"$PY" -m grpc_tools.protoc -I"$ROOT/proto" \
  --python_out="$OUT" --pyi_out="$OUT" --grpc_python_out="$OUT" \
  "$ROOT/proto/device.proto"
touch "$OUT/__init__.py"
# protoc emits an absolute `import device_pb2`; make it package-relative.
sed -i.bak 's/^import device_pb2 as device__pb2/from . import device_pb2 as device__pb2/' "$OUT/device_pb2_grpc.py"
rm -f "$OUT/device_pb2_grpc.py.bak"
echo "generated stubs in $OUT"
