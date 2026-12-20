import os
import struct
import tempfile
import unittest
from pit import Recorder, SIZES, coach


def packets(y=2025):
    frame = 0
    def packet(k):
        nonlocal frame
        frame += 1
        b = bytearray(SIZES[y][k])
        struct.pack_into('<HBBBBBQfIIBB',b,0,y,25,1,0,1,k,9988,frame/20,frame,frame,1,255)
        return b
    b = packet(1)
    b[36] = 17
    yield b
    b = packet(5)
    struct.pack_into('<4B4f9B4f',b,79,22,19,70,35,-3.5,-2,0,.1,37,5,7,5,23,49,97,55,0,22.4,22.4,29,29)
    yield b
    b = packet(7)
    b[29+(55 if y==2025 else 59)+26] = 17
    yield b
    for n in range(1,6):
        b = packet(2)
        struct.pack_into('<I',b,86,64000+n*100 if n!=3 else 60000)
        b[86+33],b[86+37],b[86+45],b[86+46] = n,int(n==2),4,2
        yield b
        for _ in range(24):
            b = packet(6)
            struct.pack_into('<Hfff',b,29+(60 if y==2025 else 59),90,.8,.1,0)
            yield b
            b = packet(13)
            struct.pack_into('<4f',b,93,.3,0,0,0)
            yield b
    b = packet(2)
    b[86+33],b[86+34] = 5,2
    yield b


class TestPit(unittest.TestCase):
    def test_stream(self):
        import json
        for y in SIZES:
            with tempfile.TemporaryDirectory() as d:
                path = os.path.join(d,'test.sqlite')
                r = Recorder(path)
                for b in packets(y):
                    r.packet(b[:25])
                    r.packet(b)
                    r.packet(b)
                self.assertIsNone(r.run)
                r.db.close()
                r = Recorder(path)
                rows = r.db.execute('select data from runs').fetchall()
                self.assertEqual(len(rows),1)
                a = json.loads(rows[0][0])
                self.assertEqual((a['track'],a['meta']['tyre'],a['best'],a['median']),('Austria','Medio',64200,64400))
                self.assertEqual(len(a['laps']),4)
                self.assertIn('70 a 65',a['advice'])
                self.assertEqual(a['meta']['setup'][17],22.4)
                r.db.close()

    def test_brakes(self):
        rows = [dict(braking=50,front=10,power=0,rear=0)]*3
        self.assertIn('97 a 95',coach(rows,[97]*21))
        self.assertIn('tres vueltas',coach(rows[:2],[97]*21))
        self.assertIn('Falta',coach(rows,None))

    def test_separate_runs(self):
        r = Recorder(':memory:')
        for b in packets():
            if b[6]==2 and b[119]==3:
                r.setup = r.setup.copy()
                r.setup[0]=24
            r.packet(b)
        self.assertEqual(r.db.execute('select count(*) from runs').fetchone()[0],2)
        r.db.close()


if __name__=='__main__':
    unittest.main()
