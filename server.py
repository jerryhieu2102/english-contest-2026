#!/usr/bin/env python3
"""Single authoritative aiohttp process + durable SQLite WAL + persistent WebSocket."""
import asyncio, copy, hashlib, json, os, secrets, sqlite3, time, socket, csv, io, string
from pathlib import Path
from collections import defaultdict, deque
from aiohttp import web, WSMsgType
from urllib.parse import urlsplit
from engine import *
BASE=Path(__file__).resolve().parent
DATA=Path(os.environ.get("CONTEST_DATA",BASE/"data"));DATA.mkdir(parents=True,exist_ok=True,mode=0o700)
PORT=int(os.environ.get("PORT",8080))
ALLOWED_ORIGINS={x.strip().rstrip("/") for x in os.environ.get("ALLOWED_ORIGINS","").split(",") if x.strip()}
def origin_allowed(req):
    origin=req.headers.get("Origin")
    if not origin:return True  # native clients still need role credentials
    if origin in ALLOWED_ORIGINS:return True
    parsed=urlsplit(origin)
    return parsed.scheme in ("http","https") and parsed.netloc==req.host
# Monotonic time anchored to wall clock for durable deadlines; no clock changes during contest.
EPOCH=now_ms(); MONO=time.monotonic_ns()
def clock():return EPOCH+(time.monotonic_ns()-MONO)//1_000_000
def token(): return secrets.token_urlsafe(32)
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def pin():return secrets.choice('123456789')+''.join(secrets.choice(string.digits) for _ in range(7))
def make_code():return ''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(6))
DB=sqlite3.connect(DATA/"contest.sqlite",isolation_level=None)
DB.row_factory=sqlite3.Row
DB.execute("PRAGMA journal_mode=WAL");DB.execute("PRAGMA synchronous=FULL");DB.execute("PRAGMA busy_timeout=3000")
DB.executescript("""
CREATE TABLE IF NOT EXISTS rooms(code TEXT PRIMARY KEY, state TEXT NOT NULL, credentials TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, role TEXT NOT NULL, room TEXT, pid TEXT, expiry INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
""")
rooms={}; creds={}
for row in DB.execute("SELECT * FROM rooms"):
    rooms[row["code"]]=json.loads(row["state"]);rooms[row["code"]].setdefault("led",led_defaults());creds[row["code"]]=json.loads(row["credentials"])
if os.environ.get("RAILWAY_PROJECT_ID") and (not os.environ.get("ADMIN_PASSWORD") or not ALLOWED_ORIGINS):
    raise RuntimeError("Cloud setup requires ADMIN_PASSWORD and ALLOWED_ORIGINS.")
admin_path=DATA/"admin-password.txt"
if not admin_path.exists():
    admin_path.write_text(os.environ.get("ADMIN_PASSWORD") or token()[:20],encoding="utf-8")
    try:admin_path.chmod(0o600)
    except OSError:pass
ADMIN=os.environ.get("ADMIN_PASSWORD") or admin_path.read_text().strip()
if len(ADMIN)<12:raise RuntimeError("ADMIN_PASSWORD must be >=12 characters.")
def save_room(r,credentials=None):
    code=r["code"]
    credentials=credentials if credentials is not None else creds[code]
    # A single atomic UPDATE is committed before ACK; state/credentials are never served from an incomplete transaction.
    DB.execute("INSERT INTO rooms(code,state,credentials) VALUES(?,?,?) ON CONFLICT(code) DO UPDATE SET state=excluded.state,credentials=excluded.credentials",(code,json.dumps(r,ensure_ascii=False,separators=(',',':')),json.dumps(credentials)))
    rooms[code]=r;creds[code]=credentials
def new_session(role,room=None,pid=None):
    t=token(); DB.execute("INSERT INTO sessions VALUES(?,?,?,?,?)",(digest(t),role,room,pid,clock()+7*86400000));return t
def get_session(t):
    if not isinstance(t,str) or len(t)>150:return None
    row=DB.execute("SELECT role,room,pid FROM sessions WHERE token=? AND expiry>?",(digest(t),clock())).fetchone()
    return dict(row) if row else None
def auth(req,role):
    s=get_session(req.headers.get("Authorization","").removeprefix("Bearer "))
    if not s or s["role"]!=role:raise web.HTTPUnauthorized(text="Đăng nhập lại.")
    return s
def new_creds():
    pins={}
    for i in range(1,13):
        v=pin()
        while v in pins.values():v=pin()
        pins[f"{i:02}"]=v
    return {"pins":pins}
def response(obj,status=200):return web.json_response(obj,status=status,dumps=lambda o:json.dumps(o,ensure_ascii=False,separators=(',',':')))
def error(msg,status=400):return response({"error":msg},status)
async def read_json(req):
    try:
        v=await req.json()
        if not isinstance(v,dict):raise ValueError()
        return v
    except Exception:raise web.HTTPBadRequest(text="JSON không hợp lệ.")
# Rate limiting with bounded maps. No global room lock or waiting on network while accepting answers.
attempts=defaultdict(deque)
def allowed(key,limit=12,period=60):
    now=time.monotonic(); q=attempts[key]
    while q and q[0]<now-period:q.popleft()
    if len(q)>=limit:return False
    q.append(now);return True
def ip(req):return req.remote or "unknown"
clients=defaultdict(set); by_player={}; broadcast_pending={}; broadcast_tasks=set()
class Client:
    def __init__(self,ws,s,code,session,compact=False):
        self.ws=ws;self.role=s["role"];self.pid=s["pid"];self.code=code;self.session=session
        self.queue=asyncio.Queue(maxsize=32);self.latest=None;self.signal=asyncio.Event();self.recent=deque();self.spam=0;self.compact=compact;self.last_state=None;self.seq=0;self.force_full=True;self.rtt=None;self.last_ping=clock()
    def send(self,msg):
        if self.ws.closed:return
        try:self.queue.put_nowait(msg);self.signal.set()
        except asyncio.QueueFull:asyncio.create_task(self.ws.close(code=1013,message=b"Slow client; reconnect"))
    def snap(self,obj):
        self.latest=obj;self.signal.set()
    async def writer(self):
        try:
            while not self.ws.closed:
                await self.signal.wait();self.signal.clear()
                # ACKs take priority; snapshots are coalesced (not queued).
                while not self.queue.empty():
                    await asyncio.wait_for(self.ws.send_json(self.queue.get_nowait(),dumps=lambda x:json.dumps(x,ensure_ascii=False,separators=(',',':'))),2)
                if self.latest is not None:
                    v=self.latest;self.latest=None
                    if self.compact:
                        cur=v["state"];self.seq+=1
                        full={"type":"state","state":cur,"seq":self.seq}
                        patch={"type":"patch","base":self.seq-1,"seq":self.seq,"set":{k:x for k,x in cur.items() if self.last_state is None or self.last_state.get(k)!=x},"remove":[k for k in (self.last_state or {}) if k not in cur]}
                        payload=full if self.force_full or self.last_state is None else patch
                        self.force_full=False
                        await asyncio.wait_for(self.ws.send_json(payload,dumps=lambda x:json.dumps(x,ensure_ascii=False,separators=(',',':'))),2)
                        self.last_state=cur
                    else:await asyncio.wait_for(self.ws.send_json(v,dumps=lambda x:json.dumps(x,ensure_ascii=False,separators=(',',':'))),2)
        except (asyncio.TimeoutError,ConnectionError,RuntimeError):
            if not self.ws.closed:await self.ws.close(code=1013,message=b"Writer stalled; reconnect")
    def accept_rate(self):
        t=time.monotonic()
        while self.recent and self.recent[0]<t-1:self.recent.popleft()
        self.recent.append(t)
        return len(self.recent)<=15
def online(code):return {c.pid for c in clients[code] if c.role=="player" and not c.ws.closed}
def send_snap(c):
    if c.code in rooms:
        c.snap({"type":"state","state":snapshot(rooms[c.code],c.role,c.pid,online(c.code),clock())})
def broadcast(code,instant=False):
    # A burst of 12 first answers causes at most one per-client snapshot every 25ms.
    # Phase transitions immediately enqueue current snapshots; answer bursts get a 16ms coalescing window.
    if instant:
        previous=broadcast_pending.pop(code,None)
        if previous:previous.cancel()
        for c in list(clients[code]):send_snap(c)
        return
    if code in broadcast_pending:return
    async def worker():
        await asyncio.sleep(.016)
        broadcast_pending.pop(code,None)
        for c in list(clients[code]):send_snap(c)
    task=asyncio.create_task(worker());broadcast_pending[code]=task;broadcast_tasks.add(task);task.add_done_callback(broadcast_tasks.discard)
def advance(code,t):
    r=rooms[code];c=r["current"];tie=r["tie"]["window"];tm=r["debate"]["timer"]
    if not ((r["phase"]=="open" and c["deadline"]<=t) or (tie and tie["deadline"]<=t) or (tm and tm["status"]=="running" and tm["end"]<=t)):return r
    work=copy.deepcopy(r)
    if expire(work,t):
        work["version"]+=1;save_room(work);broadcast(code,True);return work
    return r
async def login(req):
    if not allowed(("login",ip(req)),80,60):return error("Quá nhiều lần đăng nhập. Chờ 60 giây.",429)
    body=await read_json(req);role=body.get("role")
    if role=="admin":
        if not allowed(("admin",ip(req)),8,60):return error("Quá nhiều lần đăng nhập BTC.",429)
        pw=body.get("password")
        if not isinstance(pw,str) or not secrets.compare_digest(pw,ADMIN):return error("Mật khẩu không đúng.",401)
        return response({"token":new_session("admin"),"role":"admin"})
    code=str(body.get("code","")).upper().strip();r=rooms.get(code)
    if not r:return error("Mã phòng không tồn tại.",404)
    cc=creds[code]
    if role=="stage":
        # Public LED does not create persisted sessions or obtain a token.
        return response({"code":code,"role":"stage","public":True})
    if role=="player":
        pid=str(body.get("id","")).strip().zfill(2);pw=body.get("pin")
        if not allowed(("player",ip(req),code,pid),8,60):return error("Quá nhiều lần thử PIN. Đợi 60 giây.",429)
        if pid not in cc["pins"] or not isinstance(pw,str) or not secrets.compare_digest(pw,cc["pins"][pid]):return error("Mã thí sinh hoặc PIN không đúng.",401)
        # One credential per seat; newest login revokes former session; same token can safely reconnect.
        DB.execute("DELETE FROM sessions WHERE room=? AND pid=? AND role='player'",(code,pid))
        previous=by_player.get((code,pid))
        if previous:await previous.ws.close(code=4001,message=b"Seat signed in elsewhere")
        return response({"token":new_session("player",code,pid),"code":code,"role":"player","id":pid})
    return error("Vai trò không hợp lệ.")
async def logout_api(req):
    tok=req.headers.get("Authorization","").removeprefix("Bearer ")
    if get_session(tok):
        DB.execute("DELETE FROM sessions WHERE token=?",(digest(tok),))
        for group in list(clients.values()):
            for client in list(group):
                if client.session and secrets.compare_digest(client.session,tok):await client.ws.close(code=1000,message=b"Logout")
    return response({"ok":True})
async def list_rooms(req):
    auth(req,"admin")
    return response({"rooms":[{"code":r["code"],"title":r["title"],"demo":r["demo"],"phase":r["phase"],"completed":len(active_history(r)),"created":r["created"]} for r in sorted(rooms.values(),key=lambda r:-r["created"])]})
async def create_room(req):
    auth(req,"admin"); b=await read_json(req)
    title=str(b.get("title") or "Vòng chung kết 2026")[:160].strip()
    if len(rooms)>=100:return error("Đã đạt giới hạn 100 phòng.")
    code=make_code()
    while code in rooms:code=make_code()
    r=fresh_room(code,title,b.get("demo") is True);save_room(r,new_creds())
    return response({"code":code},201)
def req_code(req):
    code=req.match_info["code"].upper()
    if code not in rooms:raise web.HTTPNotFound(text="Không tìm thấy phòng.")
    return code
async def credentials(req):
    auth(req,"admin");code=req_code(req)
    return response({"players":[{**p,"pin":creds[code]["pins"][p["id"]]} for p in rooms[code]["players"]]})
async def rotate_pin(req):
    auth(req,"admin");code=req_code(req);b=await read_json(req);pid=b.get("id")
    if pid not in creds[code]["pins"]:return error("Mã ghế không đúng.")
    if rooms[code]["phase"]=="open":return error("Không đổi PIN trong câu đang mở.")
    cc=copy.deepcopy(creds[code]);v=pin()
    while v in cc["pins"].values():v=pin()
    cc["pins"][pid]=v;r=copy.deepcopy(rooms[code]);r["version"]+=1;log(r,"BTC","pin_rotate",f"Đổi PIN ghế {pid}",clock());save_room(r,cc)
    DB.execute("DELETE FROM sessions WHERE room=? AND pid=? AND role='player'",(code,pid))
    c=by_player.get((code,pid))
    if c:await c.ws.close(code=4001,message=b"PIN changed")
    broadcast(code);return response({"pin":cc["pins"][pid]})
async def export_room(req):
    auth(req,"admin");code=req_code(req);r=rooms[code]
    if req.query.get("format")=="json":
        txt=json.dumps(r,ensure_ascii=False,indent=2);ct="application/json";ext="json"
    else:
        out=io.StringIO(); w=csv.writer(out)
        def safe(x):
            return "'"+x if isinstance(x,str) and x[:1] in ("=","+","-","@","\t","\r") else x
        w.writerow(["Mã","Họ tên","Bảng","Đơn vị","Điểm trắc nghiệm","Top 4","Điểm tranh biện","Số BGK","Hạng chung cuộc"])
        dr=debate_results(r)
        for p in ranking(r):
            row=next((x for x in dr if x["id"]==p["id"]),None)
            w.writerow([safe(p["id"]),safe(p["name"]),p["group"],safe(p["unit"]),p["score"],"Có" if p["id"] in r["qualified"] else "Không",row["mean"] if row else "",row["count"] if row else "",dr.index(row)+1 if row and r["debate"]["debateDone"] else ""])
        txt="\ufeff"+out.getvalue();ct="text/csv";ext="csv"
    return web.Response(text=txt,content_type=ct,headers={"Content-Disposition":f'attachment; filename="results-{code}.{ext}"'})
async def ws_handler(req):
    # Browser same-origin restriction; no tokens in query/log URLs.
    if not origin_allowed(req):return error("Origin không hợp lệ. Kiểm tra ALLOWED_ORIGINS.",403)
    if not allowed(("ws",ip(req)),600,60):return error("Quá nhiều kết nối.",429)
    ws=web.WebSocketResponse(heartbeat=15,max_msg_size=262144,compress=False,receive_timeout=90)
    await ws.prepare(req);c=None;writer=None
    try:
        first=await ws.receive(timeout=8)
        if first.type!=WSMsgType.TEXT: return ws
        try:m=json.loads(first.data)
        except Exception:return ws
        if not isinstance(m,dict):return ws
        code=str(m.get("code","")).upper().strip()
        public_led=m.get("role")=="stage" and not m.get("token")
        s={"role":"stage","room":code,"pid":None} if public_led else get_session(m.get("token"))
        if not s or code not in rooms or (s["role"]!="admin" and s["room"]!=code):
            await ws.send_json({"type":"auth_error","message":"Phiên đăng nhập không hợp lệ."});return ws
        # Public viewers cannot exhaust protected contestant/admin capacity.
        if s["role"]=="stage" and sum(x.role=="stage" and not x.ws.closed for x in clients[code])>=12:
            await ws.send_json({"type":"auth_error","message":"Đã đủ 12 kết nối LED công khai."});return ws
        if s["role"]=="admin" and sum(x.role=="admin" and not x.ws.closed for x in clients[code])>=8:
            await ws.send_json({"type":"auth_error","message":"Đã đủ 8 kết nối BTC."});return ws
        c=Client(ws,s,code,m.get("token") or "",m.get("compact") is True)
        if c.role=="player":
            old=by_player.get((code,c.pid))
            if old and old is not c:await old.ws.close(code=4001,message=b"Another connection opened")
            by_player[(code,c.pid)]=c
        clients[code].add(c);writer=asyncio.create_task(c.writer());advance(code,clock());send_snap(c);broadcast(code)
        async for incoming in ws:
            t=clock() # capture at server receive before processing; monotonic, authoritative
            if incoming.type!=WSMsgType.TEXT:continue
            if c.role!="admin" and len(incoming.data)>4096:
                await ws.close(code=1009,message=b"Message too large");break
            if not c.accept_rate():
                c.spam+=1
                if c.spam>60:await ws.close(code=1008,message=b"Rate limit");break
                continue
            c.spam=max(0,c.spam-1)
            try:
                m=json.loads(incoming.data)
                if not isinstance(m,dict):continue
                if m.get("type")=="ping":
                    c.last_ping=t
                    measured=m.get("rtt")
                    if type(measured) in (int,float) and 0<=measured<=30000:c.rtt=round(measured)
                    c.send({"type":"pong","clientTime":m.get("clientTime"),"serverTime":t});continue
                if m.get("type")=="sync":
                    c.force_full=True;send_snap(c);continue
                rid=str(m.get("request",""))[:80]
                if m.get("type")!="action":continue
                if c.role=="stage":raise RuleError("Màn hình LED chỉ đọc.")
                # Old connection cannot act once revoked/replaced.
                if c.role=="player" and by_player.get((code,c.pid)) is not c:raise RuleError("Phiên đã bị thay thế.")
                if not get_session(c.session):raise RuleError("Phiên đã hết hạn.")
                args=m.get("args",{});require(isinstance(args,dict),"Dữ liệu không hợp lệ.")
                cmd=m.get("cmd");require(isinstance(cmd,str),"Lệnh không hợp lệ.")
                r=advance(code,t)
                # Idempotent duplicate ACK fast path avoids disk writes and broadcasts.
                cr=r["current"]
                if c.role=="player" and cr and args.get("window")==cr["id"] and cmd=="answer" and c.pid in cr["answers"]:
                    c.send({"type":"ack","request":rid,"cmd":cmd,"ok":True,"result":{"duplicate":True,"answer":cr["answers"][c.pid]}});continue
                if c.role=="player" and cr and r["phase"]=="preview" and args.get("window")==cr["id"] and cmd=="star" and c.pid in cr["stars"]:
                    c.send({"type":"ack","request":rid,"cmd":cmd,"ok":True,"result":{"duplicate":True,"star":True}});continue
                work=copy.deepcopy(r); result=action(work,c.role,c.pid,cmd,args,t)
                work["version"]+=1;save_room(work)
                c.send({"type":"ack","request":rid,"cmd":cmd,"ok":True,"result":result,"version":work["version"]})
                broadcast(code,cmd in ("open","prepare","void","reveal","tie_start","tie_judge","qualify","draw","debate_timer","stage","led_auto","led_message","led_break","finish"))
            except RuleError as e:c.send({"type":"ack","request":str(m.get("request",""))[:80],"cmd":m.get("cmd"),"ok":False,"error":str(e)})
            except (TypeError,ValueError,KeyError,AttributeError):c.send({"type":"ack","request":str(m.get("request",""))[:80] if isinstance(m,dict) else "","ok":False,"error":"Dữ liệu không hợp lệ."})
            except sqlite3.Error:c.send({"type":"ack","request":str(m.get("request",""))[:80],"ok":False,"error":"Lỗi lưu máy chủ. BTC cần kiểm tra; chưa xác nhận thao tác."})
    except (asyncio.TimeoutError,ConnectionError):pass
    finally:
        if c:
            clients[c.code].discard(c)
            if c.role=="player" and by_player.get((c.code,c.pid)) is c:by_player.pop((c.code,c.pid),None)
            broadcast(c.code)
        if writer:writer.cancel();await asyncio.gather(writer,return_exceptions=True)
        await ws.close()
    return ws
async def tick(app):
    last_net=0
    try:
        while True:
            await asyncio.sleep(.025);t=clock()
            if t-last_net>=2000:
                last_net=t
                for code, group in list(clients.items()):
                    if not group:continue
                    seats={c.pid:{"rtt":c.rtt,"pingAge":max(0,t-c.last_ping),"queued":c.queue.qsize()} for c in group if c.role=="player" and not c.ws.closed}
                    for c in list(group):
                        if c.role=="admin":c.send({"type":"network","seats":seats,"stageCount":sum(v.role=="stage" and not v.ws.closed for v in group),"serverTime":t})
            for code,r in list(rooms.items()):
                c=r["current"];tie=r["tie"]["window"];tm=r["debate"]["timer"]
                if (r["phase"]=="open" and c["deadline"]<=t) or (tie and tie["deadline"]<=t) or (tm and tm["status"]=="running" and tm["end"]<=t):advance(code,t)
            if t%60000<50:
                for k,q in list(attempts.items()):
                    if not q or time.monotonic()-q[-1]>180:attempts.pop(k,None)
    except asyncio.CancelledError:pass
async def start(app):app["tick_task"]=asyncio.create_task(tick(app))
async def stop(app):
    app["tick_task"].cancel();await app["tick_task"]
    for group in clients.values():
        for c in list(group):await c.ws.close(code=1001,message=b"Server restart")
@web.middleware
async def security(req,handler):
    is_api=req.path.startswith("/api/") or req.path=="/health"
    origin=req.headers.get("Origin")
    if is_api and origin and not origin_allowed(req):return error("Origin không được phép. Cấu hình ALLOWED_ORIGINS.",403)
    if is_api and req.method=="OPTIONS":
        resp=web.Response(status=204)
    else:
        try:resp=await handler(req)
        except web.HTTPException as e:resp=e
    if not resp.prepared:
        if is_api and origin and origin_allowed(req):
            resp.headers.update({"Access-Control-Allow-Origin":origin,"Vary":"Origin","Access-Control-Allow-Methods":"GET, POST, OPTIONS","Access-Control-Allow-Headers":"Content-Type, Authorization","Access-Control-Max-Age":"3600"})
        resp.headers.update({"X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY","Referrer-Policy":"no-referrer","Permissions-Policy":"camera=(), microphone=(), geolocation=()","Cache-Control":"no-store","Content-Security-Policy":"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; media-src 'self'; connect-src 'self' ws: wss:; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"})
    return resp
async def index(req):return web.FileResponse(BASE/"public"/"index.html")
async def health(req):return response({"status":"ok","serverTime":clock()})
def app_factory():
    app=web.Application(client_max_size=512*1024,middlewares=[security])
    app.router.add_route("OPTIONS","/api/{tail:.*}",health)
    app.router.add_route("OPTIONS","/health",health)
    app.add_routes([web.get("/",index),web.get("/organizer",index),web.get("/contestant",index),web.get("/stage",index),web.get("/health",health),web.post("/api/login",login),web.post("/api/logout",logout_api),web.get("/api/rooms",list_rooms),web.post("/api/rooms",create_room),web.get("/api/rooms/{code}/credentials",credentials),web.post("/api/rooms/{code}/pin",rotate_pin),web.get("/api/rooms/{code}/export",export_room),web.get("/ws",ws_handler),web.static("/static",BASE/"public",show_index=False)])
    app.on_startup.append(start);app.on_cleanup.append(stop);return app
if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description="Hội thi tiếng Anh 2026")
    parser.add_argument("--port",type=int,default=PORT);parser.add_argument("--host",default=os.environ.get("HOST","0.0.0.0"));parser.add_argument("--strictPort",action="store_true")
    cli=parser.parse_args()
    print("\n=== HỘI THI TIẾNG ANH • CHUNG KẾT 2026 ===",flush=True)
    print(f"BTC: http://localhost:{cli.port}/organizer\nLưu dữ liệu: {DATA}",flush=True)
    if not os.environ.get("ADMIN_PASSWORD"):print(f"Mật khẩu BTC (chỉ máy chủ LAN): {ADMIN}",flush=True)
    else:print("Mật khẩu BTC đã cấu hình qua biến môi trường.",flush=True)
    print(f"Thí sinh LAN: http://<IP-may-chu>:{cli.port}/contestant (xem ipconfig/hostname -I)",flush=True)
    web.run_app(app_factory(),host=cli.host,port=cli.port,access_log=None)
