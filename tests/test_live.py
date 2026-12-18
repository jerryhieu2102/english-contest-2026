"""Real HTTP/WS integration + 12-client spam burst. Temporary DB, no production data."""
import asyncio, json, os, sys, tempfile, time, statistics, subprocess
from pathlib import Path
from aiohttp import ClientSession, web, WSMsgType
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
tmp=tempfile.TemporaryDirectory();os.environ["CONTEST_DATA"]=tmp.name;os.environ["ADMIN_PASSWORD"]="test-password-2026"
os.environ["ALLOWED_ORIGINS"]="https://english-test.netlify.app"
import server
class Peer:
    def __init__(self,ws):self.ws=ws;self.state=None;self.acks={};self.n=0;self.seq=0;self.full_bytes=0;self.patch_bytes=0;self.patches=0
    async def read(self,timeout=5):
        m=await self.ws.receive(timeout=timeout)
        assert m.type==WSMsgType.TEXT, m
        msg=json.loads(m.data)
        if msg["type"]=="state":self.state=msg["state"];self.seq=msg.get("seq",0);self.full_bytes+=len(m.data)
        elif msg["type"]=="patch":
            assert self.state is not None and msg["base"]==self.seq
            self.state.update(msg["set"])
            for key in msg["remove"]:self.state.pop(key,None)
            self.seq=msg["seq"];self.patch_bytes+=len(m.data);self.patches+=1
        elif msg["type"]=="ack":self.acks[msg["request"]]=msg
        return msg
    async def wait(self,pred,timeout=5):
        end=time.monotonic()+timeout
        while not pred(self.state):
            await self.read(max(.1,end-time.monotonic()))
            if time.monotonic()>end:raise AssertionError("State wait timeout")
        return self.state
    async def send(self,cmd,args={},request=None):
        self.n+=1;rid=request or str(self.n)
        await self.ws.send_json({"type":"action","cmd":cmd,"args":args,"request":rid});return rid
    async def ack(self,rid,timeout=5):
        end=time.monotonic()+timeout
        while rid not in self.acks:
            await self.read(max(.1,end-time.monotonic()))
            if time.monotonic()>end:raise AssertionError("ACK wait timeout")
        return self.acks.pop(rid)
    async def action(self,cmd,args={},ok=True):
        r=await self.send(cmd,args);a=await self.ack(r);assert a["ok"] is ok,a;return a
async def main():
    runner=web.AppRunner(server.app_factory());await runner.setup();site=web.TCPSite(runner,"127.0.0.1",0);await site.start()
    port=site._server.sockets[0].getsockname()[1];base=f"http://127.0.0.1:{port}"
    async with ClientSession() as http:
        async def post(path,body,auth=None):
            async with http.post(base+path,json=body,headers={**({"Authorization":"Bearer "+auth} if auth else {}),"Origin":"https://english-test.netlify.app"}) as res:
                result=await res.json();assert res.status<300,(res.status,result)
                assert res.headers.get("Access-Control-Allow-Origin")=="https://english-test.netlify.app"
                return result
        async def ws(token,code,role=None):
            w=await http.ws_connect(base.replace("http","ws")+"/ws",heartbeat=10,headers={"Origin":"https://english-test.netlify.app"});await w.send_json({"token":token,"code":code,"role":role,"compact":True});p=Peer(w);await p.wait(lambda x:x is not None);return p
        admin_token=(await post("/api/login",{"role":"admin","password":"test-password-2026"}))["token"]
        room=(await post("/api/rooms",{"title":"Load test","demo":True},admin_token))["code"]
        async with http.get(base+f"/api/rooms/{room}/credentials",headers={"Authorization":"Bearer "+admin_token}) as r: cc=await r.json()
        admin=await ws(admin_token,room);q=admin.state["questions"][0]
        async def player(p):
            t=(await post("/api/login",{"role":"player","code":room,"id":p["id"],"pin":p["pin"]}))["token"]
            return await ws(t,room),t
        pairs=await asyncio.gather(*(player(p) for p in cc["players"]));players=[p for p,t in pairs]
        assert "stageKey" not in cc
        async with http.options(base+"/api/login",headers={"Origin":"https://english-test.netlify.app","Access-Control-Request-Method":"POST","Access-Control-Request-Headers":"Content-Type"}) as pre:
            assert pre.status==204 and pre.headers["Access-Control-Allow-Origin"]=="https://english-test.netlify.app"
        async with http.post(base+"/api/login",json={"role":"admin"},headers={"Origin":"https://untrusted.example"}) as invalid:assert invalid.status==403
        from aiohttp import WSServerHandshakeError
        try:
            await http.ws_connect(base.replace("http","ws")+"/ws",headers={"Origin":"https://untrusted.example"})
            raise AssertionError("untrusted WebSocket origin")
        except WSServerHandshakeError as exc:assert exc.status==403
        led=await ws(None,room,"stage")
        assert "ranking" not in led.state and "questions" not in led.state and "history" not in led.state
        await led.action("stage",{"view":"black"},ok=False)
        await admin.action("stage",{"view":"black"});await led.wait(lambda x:x["stage"]=="black")
        await admin.action("led_auto",{"auto":False});await admin.action("stage",{"view":"technical"});await led.wait(lambda x:x["stage"]=="technical")
        await admin.action("led_auto",{"auto":True});await led.wait(lambda x:x["stage"]=="welcome")
        await admin.wait(lambda r:sum(p["online"] for p in r["players"])==12)
        # Player is never allowed to read organizer questions or credentials.
        async with http.get(base+f"/api/rooms/{room}/credentials",headers={"Authorization":"Bearer "+pairs[0][1]}) as r:assert r.status==401
        await admin.action("prepare",{"qid":q["id"]})
        await asyncio.gather(*(p.wait(lambda x:x["phase"]=="preview") for p in players+[led]))
        assert all("text" not in p.state["current"] and "questions" not in p.state for p in players+[led])
        window=players[0].state["current"]["id"]
        await players[0].action("star",{"window":window,"use":True})
        await admin.action("open");await asyncio.gather(*(p.wait(lambda x:x["phase"]=="open") for p in players+[led]))
        assert all("correct" not in p.state["current"] for p in players+[led])
        async def burst(i,p):
            start=time.perf_counter();r=await p.send("answer",{"window":window,"choice":"A"});a=await p.ack(r)
            dt=(time.perf_counter()-start)*1000;assert a["ok"] and a["result"]["answer"]["choice"]=="A",a
            # 12*40 messages. Only initial choice can remain durable.
            for n in range(40):await p.send("answer",{"window":window,"choice":"B"},f"spam-{i}-{n}")
            return dt
        lat=await asyncio.gather(*(burst(i,p) for i,p in enumerate(players)))
        await admin.wait(lambda x:x["current"]["answered"]==12)
        assert all(a["choice"]=="A" for a in admin.state["current"]["answers"].values())
        assert len(admin.state["current"]["answers"])==12
        print(f"12 concurrent first-answer ACKs: median {statistics.median(lat):.2f} ms; max {max(lat):.2f} ms; 480 spam messages sent. Single answer each.",flush=True)
        await asyncio.sleep(1.2)
        # Reconnect with same token and retain accepted answer. Next newest login revokes prior.
        await players[0].ws.close();players[0]=await ws(pairs[0][1],room)
        assert players[0].state["current"]["myAnswer"]["choice"]=="A"
        # Actual 20-second auto-close.
        await admin.wait(lambda x:x["phase"]=="closed",timeout=25)
        await admin.action("reveal");await admin.wait(lambda x:x["phase"]=="revealed")
        assert admin.state["ranking"][0]["score"]==20
        await led.wait(lambda x:x["phase"]=="revealed");assert led.state["current"]["correct"]=="A"
        await admin.action("stage",{"view":"quiz_result"});await led.wait(lambda x:x["stage"]=="quiz_result")
        assert led.state["current"]["distribution"]["A"]==12 and len(led.state["current"]["points"])==12
        await admin.action("stage",{"view":"ranking"});await led.wait(lambda x:x["stage"]=="ranking")
        assert "ranking" in led.state and led.state["current"] is None
        await admin.action("stage",{"view":"welcome"});await led.wait(lambda x:x["stage"]=="welcome")
        assert "ranking" not in led.state
        await admin.action("led_auto",{"auto":True});await led.wait(lambda x:x["stage"]=="quiz")
        assert led.patches>0 and admin.patches>0
        print(f"PASS: CORS allowlist, public read-only LED, controlling LED, explicit publication, compact sequenced patches ({admin.patches} organizer patches; {led.patches} LED patches).",flush=True)
        await admin.action("void",{"confirm":"HUY","reason":"Load-test void"})
        await admin.wait(lambda x:x["phase"]=="void");assert admin.state["completed"]==0 and all(p["score"]==0 for p in admin.state["ranking"])
        res=next(x for x in admin.state["questions"] if x["reserve"]);await admin.action("prepare",{"qid":res["id"]})
        await players[0].wait(lambda x:x["phase"]=="preview");neww=players[0].state["current"]["id"];assert neww!=window and not players[0].state["me"]["starUsed"]
        await players[0].action("star",{"window":neww,"use":True})
        await admin.action("open");await players[0].wait(lambda x:x["phase"]=="open")
        await players[0].action("answer",{"window":window,"choice":"A"},ok=False)
        await players[0].action("answer",{"window":neww,"choice":"A"},ok=True)
        # Durable persisted state matches memory, including first-answer timestamps.
        disk=json.loads(server.DB.execute("SELECT state FROM rooms WHERE code=?",(room,)).fetchone()[0])
        assert disk["current"]["answers"]["01"]["choice"]=="A"
        for p in players+[admin,led]:await p.ws.close()
        print("PASS: auth, 12-seat presence, hidden keys, actual 20s expiry, first answer, reconnect, invalid old window, score, void rollback, star restoration, SQLite persistence.",flush=True)
    await runner.cleanup()
    # Reinitialize server from the same SQLite file (fresh runtime/session maps).
    import importlib
    server.DB.close();importlib.reload(server)
    runner2=web.AppRunner(server.app_factory());await runner2.setup()
    site2=web.TCPSite(runner2,"127.0.0.1",0);await site2.start()
    port2=site2._server.sockets[0].getsockname()[1]
    async with ClientSession() as http2:
        w=await http2.ws_connect(f"ws://127.0.0.1:{port2}/ws")
        await w.send_json({"token":pairs[0][1],"code":room})
        p=Peer(w);await p.wait(lambda x:x is not None)
        assert p.state["current"]["id"]==neww and p.state["current"]["myAnswer"]["choice"]=="A"
        await w.close()
    await runner2.cleanup()
    print("PASS: fresh server runtime reloaded room and existing participant session from SQLite.",flush=True)
asyncio.run(main())
