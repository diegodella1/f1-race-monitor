"""Loopback test. Run only with the production service stopped."""
import base64
import http.client
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from test_pit import packets

if __name__ == '__main__':
    secret = secrets.token_hex(20)
    headers = {'Authorization':'Basic '+base64.b64encode(('pit:'+secret).encode()).decode()}
    def query(path,auth=True):
        conn = http.client.HTTPConnection('127.0.0.1',3470,timeout=2)
        conn.request('GET',path,headers=headers if auth else {})
        response = conn.getresponse()
        body = response.read()
        conn.close()
        return response.status,body
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ,PS5_IP='127.0.0.1',PIT_PASSWORD=secret,PIT_RELAY='0',
                   PIT_DB=str(Path(tmp)/'test.sqlite'))
        proc = subprocess.Popen([sys.executable,str(Path(__file__).with_name('pit.py'))],env=env)
        try:
            time.sleep(.8)
            for _ in range(5):
                time.sleep(.1)
                assert proc.poll() is None
                try:
                    assert query('/api',False)[0]==401
                    break
                except (ConnectionRefusedError,TimeoutError):
                    continue
            assert query('/')[0]==query('/base')[0]==200
            assert query('/pit.sqlite')[0]==404
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
                for b in packets():
                    s.sendto(b,('127.0.0.1',20778))
                    time.sleep(.003)
            time.sleep(.3)
            state = json.loads(query('/api')[1])
            assert state['runs'][0]['median']==64400
            print('UDP -> SQLite -> authenticated HTTP OK')
        finally:
            proc.terminate()
            proc.wait()
