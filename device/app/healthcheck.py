"""Docker HEALTHCHECK: succeeds only if the local gRPC server answers Echo."""
import os
import sys

import grpc

from app.generated import device_pb2 as pb
from app.generated import device_pb2_grpc as pb_grpc


def main() -> int:
    port = os.environ.get("DEVICE_GRPC_PORT", "50051")
    try:
        with grpc.insecure_channel(f"127.0.0.1:{port}") as channel:
            pb_grpc.DeviceServiceStub(channel).Echo(pb.EchoRequest(message="healthcheck"), timeout=2)
    except grpc.RpcError:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
