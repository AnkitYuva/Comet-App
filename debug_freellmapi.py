import sys
import os
sys.path.insert(0, '.')
from webui.freellmapi_server import FreellmapiServer

class MockApp:
    workspace = r'C:\Users\ankit\Downloads\Newww\Comet'

app = MockApp()
server = FreellmapiServer(app)
print(f'Server dir: {server._server_dir}')
print(f'Config path: {server._config_path}')
print(f'Server path: {server._get_freellmapi_path()}')
print(f'Node: {server._get_node()}')
print(f'Port: {server._port}')
print(f'Config exists: {os.path.isfile(server._config_path)}')