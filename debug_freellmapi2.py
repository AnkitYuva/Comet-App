import sys
import os
import subprocess
sys.path.insert(0, '.')
from webui.freellmapi_server import FreellmapiServer

class MockApp:
    workspace = r'C:\Users\ankit\Downloads\Newww\Comet'

app = MockApp()
server = FreellmapiServer(app)

# Test starting with captured output
server_path = server._get_freellmapi_path()
node = server._get_node()
env = os.environ.copy()
env["NODE_ENV"] = "production"
env["PORT"] = str(server._port)

print(f"Starting: {node} {server_path}")
print(f"CWD: {server._server_dir}")
print(f"Env PORT: {env['PORT']}")

creationflags = 0
if os.name == "nt":
    creationflags = subprocess.CREATE_NEW_PROCESS_GROUP

process = subprocess.Popen(
    [node, server_path],
    cwd=server._server_dir,
    env=env,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    creationflags=creationflags,
)

print(f"Process PID: {process.pid}")

import time
time.sleep(5)

# Check process status
poll = process.poll()
print(f"Process poll: {poll}")

# Read output
stdout, stderr = process.communicate(timeout=2)
print(f"STDOUT: {stdout.decode()[:1000] if stdout else 'None'}")
print(f"STDERR: {stderr.decode()[:1000] if stderr else 'None'}")