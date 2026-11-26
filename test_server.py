from webui.app import WebApp
from webui.server import serve
import threading
import time

app = WebApp('config.yaml')
print('WebApp created successfully')
print(f'Default project: {app.default_project}')
print(f'Providers: {app.config_snapshot()["providers"]}')

# Start server in background thread
server_thread = threading.Thread(target=lambda: serve(app, host='127.0.0.1', port=8082))
server_thread.daemon = True
server_thread.start()
print('Server thread started')

# Wait a bit
time.sleep(3)

# Test the server
import urllib.request
try:
    response = urllib.request.urlopen('http://127.0.0.1:8082/api/config')
    print('API response:', response.read()[:200])
except Exception as e:
    print('Error:', e)