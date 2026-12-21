"""Run with python3 -B test_server.py. Only a temporary database is used."""
import base64, io, json, os, tempfile, unittest
from wsgiref.util import setup_testing_defaults

tmp=tempfile.TemporaryDirectory()
os.environ.update(A1_DB=os.path.join(tmp.name,"test.db"),A1_DEVICE="ESP32_001",
                  A1_TOKEN="a"*64,A1_PASSWORD="b"*24)
import server
WRITE="Bearer "+"a"*64
READ="Basic "+base64.b64encode(b"viewer:"+b"b"*24).decode()
STATUS="/api/v1/status"
REPORT="/api/v1/report"

def call(path,auth="",body=None,expected=200):
    env={}
    setup_testing_defaults(env)
    env.update(PATH_INFO=path,HTTP_AUTHORIZATION=auth)
    if body is not None:
        data=body if isinstance(body,bytes) else json.dumps(body).encode()
        env.update(REQUEST_METHOD="POST",CONTENT_TYPE="application/json",CONTENT_LENGTH=str(len(data)))
        env["wsgi.input"]=io.BytesIO(data)
    codes=[]
    out=b"".join(server.app(env,lambda status,headers:codes.append(int(status[:3]))))
    assert codes==[expected],(codes,out)
    return out if path=="/" else json.loads(out)

class Service(unittest.TestCase):
    def test_access(self):
        call("/health")
        call("/",expected=401)
        call(STATUS,WRITE,expected=401)
        call(REPORT,READ,{},401)
        self.assertIn("触发记录".encode(),call("/",READ))
    def test_invalid(self):
        call(REPORT,WRITE,b"oops",400)
        call(REPORT,WRITE,b"a"*2049,413)
        call(REPORT,WRITE,{},422)
    def test_lifecycle(self):
        self.assertIsNone(call(STATUS,READ)["current"])
        hb=dict(device_id="ESP32_001",boot_id="0123456789abcdef",kind="heartbeat",uptime_ms=120000,display_count=2)
        call(REPORT,WRITE,hb)
        first=dict(hb,kind="display",uptime_ms=31000,display_count=1,distance_mm=865,
                   triggered_at_ms=1797744000123,source="pir",time_source="estimated")
        second=dict(first,display_count=2,uptime_ms=51000,triggered_at_ms=1797744020123,source="manual",time_source="ntp")
        for extra in [dict(distance_mm=4001),dict(distance_mm=True),dict(device_id="wrong"),dict(triggered_at_ms=0)]:
            call(REPORT,WRITE,{**first,**extra},422)
        call(REPORT,WRITE,second)
        self.assertTrue(call(REPORT,WRITE,second)["duplicate"])
        call(REPORT,WRITE,dict(second,distance_mm=901),409)
        call(REPORT,WRITE,first)
        v=call(STATUS,READ)
        self.assertEqual(v["current"]["uptime_ms"],120000)
        self.assertEqual(v["current"]["display_count"],2)
        self.assertEqual(v["current"]["stored"],2)
        self.assertEqual([e["seq"] for e in v["events"]],[2,1])
        self.assertEqual(v["events"][1]["triggered_at_ms"],first["triggered_at_ms"])
        other=dict(hb,boot_id="1111111111111111",display_count=0,uptime_ms=800)
        call(REPORT,WRITE,other)
        call(REPORT,WRITE,hb)
        self.assertEqual(call(STATUS,READ)["current"]["display_count"],0)
        call(REPORT,WRITE,dict(first,boot_id=other["boot_id"]))
        v=call(STATUS,READ)
        self.assertEqual(v["current"]["stored"],1)
        self.assertEqual(len(v["events"]),3)

if __name__=="__main__":
    try:unittest.main(verbosity=2)
    finally:tmp.cleanup()
