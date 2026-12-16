"""Developer tool: call a device's gRPC API by hand.

    python -m app.probe 172.28.0.12 info
    python -m app.probe 172.28.0.12 echo
    python -m app.probe 172.28.0.12 get
    python -m app.probe 172.28.0.12 apply --version 5 --set ssid=Lab --set vlan_id=20

Inside the Docker network:  docker exec ap-001 python -m app.probe 172.28.0.12 get
"""
import argparse
import json
import os
import sys

import grpc
from google.protobuf.json_format import MessageToDict

from app.generated import device_pb2 as pb
from app.generated import device_pb2_grpc as pb_grpc


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("host")
    ap.add_argument("command", choices=["info", "echo", "get", "apply"])
    ap.add_argument("--port", type=int, default=int(os.environ.get("DEVICE_GRPC_PORT", "50051")))
    ap.add_argument("--timeout", type=float, default=5.0)
    ap.add_argument("--version", type=int, help="config version for `apply`")
    ap.add_argument("--set", action="append", default=[], metavar="FIELD=VALUE")
    args = ap.parse_args()

    try:
        with grpc.insecure_channel(f"{args.host}:{args.port}") as channel:
            stub = pb_grpc.DeviceServiceStub(channel)
            if args.command == "info":
                reply = stub.GetDeviceInfo(pb.GetDeviceInfoRequest(), timeout=args.timeout)
            elif args.command == "echo":
                reply = stub.Echo(pb.EchoRequest(message="probe"), timeout=args.timeout)
            elif args.command == "get":
                reply = stub.GetConfiguration(pb.GetConfigurationRequest(), timeout=args.timeout)
            else:
                if args.version is None:
                    ap.error("`apply` needs --version")
                cfg = pb.DeviceConfig()
                for item in args.set:
                    key, _, value = item.partition("=")
                    setattr(cfg, key, int(value) if key == "vlan_id" else value)
                reply = stub.ApplyConfiguration(
                    pb.ApplyConfigurationRequest(config_version=args.version, config=cfg),
                    timeout=args.timeout,
                )
    except grpc.RpcError as exc:
        print(f"RPC failed: {exc.code().name}: {exc.details()}", file=sys.stderr)
        return 1
    print(json.dumps(MessageToDict(reply, preserving_proto_field_name=True, always_print_fields_with_no_presence=True), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
