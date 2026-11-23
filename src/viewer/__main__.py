"""Run with: python -m src.viewer [--port 8000]"""
import argparse

from src.viewer.app import HOST, make_server

parser = argparse.ArgumentParser(description="Browse collected articles locally.")
parser.add_argument("--port", type=int, default=8000)
args = parser.parse_args()

server = make_server(args.port)
print(f"Viewer running at http://{HOST}:{args.port}  (Ctrl+C to stop)")
try:
    server.serve_forever()
except KeyboardInterrupt:
    pass
finally:
    server.server_close()
