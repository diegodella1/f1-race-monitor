"""F1 Pit: one console, one player. Standard library only."""
import base64
import hmac
import json
import math
import os
import socket
import sqlite3
import statistics
import struct
import threading
import time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parent
TRACKS = dict(zip(
    [0,2,13,3,29,30,27,5,4,6,17,7,10,9,26,11,20,12,15,19,16,31,32,14,41,40,39],
    "Melbourne|Shanghái|Suzuka|Baréin|Yeda|Miami|Imola|Mónaco|Barcelona|Montreal|Austria|Silverstone|Spa|Hungría|Zandvoort|Monza|Bakú|Singapur|Austin|México|Interlagos|Las Vegas|Lusail|Abu Dabi|Zandvoort inverso|Austria inverso|Silverstone inverso".split("|")))
WEATHER = ["Despejado","Nubes","Cubierto","Lluvia leve","Lluvia fuerte","Tormenta"]
TYRES = {16:"Blando",17:"Medio",18:"Duro",7:"Intermedio",8:"Lluvia"}
LABELS = ("Ala delantera|Ala trasera|Diferencial al acelerar %|Diferencial al soltar %|"
          "Caída delantera °|Caída trasera °|Divergencia delantera °|Convergencia trasera °|"
          "Suspensión delantera|Suspensión trasera|Barra delantera|Barra trasera|"
          "Altura delantera|Altura trasera|Presión de frenos %|Reparto delantero %|"
          "Freno motor UDP %|Trasera izq. psi|Trasera der. psi|Delantera izq. psi|Delantera der. psi").split("|")
SIZES = {2025:{1:753,2:1285,3:45,5:1133,6:1352,7:1239,11:1460,13:273},
         2026:{1:926,2:1399,3:45,5:1233,6:1448,7:1445,11:1460,13:273}}


def coach(rows, setup):
    if not setup:
        return "Falta el paquete de reglaje. Verificá que el evento lo permita."
    if len(rows) < 3:
        return "Buscá tres vueltas válidas con el mismo reglaje, clima y goma antes de cambiar algo."
    for total, high, label in [('braking','front','frenada'),('power','rear','aceleración')]:
        samples = sum(x[total] for x in rows)
        hits = sum(x[high] for x in rows)
        if samples < 60 or hits < .12*samples or sum(x[high] >= 3 for x in rows) < 2:
            continue
        if high == 'rear' and setup[2] >= 15:
            action = f"Probá bajar el diferencial al acelerar de {setup[2]} a {setup[2]-5} %. Dosificá R2 al enderezar."
        elif high == 'front' and setup[14] >= 82:
            action = f"Probá bajar la presión de frenos de {setup[14]} a {setup[14]-2} %. Aflojá L2 al girar."
        else:
            continue
        return (f"Deslizamiento alto en {hits} de {samples} muestras de {label}. {action} "
                "Compará la mediana de otras tres vueltas en condiciones similares. Cambiá solo ese valor.")
    if sum(x['braking']+x['power'] for x in rows) < 60:
        return "Faltan muestras de pedales y deslizamiento. Mantené el reglaje."
    return "Sin un patrón repetido de deslizamiento. Mantené el reglaje y buscá repetir el ritmo."


class Recorder:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS runs(
            id INTEGER PRIMARY KEY, track TEXT, started INTEGER, data TEXT)""")
        self.uid = self.run = self.track = self.lap = None
        self.last = 0
        self.year = 0

    def close_run(self):
        self.run = None
        self.lap = None
        self.bad = True
        self.counts = dict(power=0, rear=0, braking=0, front=0)

    def expire(self):
        if self.uid is not None and time.monotonic()-self.last > 90:
            self.close_run()
            self.uid = self.track = None

    def save(self, ms):
        if not 10000 < ms < 1800000 or not self.track:
            return
        meta = self.meta
        if not self.run or self.run['meta'] != meta:
            self.run = dict(meta=meta, laps=[], started=int(time.time()), track=self.track)
            self.row = None
        r = self.run
        r['laps'].append(dict(n=self.lap, ms=ms, valid=not self.bad, **self.counts))
        good = [x for x in r['laps'] if x['valid']]
        times = [x['ms'] for x in good]
        r.update(best=min(times,default=None), median=statistics.median(times) if times else None,
                 advice=coach(good,meta['setup']))
        with self.db:
            cur = self.db.execute("INSERT OR REPLACE INTO runs VALUES(?,?,?,?)",
                                  (self.row,self.track,r['started'],json.dumps(r,allow_nan=False)))
            self.row = cur.lastrowid

    def packet(self, b):
        if len(b) < 29:
            return
        year, = struct.unpack_from('<H',b)
        kind, idx = b[6], b[27]
        if len(b) != SIZES.get(year,{}).get(kind) or idx >= (22 if year==2025 else 24):
            return
        uid = b[7:15]
        frame, = struct.unpack_from('<I',b,23)
        now = time.monotonic()
        if kind == 1 and (uid != self.uid or year != self.year):
            self.close_run()
            self.uid, self.year = uid, year
            self.frames = {}
            self.setup = self.controls = None
            self.swap = False
            self.tyre, self.tc, self.abs = "Sin dato", None, None
        if self.uid != uid or self.year != year or frame <= self.frames.get(kind,-1):
            return
        self.frames[kind] = frame
        self.last = now
        if kind == 1:
            track = TRACKS.get(b[36]) if not b[44] and b[37]!=2 else None
            if track != self.track:
                self.close_run()
            self.track = track
            self.weather = WEATHER[b[29]] if b[29]<6 else "Variable"
            self.session, self.formula = b[35], b[37]
        elif kind == 5:
            values = struct.unpack_from('<4B4f9B4f',b,29+50*idx)
            self.setup = ([round(x,2) for x in values] if
                          all(math.isfinite(x) and abs(x)<1000 for x in values)
                          and 80 <= values[14] <= 100 and 10 <= values[2] <= 100 else None)
        elif kind == 7:
            p = 29+idx*(55 if year==2025 else 59)
            self.tc, self.abs = b[p], b[p+1]
            self.tyre = TYRES.get(b[p+26], f"Goma {b[p+26]}")
        elif kind == 6:
            self.controls = (now,*struct.unpack_from('<Hfff',b,29+idx*(60 if year==2025 else 59)))
        elif kind == 13 and self.controls and self.lap and not self.bad:
            ts,speed,gas,steer,brake = self.controls
            if now-ts > .15 or speed < 45:
                return
            wheels = list(map(abs,struct.unpack_from('<4f',b,93)))
            if not all(math.isfinite(x) and x<10 for x in wheels):
                return
            if gas>.45 and brake<.1 and speed<180:
                self.counts['power'] += 1
                self.counts['rear'] += int(max(wheels[:2])>.18)
            if brake>.5 and gas<.1:
                self.counts['braking'] += 1
                self.counts['front'] += int(max(wheels[2:])>.20)
        elif kind == 2 and self.track:
            p = 29+57*idx
            n, pit, invalid = b[p+33], b[p+34], b[p+37]
            # Some builds swap gridPosition and driverStatus.
            if b[p+45] > 4:
                self.swap = True
            elif b[p+44] > 4:
                self.swap = False
            driver, result = b[p+44 if self.swap else p+45], b[p+46]
            if self.lap is not None and n == self.lap+1:
                self.save(struct.unpack_from('<I',b,p)[0])
            if pit or not n or result in (3,4,5,6,7) or driver==0 and result!=2:
                self.close_run()
                return
            if n != self.lap:
                contiguous = self.lap is not None and n == self.lap+1
                if not contiguous:
                    self.close_run()
                self.lap = n
                self.bad = not contiguous and struct.unpack_from('<I',b,p+4)[0]>2000
                self.counts = dict(power=0, rear=0, braking=0, front=0)
                self.meta = dict(setup=self.setup,weather=self.weather,tyre=self.tyre,
                                 tc=self.tc,abs=self.abs,session=self.session,formula=self.formula)
            self.bad |= bool(invalid or driver in (2,3))
            if self.meta['setup'] and self.setup and self.meta['setup'] != self.setup:
                self.bad = True
            if self.meta['setup'] is None:
                self.meta['setup'] = self.setup
            if self.meta['tyre']=="Sin dato":
                self.meta.update(tyre=self.tyre,tc=self.tc,abs=self.abs)
        elif kind == 3 and b[29:33] in (b'SEND',b'FLBK',b'SSTA'):
            self.close_run()


def serve(dbfile, password, udp, http, console, relay):
    rec = Recorder(dbfile)
    auth = b'Basic '+base64.b64encode(('pit:'+password).encode())

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if not hmac.compare_digest(self.headers.get('Authorization','').encode(),auth):
                self.send_response(401)
                self.send_header('WWW-Authenticate','Basic realm="F1 Pit"')
                self.end_headers()
                return
            if self.path == '/api':
                db = sqlite3.connect(dbfile)
                try:
                    rows = db.execute("""SELECT id,data FROM (
                      SELECT id,data,row_number() OVER(PARTITION BY track ORDER BY id DESC) rn
                      FROM runs) WHERE rn<=40 ORDER BY id DESC""")
                    runs = [dict(id=i,**json.loads(x)) for i,x in rows]
                finally:
                    db.close()
                data = json.dumps(dict(runs=runs,tracks=list(TRACKS.values()),labels=LABELS,
                    live=time.monotonic()-rec.last<5 and bool(rec.uid),track=rec.track,
                    year=rec.year,lap=rec.lap,port=udp)).encode()
                mime = 'application/json'
            elif self.path in ('/','/base'):
                data = (ROOT/('index.html' if self.path=='/' else 'base.html')).read_bytes()
                mime = 'text/html'
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type',mime+'; charset=utf-8')
            self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Frame-Options','DENY')
            self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)

        def log_message(self,*args):
            pass

    sock = socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    sock.bind(('0.0.0.0',udp))
    sock.settimeout(1)
    web = ThreadingHTTPServer(('127.0.0.1',http),Handler)
    threading.Thread(target=web.serve_forever,daemon=True).start()
    while True:
        rec.expire()
        try:
            packet,peer = sock.recvfrom(4096)
        except socket.timeout:
            continue
        if peer[0]!=console:
            continue
        if relay and packet[:2]==struct.pack('<H',2026):
            sock.sendto(packet,('127.0.0.1',20777))
        rec.packet(packet)


if __name__ == '__main__':
    password = os.environ.get('PIT_PASSWORD','')
    if len(password)<20:
        raise SystemExit("Set PIT_PASSWORD (20+ characters)")
    serve(os.getenv('PIT_DB','pit.sqlite'),password,20778,3470,os.environ['PS5_IP'],
          os.getenv('PIT_RELAY')=='1')
