import subprocess
import threading
import time
import urllib.request

proc = subprocess.Popen(['python', '-u', 'webui.py', '--port', '8080'],
                       cwd=r'C:\Users\ankit\Downloads\Newww\Comet',
                       stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE,
                       text=True)

def read_output():
    for line in proc.stdout:
        print(line.strip())

t = threading.Thread(target=read_output, daemon=True)
t.start()

time.sleep(5)
print('--- Checking if server is up ---')
try:
    resp = urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=5)
    print('Health check:', resp.status)
except Exception as e:
    print('Health check failed:', e)

# Get stderr
err = proc.stderr.read()
if err:
    print('STDERR:', err)

# Keep running
time.sleep(10)