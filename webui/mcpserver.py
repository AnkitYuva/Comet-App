"""MCP Server: exposes Comet's models and providers via Model Context Protocol.

This server implements the MCP specification (JSON-RPC 2.0) over stdio or HTTP/SSE,
allowing VS Code and other MCP clients to use Comet as a model provider.

Features:
- Tools: chat_completion, list_models, list_providers, get_provider_status
- Resources: provider://<name>/models, provider://<name>/health
- Authentication via API key (Windows Credential Manager/keystore) or local token
- OpenAI-compatible endpoints: /v1/chat/completions, /v1/models
"""

from __future__ import annotations

import asyncio
import json
import os
import queue
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable, Awaitable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import urllib.request

import keystore
from .providers import ProviderType, ProviderCapability, PROVIDER_TYPES, MANAGED_PROVIDERS, LOCAL_RUNNER_CONFIGS


PROTOCOL_VERSION = "2025-06-18"
SERVER_INFO = {"name": "comet", "version": "0.2"}


# ---------------------------------------------------------------------- JSON-RPC ---


class JSONRPCError(Exception):
    """JSON-RPC 2.0 error."""

    def __init__(self, code: int, message: str, data: Any = None):
        self.code = code
        self.message = message
        self.data = data
        super().__init__(message)


# Standard JSON-RPC error codes
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603
SERVER_NOT_INITIALIZED = -32000
UNAUTHORIZED = -32001


@dataclass
class JSONRPCRequest:
    jsonrpc: str
    method: str
    params: Optional[Dict[str, Any]] = None
    id: Optional[Any] = None

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "JSONRPCRequest":
        if data.get("jsonrpc") != "2.0":
            raise JSONRPCError(INVALID_REQUEST, "jsonrpc must be '2.0'")
        method = data.get("method")
        if not isinstance(method, str):
            raise JSONRPCError(INVALID_REQUEST, "method must be a string")
        return cls(
            jsonrpc="2.0",
            method=method,
            params=data.get("params"),
            id=data.get("id"),
        )


@dataclass
class JSONRPCResponse:
    jsonrpc: str = "2.0"
    result: Any = None
    error: Optional[Dict[str, Any]] = None
    id: Any = None

    def to_dict(self) -> Dict[str, Any]:
        out = {"jsonrpc": "2.0", "id": self.id}
        if self.error is not None:
            out["error"] = self.error
        else:
            out["result"] = self.result
        return out


@dataclass
class JSONRPCNotification:
    jsonrpc: str = "2.0"
    method: str = ""
    params: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        out = {"jsonrpc": "2.0", "method": self.method}
        if self.params is not None:
            out["params"] = self.params
        return out


# ---------------------------------------------------------------------- MCP Server ---


class MCPServer:
    """MCP Server exposing Comet's providers and models."""

    def __init__(self, app, auth_key: Optional[str] = None):
        self.app = app
        self.auth_key = auth_key
        self.initialized = False
        self.client_info: Dict[str, Any] = {}
        self.capabilities: Dict[str, Any] = {}
        self._tools: Dict[str, Callable] = {}
        self._resources: Dict[str, Callable] = {}
        self._resource_templates: List[Dict[str, Any]] = []
        self._prompts: List[Dict[str, Any]] = []
        self._register_tools()
        self._register_resources()
        self._register_prompts()

    def _register_tools(self) -> None:
        """Register MCP tools that expose Comet functionality."""
        self._tools = {
            "chat_completion": self._tool_chat_completion,
            "list_models": self._tool_list_models,
            "list_providers": self._tool_list_providers,
            "get_provider_status": self._tool_get_provider_status,
            "get_model_catalog": self._tool_get_model_catalog,
        }

    def _register_resources(self) -> None:
        """Register MCP resources."""
        self._resources = {
            "provider://{provider}/models": self._resource_provider_models,
            "provider://{provider}/health": self._resource_provider_health,
        }
        self._resource_templates = [
            {
                "uriTemplate": "provider://{provider}/models",
                "name": "Provider Models",
                "description": "List all models available from a specific provider",
                "mimeType": "application/json",
            },
            {
                "uriTemplate": "provider://{provider}/health",
                "name": "Provider Health",
                "description": "Health status of a specific provider",
                "mimeType": "application/json",
            },
        ]

    def _register_prompts(self) -> None:
        """Register MCP prompts."""
        self._prompts = [
            {
                "name": "chat",
                "description": "Start a chat with a specific model",
                "arguments": [
                    {"name": "model", "description": "Model ID to use", "required": True},
                    {"name": "message", "description": "Initial message", "required": True},
                    {"name": "provider", "description": "Provider name (optional)", "required": False},
                ],
            },
            {
                "name": "list_models",
                "description": "List all available models across providers",
                "arguments": [
                    {"name": "capability", "description": "Filter by capability (language, image, audio, etc.)", "required": False},
                    {"name": "provider_type", "description": "Filter by provider type (managed, custom, local, freellmapi)", "required": False},
                ],
            },
        ]

    # ---------------------------- Tool Implementations ----------------------------

    async def _tool_chat_completion(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """OpenAI-compatible chat completion."""
        # Validate required parameters
        messages = params.get("messages")
        if not messages or not isinstance(messages, list):
            raise JSONRPCError(INVALID_PARAMS, "messages is required and must be a list")

        model = params.get("model")
        if not model:
            raise JSONRPCError(INVALID_PARAMS, "model is required")

        provider = params.get("provider")
        temperature = params.get("temperature", 0.7)
        max_tokens = params.get("max_tokens", 4096)
        stream = params.get("stream", False)

        # Find the provider for this model
        catalog = self.app.providers.get_model_catalog()
        model_info = catalog.get(model)
        if not model_info:
            # Try to find by provider prefix
            for mid, info in catalog.items():
                if mid.endswith(f":{model}") or mid == model:
                    model_info = info
                    break

        if not model_info:
            raise JSONRPCError(INVALID_PARAMS, f"Unknown model: {model}")

        provider_name = provider or model_info.get("provider")
        if not provider_name:
            raise JSONRPCError(INVALID_PARAMS, f"No provider found for model: {model}")

        # Get the provider entry
        entry = self.app.config.providers.get(provider_name)
        if not entry:
            raise JSONRPCError(INTERNAL_ERROR, f"Provider {provider_name} not configured")

        base_url = entry.get("base_url", "").rstrip("/")
        if not base_url:
            raise JSONRPCError(INTERNAL_ERROR, f"Provider {provider_name} has no base URL")

        # Get API key
        key_status = self.app.providers.key_status(provider_name)
        api_key = None
        if key_status["source"] == "env":
            api_key = os.environ.get(key_status["env"], "")
        elif key_status["source"] == "stored":
            api_key = keystore.get(provider_name)

        # Build OpenAI-compatible request
        body = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": stream,
        }

        # Add optional parameters
        for key in ["top_p", "frequency_penalty", "presence_penalty", "stop", "tools", "tool_choice", "response_format"]:
            if key in params:
                body[key] = params[key]

        # Make the request
        url = f"{base_url}/chat/completions"
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "User-Agent": "Comet-MCP",
            },
            method="POST",
        )
        if api_key:
            req.add_header("Authorization", f"Bearer {api_key}")

        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8", "replace")
            raise JSONRPCError(INTERNAL_ERROR, f"Provider error: HTTP {e.code}: {error_body}")
        except Exception as e:
            raise JSONRPCError(INTERNAL_ERROR, f"Request failed: {e}")

    async def _tool_list_models(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """List models from a provider or all providers."""
        provider = params.get("provider")
        if provider:
            entry = self.app.config.providers.get(provider)
            if not entry:
                raise JSONRPCError(INVALID_PARAMS, f"Unknown provider: {provider}")
            models = self.app.providers.fetch_models(provider)
            return {"provider": provider, "models": models}
        else:
            catalog = self.app.providers.get_model_catalog()
            return {"models": list(catalog.keys())}

    async def _tool_list_providers(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """List all configured providers."""
        result = self.app.providers.list_all()
        # Simplify for MCP response
        simplified = {}
        for ptype, providers in result.items():
            simplified[ptype] = {}
            for name, info in providers.items():
                simplified[ptype][name] = {
                    "name": name,
                    "base_url": info.get("base_url", ""),
                    "provider_type": info.get("provider_type", "custom"),
                    "models": info.get("models", []),
                    "key_status": info.get("key", {}).get("source", "none"),
                    "healthy": info.get("health", {}).get("healthy", False) if "health" in info else None,
                }
        return simplified

    async def _tool_get_provider_status(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Get detailed status of a provider."""
        provider = params.get("provider")
        if not provider:
            raise JSONRPCError(INVALID_PARAMS, "provider is required")

        entry = self.app.config.providers.get(provider)
        if not entry:
            raise JSONRPCError(INVALID_PARAMS, f"Unknown provider: {provider}")

        health = self.app.providers.health_check(provider)
        key_status = self.app.providers.key_status(provider)

        return {
            "name": provider,
            "provider_type": entry.get("provider_type", "custom"),
            "base_url": entry.get("base_url", ""),
            "models": entry.get("models", []),
            "health": health,
            "key_status": key_status,
            "capabilities": entry.get("capabilities", []),
            "runner": entry.get("runner", "") if entry.get("provider_type") == ProviderType.LOCAL.value else None,
        }

    async def _tool_get_model_catalog(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Get the full model catalog."""
        catalog = self.app.providers.get_model_catalog()
        return {"catalog": catalog}

    # ---------------------------- Resource Implementations ----------------------------

    async def _resource_provider_models(self, provider: str) -> Dict[str, Any]:
        """Get models for a provider as a resource."""
        entry = self.app.config.providers.get(provider)
        if not entry:
            raise JSONRPCError(INVALID_PARAMS, f"Unknown provider: {provider}")

        models = self.app.providers.fetch_models(provider)
        return {
            "provider": provider,
            "models": models,
            "provider_type": entry.get("provider_type", "custom"),
        }

    async def _resource_provider_health(self, provider: str) -> Dict[str, Any]:
        """Get health status for a provider as a resource."""
        health = self.app.providers.health_check(provider)
        return health

    # ---------------------------- Protocol Methods ----------------------------

    def handle_request(self, request: JSONRPCRequest) -> JSONRPCResponse:
        """Handle a JSON-RPC request."""
        method = request.method
        params = request.params or {}

        # Handle MCP protocol methods
        if method == "initialize":
            return self._handle_initialize(params, request.id)
        elif method == "notifications/initialized":
            self.initialized = True
            return JSONRPCResponse(id=request.id, result={})
        elif method == "ping":
            return JSONRPCResponse(id=request.id, result={})
        elif method == "tools/list":
            return self._handle_tools_list(request.id)
        elif method == "tools/call":
            return self._handle_tools_call(params, request.id)
        elif method == "resources/list":
            return self._handle_resources_list(request.id)
        elif method == "resources/read":
            return self._handle_resources_read(params, request.id)
        elif method == "resources/templates/list":
            return self._handle_resource_templates_list(request.id)
        elif method == "prompts/list":
            return self._handle_prompts_list(request.id)
        elif method == "prompts/get":
            return self._handle_prompts_get(params, request.id)
        else:
            return JSONRPCResponse(
                id=request.id,
                error={"code": METHOD_NOT_FOUND, "message": f"Method not found: {method}"},
            )

    def _handle_initialize(self, params: Dict[str, Any], req_id: Any) -> JSONRPCResponse:
        """Handle initialize request."""
        self.client_info = params.get("clientInfo", {})
        self.capabilities = params.get("capabilities", {})
        self.initialized = True

        return JSONRPCResponse(
            id=req_id,
            result={
                "protocolVersion": PROTOCOL_VERSION,
                "serverInfo": SERVER_INFO,
                "capabilities": {
                    "tools": {"listChanged": True},
                    "resources": {"listChanged": True, "subscribe": False},
                    "prompts": {"listChanged": True},
                },
                "instructions": "Comet MCP Server - provides access to AI models and providers configured in Comet.",
            },
        )

    def _handle_tools_list(self, req_id: Any) -> JSONRPCResponse:
        """Handle tools/list request."""
        tools = []
        for name, func in self._tools.items():
            # Get function signature for description
            import inspect
            sig = inspect.signature(func)
            params = {
                "type": "object",
                "properties": {},
                "required": [],
            }
            for param_name, param in sig.parameters.items():
                if param_name == "params":
                    continue
                params["properties"][param_name] = {"type": "string", "description": f"{param_name} parameter"}
                if param.default == inspect.Parameter.empty:
                    params["required"].append(param_name)

            tools.append({
                "name": name,
                "description": func.__doc__ or f"Tool: {name}",
                "inputSchema": params,
            })

        return JSONRPCResponse(id=req_id, result={"tools": tools})

    async def _handle_tools_call(self, params: Dict[str, Any], req_id: Any) -> JSONRPCResponse:
        """Handle tools/call request."""
        name = params.get("name")
        arguments = params.get("arguments", {})

        if name not in self._tools:
            return JSONRPCResponse(
                id=req_id,
                error={"code": METHOD_NOT_FOUND, "message": f"Tool not found: {name}"},
            )

        try:
            # Run the async tool
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                result = loop.run_until_complete(self._tools[name](arguments))
            finally:
                loop.close()

            return JSONRPCResponse(id=req_id, result=result)
        except JSONRPCError as e:
            return JSONRPCResponse(
                id=req_id,
                error={"code": e.code, "message": e.message, "data": e.data},
            )
        except Exception as e:
            return JSONRPCResponse(
                id=req_id,
                error={"code": INTERNAL_ERROR, "message": str(e)},
            )

    def _handle_resources_list(self, req_id: Any) -> JSONRPCResponse:
        """Handle resources/list request."""
        resources = []
        for uri_template in self._resource_templates:
            resources.append(uri_template)
        return JSONRPCResponse(id=req_id, result={"resources": resources})

    async def _handle_resources_read(self, params: Dict[str, Any], req_id: Any) -> JSONRPCResponse:
        """Handle resources/read request."""
        uri = params.get("uri")
        if not uri:
            return JSONRPCResponse(
                id=req_id,
                error={"code": INVALID_PARAMS, "message": "uri is required"},
            )

        # Match URI template
        for template in self._resource_templates:
            uri_template = template["uriTemplate"]
            # Simple pattern matching
            if uri_template == "provider://{provider}/models" and uri.startswith("provider://"):
                parts = uri[len("provider://"):].split("/")
                if len(parts) == 2 and parts[1] == "models":
                    provider = parts[0]
                    try:
                        result = await self._resource_provider_models(provider)
                        return JSONRPCResponse(
                            id=req_id,
                            result={
                                "contents": [{
                                    "uri": uri,
                                    "mimeType": "application/json",
                                    "text": json.dumps(result, indent=2),
                                }]
                            },
                        )
                    except JSONRPCError as e:
                        return JSONRPCResponse(
                            id=req_id,
                            error={"code": e.code, "message": e.message},
                        )
            elif uri_template == "provider://{provider}/health" and uri.startswith("provider://"):
                parts = uri[len("provider://"):].split("/")
                if len(parts) == 2 and parts[1] == "health":
                    provider = parts[0]
                    try:
                        result = await self._resource_provider_health(provider)
                        return JSONRPCResponse(
                            id=req_id,
                            result={
                                "contents": [{
                                    "uri": uri,
                                    "mimeType": "application/json",
                                    "text": json.dumps(result, indent=2),
                                }]
                            },
                        )
                    except JSONRPCError as e:
                        return JSONRPCResponse(
                            id=req_id,
                            error={"code": e.code, "message": e.message},
                        )

        return JSONRPCResponse(
            id=req_id,
            error={"code": INVALID_PARAMS, "message": f"Unknown resource: {uri}"},
        )

    def _handle_resource_templates_list(self, req_id: Any) -> JSONRPCResponse:
        """Handle resources/templates/list request."""
        return JSONRPCResponse(id=req_id, result={"resourceTemplates": self._resource_templates})

    def _handle_prompts_list(self, req_id: Any) -> JSONRPCResponse:
        """Handle prompts/list request."""
        return JSONRPCResponse(id=req_id, result={"prompts": self._prompts})

    def _handle_prompts_get(self, params: Dict[str, Any], req_id: Any) -> JSONRPCResponse:
        """Handle prompts/get request."""
        name = params.get("name")
        arguments = params.get("arguments", {})

        prompt = next((p for p in self._prompts if p["name"] == name), None)
        if not prompt:
            return JSONRPCResponse(
                id=req_id,
                error={"code": METHOD_NOT_FOUND, "message": f"Prompt not found: {name}"},
            )

        # Generate prompt messages
        messages = []
        if name == "chat":
            model = arguments.get("model", "")
            message = arguments.get("message", "")
            provider = arguments.get("provider", "")
            messages = [
                {"role": "system", "content": f"You are a helpful assistant using model {model}" + (f" via {provider}" if provider else "")},
                {"role": "user", "content": message},
            ]
        elif name == "list_models":
            capability = arguments.get("capability", "")
            provider_type = arguments.get("provider_type", "")
            filter_desc = ""
            if capability:
                filter_desc += f" with capability '{capability}'"
            if provider_type:
                filter_desc += f" from provider type '{provider_type}'"
            messages = [
                {"role": "user", "content": f"List all available models{filter_desc}."},
            ]

        return JSONRPCResponse(
            id=req_id,
            result={
                "description": prompt["description"],
                "messages": messages,
            },
        )


# ---------------------------------------------------------------------- Transport: Stdio ---


class StdioTransport:
    """MCP over stdio (for local MCP clients like VS Code)."""

    def __init__(self, server: MCPServer):
        self.server = server
        self._running = False
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        """Start reading from stdin in a background thread."""
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        import sys
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                request_data = json.loads(line)
                request = JSONRPCRequest.from_dict(request_data)
                response = self.server.handle_request(request)
                if response.id is not None:  # Not a notification
                    print(json.dumps(response.to_dict()), flush=True)
            except json.JSONDecodeError:
                error_response = JSONRPCResponse(
                    id=None,
                    error={"code": PARSE_ERROR, "message": "Parse error"},
                )
                print(json.dumps(error_response.to_dict()), flush=True)
            except JSONRPCError as e:
                error_response = JSONRPCResponse(
                    id=None,
                    error={"code": e.code, "message": e.message},
                )
                print(json.dumps(error_response.to_dict()), flush=True)
            except Exception as e:
                error_response = JSONRPCResponse(
                    id=None,
                    error={"code": INTERNAL_ERROR, "message": str(e)},
                )
                print(json.dumps(error_response.to_dict()), flush=True)

    def stop(self) -> None:
        self._running = False


# ---------------------------------------------------------------------- Transport: HTTP/SSE ---


class HTTPTransport:
    """MCP over HTTP/SSE (for remote MCP clients)."""

    def __init__(self, server: MCPServer, host: str = "127.0.0.1", port: int = 8765, auth_key: Optional[str] = None):
        self.server = server
        self.host = host
        self.port = port
        self.auth_key = auth_key
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self._sse_clients: Dict[str, queue.Queue] = {}
        self._sse_lock = threading.Lock()

    def start(self) -> None:
        """Start the HTTP server in a background thread."""
        handler = self._make_handler()
        self._server = ThreadingHTTPServer((self.host, self.port), handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server = None

    def _make_handler(self):
        server = self.server
        sse_clients = self._sse_clients
        sse_lock = self._sse_lock
        auth_key = self.auth_key

        class MCPHandler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

            def _check_auth(self) -> bool:
                if not auth_key:
                    return True
                auth_header = self.headers.get("Authorization", "")
                if auth_header.startswith("Bearer "):
                    token = auth_header[7:]
                    return token == auth_key
                return False

            def _send_json(self, data: Dict[str, Any], status: int = 200) -> None:
                body = json.dumps(data).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _send_sse(self, event_type: str, data: Any, event_id: Optional[str] = None) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "keep-alive")
                self.end_headers()
                if event_id:
                    self.wfile.write(f"id: {event_id}\n".encode())
                self.wfile.write(f"event: {event_type}\n".encode())
                self.wfile.write(f"data: {json.dumps(data)}\n\n".encode())
                self.wfile.flush()

            def do_GET(self) -> None:
                parsed = urlparse(self.path)
                path = parsed.path
                query = parse_qs(parsed.query)

                if path == "/mcp":
                    # SSE endpoint
                    if not self._check_auth():
                        self._send_json({"error": "Unauthorized"}, 401)
                        return

                    client_id = str(uuid.uuid4())
                    q: queue.Queue = queue.Queue()
                    with sse_lock:
                        sse_clients[client_id] = q

                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Connection", "keep-alive")
                    self.end_headers()

                    # Send initial endpoint event (legacy SSE compat)
                    self.wfile.write(b"event: endpoint\n")
                    self.wfile.write(b"data: /mcp/message\n\n")
                    self.wfile.flush()

                    try:
                        while True:
                            try:
                                message = q.get(timeout=30)
                                self.wfile.write(f"event: {message['event']}\n".encode())
                                self.wfile.write(f"data: {json.dumps(message['data'])}\n\n".encode())
                                self.wfile.flush()
                            except queue.Empty:
                                # Keep-alive
                                self.wfile.write(b": keepalive\n\n")
                                self.wfile.flush()
                    except (ConnectionError, BrokenPipeError):
                        pass
                    finally:
                        with sse_lock:
                            sse_clients.pop(client_id, None)

                elif path == "/health":
                    self._send_json({"status": "ok"})

                else:
                    self._send_json({"error": "Not found"}, 404)

            def do_POST(self) -> None:
                parsed = urlparse(self.path)
                path = parsed.path

                if path == "/mcp/message":
                    # Legacy SSE message endpoint
                    if not self._check_auth():
                        self._send_json({"error": "Unauthorized"}, 401)
                        return

                    length = int(self.headers.get("Content-Length", 0))
                    body = self.rfile.read(length)
                    try:
                        request_data = json.loads(body)
                        # Handle batch requests
                        if isinstance(request_data, list):
                            responses = []
                            for req_data in request_data:
                                request = JSONRPCRequest.from_dict(req_data)
                                response = server.handle_request(request)
                                if response.id is not None:
                                    responses.append(response.to_dict())
                            self._send_json(responses)
                        else:
                            request = JSONRPCRequest.from_dict(request_data)
                            response = server.handle_request(request)
                            if response.id is not None:
                                self._send_json(response.to_dict())
                            else:
                                self._send_json({})
                    except JSONRPCError as e:
                        self._send_json({"jsonrpc": "2.0", "id": None, "error": {"code": e.code, "message": e.message}})
                    except Exception as e:
                        self._send_json({"jsonrpc": "2.0", "id": None, "error": {"code": INTERNAL_ERROR, "message": str(e)}})

                elif path == "/mcp":
                    # Streamable HTTP endpoint
                    if not self._check_auth():
                        self._send_json({"error": "Unauthorized"}, 401)
                        return

                    length = int(self.headers.get("Content-Length", 0))
                    body = self.rfile.read(length)
                    try:
                        request_data = json.loads(body)
                        # Handle batch requests
                        if isinstance(request_data, list):
                            responses = []
                            for req_data in request_data:
                                request = JSONRPCRequest.from_dict(req_data)
                                response = server.handle_request(request)
                                if response.id is not None:
                                    responses.append(response.to_dict())
                            self._send_json(responses)
                        else:
                            request = JSONRPCRequest.from_dict(request_data)
                            response = server.handle_request(request)
                            if response.id is not None:
                                self._send_json(response.to_dict())
                            else:
                                self._send_json({})
                    except JSONRPCError as e:
                        self._send_json({"jsonrpc": "2.0", "id": None, "error": {"code": e.code, "message": e.message}})
                    except Exception as e:
                        self._send_json({"jsonrpc": "2.0", "id": None, "error": {"code": INTERNAL_ERROR, "message": str(e)}})

                else:
                    self._send_json({"error": "Not found"}, 404)

        return MCPHandler


# ---------------------------------------------------------------------- OpenAI-Compatible API ---


class OpenAICompatibleAPI:
    """OpenAI-compatible API endpoints for VS Code and other clients."""

    def __init__(self, app, auth_key: Optional[str] = None):
        self.app = app
        self.auth_key = auth_key

    def handle_chat_completions(self, body: Dict[str, Any], headers: Dict[str, str]) -> Dict[str, Any]:
        """Handle /v1/chat/completions request."""
        # Auth check
        if self.auth_key:
            auth_header = headers.get("Authorization", "")
            if not auth_header.startswith("Bearer ") or auth_header[7:] != self.auth_key:
                return {"error": {"message": "Invalid API key", "type": "authentication_error"}}

        # Validate required fields
        messages = body.get("messages")
        if not messages or not isinstance(messages, list):
            return {"error": {"message": "messages is required", "type": "invalid_request_error"}}

        model = body.get("model")
        if not model:
            return {"error": {"message": "model is required", "type": "invalid_request_error"}}

        # Find provider for model
        catalog = self.app.providers.get_model_catalog()
        model_info = catalog.get(model)
        if not model_info:
            # Try prefix match
            for mid, info in catalog.items():
                if mid.endswith(f":{model}") or mid == model:
                    model_info = info
                    break

        if not model_info:
            return {"error": {"message": f"Model not found: {model}", "type": "invalid_request_error"}}

        provider_name = model_info.get("provider")
        if not provider_name:
            return {"error": {"message": f"No provider for model: {model}", "type": "internal_error"}}

        entry = self.app.config.providers.get(provider_name)
        if not entry:
            return {"error": {"message": f"Provider not configured: {provider_name}", "type": "internal_error"}}

        base_url = entry.get("base_url", "").rstrip("/")
        if not base_url:
            return {"error": {"message": f"Provider has no base URL: {provider_name}", "type": "internal_error"}}

        # Get API key
        key_status = self.app.providers.key_status(provider_name)
        api_key = None
        if key_status["source"] == "env":
            api_key = os.environ.get(key_status["env"], "")
        elif key_status["source"] == "stored":
            api_key = keystore.get(provider_name)

        # Forward request to provider
        forward_body = {k: v for k, v in body.items() if k != "model"}
        forward_body["model"] = model

        url = f"{base_url}/chat/completions"
        req = urllib.request.Request(
            url,
            data=json.dumps(forward_body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "User-Agent": "Comet-OpenAI-Compatible",
            },
            method="POST",
        )
        if api_key:
            req.add_header("Authorization", f"Bearer {api_key}")

        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8", "replace")
            return {"error": {"message": f"Provider error: {error_body}", "type": "provider_error"}}
        except Exception as e:
            return {"error": {"message": str(e), "type": "internal_error"}}

    def handle_models_list(self, headers: Dict[str, str]) -> Dict[str, Any]:
        """Handle /v1/models request."""
        if self.auth_key:
            auth_header = headers.get("Authorization", "")
            if not auth_header.startswith("Bearer ") or auth_header[7:] != self.auth_key:
                return {"error": {"message": "Invalid API key", "type": "authentication_error"}}

        catalog = self.app.providers.get_model_catalog()
        models = []
        for model_id, info in catalog.items():
            models.append({
                "id": model_id,
                "object": "model",
                "created": int(time.time()),
                "owned_by": info.get("provider", "comet"),
                "permission": [],
                "root": model_id,
                "parent": None,
            })

        return {
            "object": "list",
            "data": models,
        }


# ---------------------------------------------------------------------- Server Factory ---


def create_mcp_server(app, auth_key: Optional[str] = None, transport: str = "stdio", host: str = "127.0.0.1", port: int = 8765):
    """Create and configure an MCP server with the specified transport."""
    server = MCPServer(app, auth_key)

    if transport == "stdio":
        transport_obj = StdioTransport(server)
    elif transport in ("http", "sse"):
        transport_obj = HTTPTransport(server, host, port, auth_key)
    else:
        raise ValueError(f"Unknown transport: {transport}")

    return server, transport_obj


def create_openai_api(app, auth_key: Optional[str] = None):
    """Create OpenAI-compatible API handler."""
    return OpenAICompatibleAPI(app, auth_key)