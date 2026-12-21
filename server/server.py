"""A1 single-device WSGI application. Bind to loopback behind TLS."""
import base64
import hmac
import json
import os
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path

DEVICE = os.environ.get("A1_DEVICE", "ESP32_001")
DB = os.environ.get("A1_DB", "a1.sqlite3")
TOKEN = os.environ["A1_TOKEN"]
PASSWORD = os.environ["A1_PASSWORD"]
if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", DEVICE):
    raise RuntimeError("Invalid device name")
if not re.fullmatch(r"[a-f0-9]{64}", TOKEN) or len(PASSWORD)<16 or PASSWORD==TOKEN:
    raise RuntimeError("Use a 64-character lowercase hex token and a separate viewer password")
AUTH = ("Bearer "+TOKEN).encode()
VIEW = b"Basic "+base64.b64encode(("viewer:"+PASSWORD).encode())
PAGE = Path(__file__).with_name("dashboard.html").read_bytes()

with closing(sqlite3.connect(DB,timeout=5)) as db:
    db.executescript("""
      PRAGMA journal_mode=WAL;
      CREATE TABLE IF NOT EXISTS boots(
        id INTEGER PRIMARY KEY, device TEXT, boot TEXT, uptime_ms INTEGER,
        display_count INTEGER, last_seen_ms INTEGER, UNIQUE(device,boot));
      CREATE TABLE IF NOT EXISTS events(
        session_id INTEGER REFERENCES boots(id), seq INTEGER,
        uptime_ms INTEGER, triggered_at_ms INTEGER, distance_mm INTEGER,
        time_source TEXT, source TEXT, received_ms INTEGER,
        PRIMARY KEY(session_id,seq));
    """)

def valid(p):
    if not isinstance(p,dict) or p.get("device_id")!=DEVICE: return False
    if type(p.get("boot_id")) is not str or not re.fullmatch("[0-9a-f]{16}",p["boot_id"]): return False
    def num(k,a,b):
        v=p.get(k)
        return type(v) is int and a<=v<=b
    if not num("uptime_ms",0,10**13) or not num("display_count",0,4294967295):return False
    base={"device_id","boot_id","kind","uptime_ms","display_count"}
    if p.get("kind")=="heartbeat":return set(p)==base
    return (p.get("kind")=="display" and p["display_count"]>0 and
        set(p)==base|{"distance_mm","triggered_at_ms","source","time_source"} and
        num("distance_mm",20,4000) and num("triggered_at_ms",1700000000000,4102444800000)
        and p["source"] in ("pir","manual") and p["time_source"] in ("ntp","estimated"))

def receive(db,p,now):
    boot=p["boot_id"]
    ms,n=p["uptime_ms"],p["display_count"]
    db.execute("BEGIN IMMEDIATE")
    with db:
        db.execute("""INSERT OR IGNORE INTO boots(device,boot,uptime_ms,display_count,last_seen_ms)
                      VALUES(?,?,?,?,?)""",(DEVICE,boot,ms,n,now))
        sid=db.execute("SELECT id FROM boots WHERE device=? AND boot=?",(DEVICE,boot)).fetchone()[0]
        if p["kind"]=="display":
            row=(sid,n,ms,p["triggered_at_ms"],p["distance_mm"],p["time_source"],p["source"])
            old=db.execute("""SELECT session_id,seq,uptime_ms,triggered_at_ms,distance_mm,time_source,source
                              FROM events WHERE session_id=? AND seq=?""",(sid,n)).fetchone()
            if old:
                if tuple(old)!=row:return 409,{"error":"event_id_conflict"}
                return 200,{"ok":True,"duplicate":True}
            db.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?)",row+(now,))
        db.execute("""UPDATE boots SET uptime_ms=max(uptime_ms,?),
                    display_count=max(display_count,?),last_seen_ms=? WHERE id=?""",(ms,n,now,sid))
    return 200,{"ok":True,"duplicate":False}

def status(db,now):
    db.execute("BEGIN")
    row=db.execute("SELECT * FROM boots WHERE device=? ORDER BY id DESC LIMIT 1",(DEVICE,)).fetchone()
    if not row:return {"device":DEVICE,"current":None,"events":[]}
    current=dict(row)
    current["age_s"]=max(0,(now-row["last_seen_ms"])//1000)
    current["stored"]=db.execute("SELECT count(*) FROM events WHERE session_id=?",(row["id"],)).fetchone()[0]
    events=db.execute("""SELECT b.boot,e.seq,e.uptime_ms,e.triggered_at_ms,e.distance_mm,
       e.source,e.time_source,e.received_ms FROM boots b JOIN events e ON b.id=e.session_id
       WHERE b.device=? ORDER BY b.id DESC,e.seq DESC LIMIT 100""",(DEVICE,))
    return {"device":DEVICE,"current":current,"events":[dict(e) for e in events]}

def app(env,start):
    def reply(code,data,challenge=False):
        body=data if isinstance(data,bytes) else json.dumps(data,separators=(",",":")).encode()
        kind="text/html; charset=utf-8" if isinstance(data,bytes) else "application/json"
        hdr=[("Content-Type",kind),("Content-Length",str(len(body))),("Cache-Control","no-store"),
             ("X-Frame-Options","DENY"),("X-Content-Type-Options","nosniff")]
        if challenge:hdr.append(("WWW-Authenticate",'Basic realm="A1 viewer"'))
        from http import HTTPStatus
        start(str(code)+" "+HTTPStatus(code).phrase,hdr)
        return [body]
    path=env["PATH_INFO"]
    method=env["REQUEST_METHOD"]
    if (method,path)==("GET","/health"):return reply(200,{"ok":True})
    ingest=path=="/api/v1/report" and method=="POST"
    if not ingest and (path not in ("/","/api/v1/status") or method!="GET"):
        return reply(404,{"error":"route"})
    if not hmac.compare_digest(env.get("HTTP_AUTHORIZATION","").encode(),AUTH if ingest else VIEW):
        return reply(401,{"error":"unauthorized"},not ingest)
    if path=="/":return reply(200,PAGE)
    if ingest:
        if env.get("CONTENT_TYPE","").split(";")[0].strip().lower()!="application/json":
            return reply(415,{"error":"json_required"})
        try:
            size=int(env.get("CONTENT_LENGTH") or "0")
            if not 0<size<=2048:return reply(413,{"error":"body_size"})
            p=json.loads(env["wsgi.input"].read(size))
            if not valid(p):return reply(422,{"error":"invalid_report"})
        except (ValueError,RecursionError):
            return reply(400,{"error":"bad_json"})
    now=time.time_ns()//1000000
    try:
        with closing(sqlite3.connect(DB,timeout=5)) as db:
            db.row_factory=sqlite3.Row
            if ingest:return reply(*receive(db,p,now))
            return reply(200,status(db,now))
    except sqlite3.Error:
        return reply(503,{"error":"database_unavailable"})
