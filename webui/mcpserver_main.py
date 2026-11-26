#!/usr/bin/env python3
"""MCP Server entry point for Comet.

Usage:
    python -m webui.mcpserver_main [--stdio|--http] [--port PORT] [--host HOST]
"""

import argparse
import asyncio
import os
import sys

# Add project root to path
root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if root not in sys.path:
    sys.path.insert(0, root)

from webui.app import WebApp
from webui.mcpserver import create_mcp_server


def main():
    parser = argparse.ArgumentParser(description="Comet MCP Server")
    parser.add_argument("--stdio", action="store_true", help="Use stdio transport (default)")
    parser.add_argument("--http", action="store_true", help="Use HTTP/SSE transport")
    parser.add_argument("--host", default="127.0.0.1", help="Host for HTTP transport")
    parser.add_argument("--port", type=int, default=8765, help="Port for HTTP transport")
    parser.add_argument("--config", default=None, help="Path to config.yaml")
    args = parser.parse_args()

    # Load Comet app
    app = WebApp(config_path=args.config)
    auth_key = app.settings.get("api_key", "")

    # Determine transport
    if args.http:
        transport = "http"
    else:
        transport = "stdio"

    # Create and start MCP server
    server, transport_obj = create_mcp_server(app, auth_key, transport, args.host, args.port)

    print(f"Starting Comet MCP Server ({transport})...", file=sys.stderr)
    print(f"Auth key: {'set' if auth_key else 'none (open)'}", file=sys.stderr)

    if transport == "stdio":
        print("Ready for stdio connections", file=sys.stderr)
        transport_obj.start()
        try:
            # Keep running
            import threading
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
    else:
        print(f"Listening on http://{args.host}:{args.port}/mcp", file=sys.stderr)
        transport_obj.start()
        try:
            import threading
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
        finally:
            transport_obj.stop()

    print("MCP Server stopped", file=sys.stderr)


if __name__ == "__main__":
    main()