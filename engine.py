"""Authoritative contest rules. No browser timestamps or client-supplied points."""
import copy, secrets, random, time, uuid
from collections import Counter

CATEGORIES = [
    ("english", "Kiến thức tiếng Anh", 3),
    ("culture", "Lịch sử, văn hóa", 4),
    ("city", "Lịch sử, thành tựu văn hóa, xã hội TP.HCM", 3),
    ("international", "Đối ngoại và thời sự", 3),
    ("law", "Pháp luật và thanh niên", 3),
    ("youth", "Đoàn, Hội, Đội", 4),
]
CAT = {k: n for k,n,_ in CATEGORIES}
CAPS = [35,25,25,15]
LETTERS = "ABCD"
# All public screens are explicitly allowlisted. Automatic screen selection never affects scoring.
LED_VIEWS = {
    "welcome","agenda","roster","group_a","group_b","group_c",
    "rules","scoring","star_rules","quiz","quiz_intro","quiz_wait","quiz_result","quiz_points",
    "ranking","ranking_a","ranking_b","ranking_c","top4","tie_rules","tie",
    "debate_rules","debate_scoring","draw","debate_match","debate",
    "judge_wait","final","podium","thanks","break","announcement","technical","black"
}
def led_defaults():
    return {"auto":True,"title":"","message":"","breakEnd":None,"breakDuration":0}
def auto_stage(r,view):
    if r.get("led",{}).get("auto",True):r["stage"]=view
def stage_allowed(r,view):
    phase=r["phase"];d=r["debate"]
    if view in ("quiz_result","quiz_points"):return phase=="revealed" and bool(r["current"])
    if view=="top4":return len(r["qualified"])==4
    if view=="tie":return phase=="tie"
    if view in ("draw","debate_match","debate","judge_wait"):return bool(d["matches"])
    if view in ("final","podium"):return d["debateDone"]
    return view in LED_VIEWS
class RuleError(Exception): pass
def require(ok, msg):
    if not ok: raise RuleError(msg)
def uid(): return uuid.uuid4().hex
def now_ms(): return time.time_ns()//1_000_000
def strval(v, n=300):
    require(isinstance(v,str), "Dữ liệu không hợp lệ.")
    return v.strip()[:n]
def points(ms):
    return 10 if ms <= 5000 else 8 if ms <= 10000 else 6 if ms <= 15000 else 4
def question_score(answer, correct, star):
    if not answer: return 0
    return points(answer["elapsed"])*(2 if star else 1) if answer["choice"]==correct else -5 if star else 0
def fresh_room(code, title, demo=False):
    return {"code":code,"title":title,"demo":demo,"version":0,"created":now_ms(),
            "players":[{"id":f"{i:02}","name":f"Thí sinh {i:02}","group":"ABC"[(i-1)//4],"unit":""} for i in range(1,13)],
            "questions":demo_questions() if demo else [],"history":[],"current":None,"stage":"welcome","led":led_defaults(),"phase":"lobby",
            "tie":{"winners":[],"window":None,"candidate":None,"excluded":[],"round":0,"prompt":"","last":None},
            "qualified":[],"debate":{"topics":[],"matches":[],"match":0,"turn":0,"timer":None,"judges":[],"scores":{},"qa":{},"manualOrder":[],"debateDone":False},
            "logs":[]}
def demo_questions():
    prompts=[
      ("english","Choose the correct past tense of ‘go’.","went","goes","gone","going","A"),
      ("culture","Which word refers to a traditional story?","equation","legend","machine","receipt","B"),
      ("city","Which word describes a very large city?","village","forest","metropolis","island","C"),
      ("international","What does ‘cooperation’ mean?","working against others","working alone","avoiding contact","working together","D"),
      ("law","Which term means a rule made by a governing authority?","law","novel","map","recipe","A"),
      ("youth","Which activity is an example of volunteering?","sleeping","helping at a community clean-up","buying a phone","watching a film","B"),
      ("english","Select the correctly spelled word.","enviroment","environmant","environment","envirenment","C"),
      ("culture","Which is a form of performing art?","a calculator","a bridge","a dictionary","dance","D"),
      ("city","Which service helps people travel within a city?","public transport","farming alone","satellite orbit","deep-sea fishing","A"),
      ("international","A ‘bilateral’ agreement involves how many parties?","one","two","three","none","B"),
      ("law","Which word means a person's legal entitlement?","painting","journey","right","weather","C"),
      ("youth","What is teamwork based on?","isolating members","hiding information","ignoring goals","shared effort","D"),
      ("english","Choose the correct sentence.","She has finished her work.","She have finished her work.","She has finish her work.","She having finished work.","A"),
      ("culture","What is an archive used for?","cooking food","preserving records","playing sports","washing clothes","B"),
      ("city","What does ‘urban’ refer to?","mountains only","oceans","cities","planets","C"),
      ("international","Which word describes discussion aimed at reaching agreement?","celebration","decoration","migration","negotiation","D"),
      ("law","What is a responsibility?","a duty","a color","a musical instrument","a season","A"),
      ("youth","Which skill helps resolve disagreements respectfully?","shouting","active listening","interrupting","avoiding all discussion","B"),
      ("culture","Which object is usually displayed in a museum?","a bus ticket only","a password","a historical artifact","a battery charger only","C"),
      ("youth","Which approach supports an inclusive community?","excluding newcomers","ignoring accessibility","discouraging participation","welcoming diverse participants","D"),
      ("english","Choose a synonym for ‘assist’.","help","delay","stop","lose","A"),
      ("culture","What is heritage?","a weather report","traditions passed down through generations","a shopping list","a bus timetable","B"),
      ("city","Which place commonly houses books for public use?","stadium","airport","library","factory","C")]
    return [{"id":uid(),"category":q[0],"text":q[1],"options":list(q[2:6]),"correct":q[6],"reserve":i>=20,"note":"CÂU DIỄN TẬP - không phải đề chính thức"} for i,q in enumerate(prompts)]
def validated_questions(raw):
    require(isinstance(raw,list) and len(raw)<=100,"Danh sách câu hỏi tối đa 100 câu.")
    result=[]
    for row in raw:
        require(isinstance(row,dict),"Câu hỏi phải là đối tượng.")
        cat=row.get("category"); require(cat in CAT,"Nhóm nội dung không hợp lệ.")
        opts=row.get("options"); require(isinstance(opts,list) and len(opts)==4,"Mỗi câu phải có 4 lựa chọn.")
        opts=[strval(o,1000) for o in opts]; require(all(opts),"Không được bỏ trống đáp án.")
        txt=strval(row.get("text"),4000); require(txt,"Không được bỏ trống câu hỏi.")
        correct=strval(row.get("correct"),1).upper(); require(correct in list(LETTERS),"Đáp án đúng phải là A/B/C/D.")
        result.append({"id":uid(),"category":cat,"text":txt,"options":opts,"correct":correct,"reserve":row.get("reserve") is True,"note":strval(row.get("note",""),1000)})
    return result
def active_history(r): return [x for x in r["history"] if not x.get("void")]
def scores(r):
    vals={p["id"]:0 for p in r["players"]}
    for h in active_history(r):
        for k,v in h["scores"].items(): vals[k]+=v
    return vals
def ranking(r):
    s=scores(r); return sorted([{**p,"score":s[p["id"]]} for p in r["players"]],key=lambda p:(-p["score"],p["id"]))
def star_used(r,k):
    return any(k in x["stars"] for x in active_history(r))
def cutoff(r):
    board=ranking(r); score=board[3]["score"]
    guaranteed=[p["id"] for p in board if p["score"]>score]
    tied=[p["id"] for p in board if p["score"]==score]
    return guaranteed,tied,4-len(guaranteed)
def debate_results(r):
    d=r["debate"]; quiz=scores(r); results=[]
    for id in r["qualified"]:
        vs=[sum(s[id]) for s in d["scores"].values() if id in s]
        results.append({"id":id,"mean":round(sum(vs)/len(vs),6) if vs else None,"count":len(vs),"quiz":quiz[id]})
    order=d["manualOrder"]
    return sorted(results,key=lambda a:(a["mean"] is None,-(a["mean"] or 0),-a["quiz"],order.index(a["id"]) if a["id"] in order else 99,a["id"]))
def quiz_bank_ok(r):
    qs=r["questions"]; c=Counter(x["category"] for x in qs if not x["reserve"])
    return sum(c.values())==20 and sum(q["reserve"] for q in qs)==3 and all(c[k]==n for k,_,n in CATEGORIES)
def getq(r): return next((q for q in r["questions"] if r["current"] and q["id"]==r["current"]["qid"]),None)
def require_phase(r,*p): require(r["phase"] in p, "Thao tác không phù hợp với giai đoạn hiện tại.")
def log(r,actor,action,msg,t):
    r["logs"].append({"at":t,"actor":actor,"action":action,"message":msg})
    r["logs"]=r["logs"][-2500:]
def expire(r,t):
    changed=False
    if r["phase"]=="open" and r["current"]["deadline"]<=t:
        r["phase"]="closed"; changed=True
        log(r,"SYSTEM","deadline","Hết thời gian 20 giây",t)
    tie=r["tie"]
    if tie["window"] and tie["window"]["deadline"]<=t:
        tie["window"]=None; changed=True; log(r,"SYSTEM","tie_timeout","Hết giờ câu phụ",t)
    d=r["debate"]
    if d["timer"] and d["timer"]["status"]=="running" and d["timer"]["end"]<=t:
        d["timer"]["status"]="ended";d["timer"]["remaining"]=0;changed=True;log(r,"SYSTEM","debate_timeout","Hết giờ tranh biện",t)
    return changed
def action(r,role,pid,cmd,args,t):
    if role=="player":
        require(cmd in ("star","answer","buzz"),"Không có quyền thao tác.")
        if cmd=="buzz":
            tie=r["tie"];g,eligible,slots=cutoff(r)
            require(r["phase"]=="tie" and pid in eligible and pid not in tie["winners"] and pid not in tie["excluded"],"Bạn không có quyền giành trả lời.")
            w=tie["window"];require(w and args.get("window")==w["id"] and t<w["deadline"],"Lượt bấm chuông đã đóng.")
            require(not tie["candidate"],"Đã có thí sinh giành quyền.")
            tie["candidate"]={"id":pid,"elapsed":max(0,t-w["start"])};tie["window"]=None
            log(r,pid,cmd,"Giành quyền trả lời câu phụ",t);return tie["candidate"]
        c=r["current"];require(c and args.get("window")==c["id"],"Câu hỏi đã thay đổi. Hãy chờ câu hiện tại.")
        if cmd=="star":
            require_phase(r,"preview");require(not star_used(r,pid),"Bạn đã dùng Ngôi sao hy vọng.")
            if pid in c["stars"]: return {"duplicate":True}
            if args.get("use",True) is not True: raise RuleError("Chỉ được đặt sao một lần.")
            c["stars"].append(pid);log(r,pid,cmd,"Đã đặt Ngôi sao hy vọng",t);return {"star":True}
        # An identical/changed retry returns original accepted choice, even after timeout while this window remains.
        if pid in c["answers"]: return {"duplicate":True,"answer":c["answers"][pid]}
        require_phase(r,"open");require(c["start"]<=t<c["deadline"],"Ngoài thời gian trả lời. Đáp án không được ghi nhận.")
        choice=args.get("choice");require(choice in list(LETTERS),"Lựa chọn không hợp lệ.")
        a={"choice":choice,"elapsed":t-c["start"],"received":t};c["answers"][pid]=a
        log(r,pid,cmd,choice,t);return {"answer":a}
    require(role=="admin","Không có quyền thao tác.")
    c=r["current"];d=r["debate"];tie=r["tie"]; h=active_history(r)
    if cmd=="roster":
        require(not r["history"] and not c and not r["qualified"],"Chỉ sửa danh sách trước khi thi.")
        arr=args.get("players");require(isinstance(arr,list) and len(arr)==12,"Cần đủ 12 thí sinh.")
        ids={p["id"] for p in r["players"]};require({p.get("id") for p in arr}==ids,"Mã ghế không hợp lệ.")
        new=[]
        for p in arr:
            name=strval(p.get("name"));group=p.get("group");require(name and group in ["A","B","C"],"Tên hoặc bảng không hợp lệ.")
            new.append({"id":p["id"],"name":name,"group":group,"unit":strval(p.get("unit",""))})
        require(Counter(x["group"] for x in new)=={"A":4,"B":4,"C":4},"Mỗi bảng cần đúng 4 thí sinh.")
        r["players"]=sorted(new,key=lambda p:p["id"])
    elif cmd=="bank":
        require(not r["history"] and not c,"Không sửa đề sau khi đã bắt đầu thi.")
        r["questions"]=validated_questions(args.get("questions"))
    elif cmd=="prepare":
        require_phase(r,"lobby","revealed","void")
        require(not r["qualified"] and len(h)<20,"Phần thi đã đủ 20 câu.")
        require(r["demo"] or quiz_bank_ok(r),"Đề chính thức cần đủ 20 câu đúng cơ cấu và 3 câu dự phòng.")
        used={x["qid"] for x in r["history"]}
        q=next((q for q in r["questions"] if q["id"]==args.get("qid")),None)
        require(q and q["id"] not in used,"Câu hỏi không có sẵn hoặc đã sử dụng.")
        require(bool(q["reserve"])==(r["phase"]=="void"),"Sau hủy câu chỉ chọn câu dự phòng; bình thường chọn câu chính.")
        r["current"]={"id":uid(),"qid":q["id"],"number":len(h)+1,"stars":[],"answers":{},"start":None,"deadline":None}
        r["phase"]="preview";auto_stage(r,"quiz")
    elif cmd=="open":
        require_phase(r,"preview"); c["start"]=t;c["deadline"]=t+20000;r["phase"]="open";auto_stage(r,"quiz")
    elif cmd=="close":
        require_phase(r,"open"); require(t>=c["deadline"],"Chỉ khóa khi đủ 20 giây; nếu sự cố hãy Hủy câu.")
        r["phase"]="closed"
    elif cmd=="reveal":
        require_phase(r,"closed");q=getq(r)
        entry={**copy.deepcopy(c),"correct":q["correct"],"void":False,"scores":{p["id"]:question_score(c["answers"].get(p["id"]),q["correct"],p["id"] in c["stars"]) for p in r["players"]}}
        r["history"].append(entry);r["phase"]="revealed";auto_stage(r,"quiz")
    elif cmd=="void":
        require_phase(r,"preview","open","closed","revealed");require(args.get("confirm")=="HUY","Cần xác nhận HUY.")
        require(any(q["reserve"] and q["id"] not in {x["qid"] for x in r["history"]} and q["id"]!=c["qid"] for q in r["questions"]),"Đã hết câu dự phòng. Cần BTC xử lý theo thể lệ.")
        reason=strval(args.get("reason",""),500);require(reason,"Nhập lý do hủy.")
        if r["phase"]=="revealed":
            r["history"][-1]["void"]=True;r["history"][-1]["reason"]=reason
        else: r["history"].append({**copy.deepcopy(c),"void":True,"reason":reason,"scores":{}})
        r["phase"]="void";auto_stage(r,"quiz")
    elif cmd=="stage":
        view=args.get("view");require(isinstance(view,str) and view in LED_VIEWS,"Màn hình không hợp lệ.")
        require(stage_allowed(r,view),"Màn hình chưa đủ dữ liệu hoặc chưa đến giai đoạn công bố.")
        r["stage"]=view
    elif cmd=="led_auto":
        require(type(args.get("auto")) is bool,"Thiếu chế độ LED.")
        r.setdefault("led",led_defaults())["auto"]=args["auto"]
        if args["auto"]:
            phase=r["phase"];r["stage"]={"lobby":"welcome","preview":"quiz","open":"quiz","closed":"quiz","revealed":"quiz","void":"quiz","tie":"tie","qualified":"top4","debate":"debate","finished":"final"}.get(phase,"welcome")
    elif cmd=="led_message":
        led=r.setdefault("led",led_defaults())
        title=strval(args.get("title",""),120);message=strval(args.get("message",""),500)
        require(title,"Cần nhập tiêu đề.")
        led.update(title=title,message=message);r["stage"]="announcement"
    elif cmd=="led_break":
        sec=args.get("seconds");require(type(sec) is int and 0<=sec<=1800,"Thời gian nghỉ từ 0 đến 1800 giây.")
        led=r.setdefault("led",led_defaults());led.update(breakEnd=t+sec*1000 if sec else None,breakDuration=sec*1000)
        r["stage"]="break"
    elif cmd=="tie_prompt":
        require(len(h)==20 and r["phase"] in ("revealed","tie"),"Cần hoàn thành phần trắc nghiệm.")
        require(not tie["window"] and not tie["candidate"],"Chỉ đổi câu phụ giữa hai lượt.")
        tie["prompt"]=strval(args.get("prompt",""),1500)
    elif cmd=="tie_start":
        require(len(h)==20 and r["phase"] in ("revealed","tie"),"Cần đủ 20 câu đã chấm.")
        g,eligible,slots=cutoff(r);require(len(eligible)>slots and len(tie["winners"])<slots,"Không cần câu phụ.")
        require(not tie["window"] and not tie["candidate"],"Hãy xử lý lượt trước.")
        if all(i in tie["winners"] or i in tie["excluded"] for i in eligible):tie["excluded"]=[]
        tie["last"]=None;tie["window"]={"id":uid(),"start":t,"deadline":t+30000};tie["round"]+=1;r["phase"]="tie";auto_stage(r,"tie")
    elif cmd=="tie_judge":
        require_phase(r,"tie");require(tie["candidate"],"Chưa có người giành quyền.")
        id=tie["candidate"]["id"]
        require(type(args.get("correct")) is bool,"Chọn đúng/sai.")
        if args["correct"]: tie["winners"].append(id);tie["excluded"]=[]
        else: tie["excluded"].append(id)
        tie["last"]={"id":id,"correct":args["correct"]};tie["candidate"]=None
    elif cmd=="tie_cancel":
        require_phase(r,"tie");tie["window"]=None;tie["candidate"]=None;tie["excluded"]=[];tie["last"]=None
    elif cmd=="qualify":
        require(len(h)==20 and r["phase"] in ("revealed","tie"),"Cần chấm đủ 20 câu.")
        g,eligible,slots=cutoff(r);chosen=eligible if len(eligible)==slots else tie["winners"]
        if len(chosen)!=slots:
            require(not tie["window"] and not tie["candidate"],"Đang thi câu phụ.")
            chosen=args.get("manual",[]);require(args.get("confirm")=="BGK" and isinstance(chosen,list) and strval(args.get("reason","")),"Cần quyết định BGK và lý do.")
            require(len(chosen)==slots and len(set(chosen))==slots and set(chosen)<=set(eligible) and set(tie["winners"])<=set(chosen),"Chỉ chọn trong nhóm bằng điểm ở ngưỡng Top 4 và giữ người đã thắng câu phụ.")
        r["qualified"]=g+chosen;r["phase"]="qualified";auto_stage(r,"top4");tie["window"]=None;tie["candidate"]=None
    elif cmd=="debate_setup":
        require(len(r["qualified"])==4 and not d["matches"],"Chỉ cấu hình trước khi bốc thăm.")
        topics=args.get("topics",[]);judges=args.get("judges",[])
        require(isinstance(topics,list) and isinstance(judges,list),"Dữ liệu không hợp lệ.")
        topics=list(dict.fromkeys(strval(x,1500) for x in topics if isinstance(x,str) and x.strip()))
        judges=list(dict.fromkeys(strval(x,100) for x in judges if isinstance(x,str) and x.strip()))
        require(2<=len(topics)<=30 and 1<=len(judges)<=15,"Cần ít nhất 2 chủ đề và 1 giám khảo (tối đa 30/15).")
        d["topics"]=topics;d["judges"]=judges
    elif cmd=="draw":
        require(len(r["qualified"])==4 and len(d["topics"])>=2 and d["judges"] and not d["matches"],"Cần Top 4, chủ đề và giám khảo, chỉ bốc thăm một lần.")
        ids=r["qualified"][:];random.SystemRandom().shuffle(ids);topics=random.SystemRandom().sample(d["topics"],2)
        d["matches"]=[{"pro":ids[i*2],"con":ids[i*2+1],"topic":topics[i]} for i in range(2)]
        d["match"]=0;d["turn"]=0;r["phase"]="debate";auto_stage(r,"draw")
    elif cmd=="debate_timer":
        require_phase(r,"debate");require(d["matches"] and not d["debateDone"],"Chưa bốc thăm.")
        sub=args.get("mode");tm=d["timer"]
        if sub=="start":
            require(not tm or tm["status"]=="ended","Đang chạy hoặc tạm dừng.")
            turns=[180,180,180,180,180,120,120]
            sec=turns[d["turn"]];require(not tm or tm.get("turn")!=d["turn"] or tm.get("match")!=d["match"],"Lượt đã hoàn thành. Chọn lượt tiếp.")
            d["timer"]={"status":"running","end":t+sec*1000,"duration":sec*1000,"remaining":sec*1000,"match":d["match"],"turn":d["turn"],"label":turn_label(d["turn"])}
        elif sub=="pause":
            require(tm and tm["status"]=="running","Không có đồng hồ đang chạy.");tm["remaining"]=max(0,tm["end"]-t);tm["status"]="paused"
        elif sub=="resume":
            require(tm and tm["status"]=="paused","Không có đồng hồ tạm dừng.");tm["end"]=t+tm["remaining"];tm["status"]="running"
        elif sub=="stop":
            require(tm and tm["status"] in ("running","paused"),"Không có đồng hồ.");tm["status"]="ended";tm["remaining"]=0
        elif sub=="next":
            require(tm and tm["status"]=="ended" and not tm.get("qa") and tm.get("turn")==d["turn"],"Hãy kết thúc lượt hiện tại.")
            require(d["turn"]<6,"Đã hết lượt chính; chuyển trận sau khi BGK hỏi.");d["turn"]+=1;d["timer"]=None
        elif sub=="qa":
            require(d["turn"]==6 and tm and tm["status"]=="ended","Chỉ BGK hỏi sau lượt 3.")
            p=args.get("id");m=d["matches"][d["match"]];require(p in (m["pro"],m["con"]) and d["qa"].get(p,0)<2,"Tối đa 2 câu hỏi mỗi thí sinh.")
            d["qa"][p]=d["qa"].get(p,0)+1;d["timer"]={"status":"running","end":t+120000,"duration":120000,"remaining":120000,"match":d["match"],"turn":6,"qa":p,"label":f"BGK hỏi · TS {p}"}
        elif sub=="next_match":
            require(d["turn"]==6 and tm and tm["status"]=="ended" and d["match"]==0,"Cần kết thúc trận 1.")
            d["match"]=1;d["turn"]=0;d["timer"]=None
        else: raise RuleError("Lệnh đồng hồ không hợp lệ.")
        auto_stage(r,"debate")
    elif cmd=="judge_score":
        require_phase(r,"debate"); j=args.get("judge");p=args.get("id"); a=args.get("values")
        require(j in d["judges"] and p in r["qualified"],"Giám khảo hoặc thí sinh không hợp lệ.")
        require(isinstance(a,list) and len(a)==4 and all(type(v) is int and 0<=v<=cap for v,cap in zip(a,CAPS)),"Điểm phải là số nguyên và không vượt thang điểm.")
        d["scores"].setdefault(j,{})[p]=a
    elif cmd=="finish":
        require_phase(r,"debate");require(d["match"]==1 and d["turn"]==6 and d["timer"] and d["timer"]["status"]=="ended","Chưa hoàn thành hai trận.")
        require(all(p in d["scores"].get(j,{}) for p in r["qualified"] for j in d["judges"]),"Chưa nhập đủ điểm của mọi giám khảo.")
        rows=debate_results(r); keys=[(x["mean"],x["quiz"]) for x in rows]
        if len(set(keys))!=4:
            order=args.get("order");require(isinstance(order,list) and set(order)==set(r["qualified"]) and len(order)==4 and args.get("confirm")=="BGK" and strval(args.get("reason","")),"Còn đồng hạng. Nhập thứ tự và lý do quyết định của BGK.")
            require([next((x["mean"],x["quiz"]) for x in rows if x["id"]==k) for k in order]==sorted(keys,reverse=True),"Chỉ đổi thứ tự của người còn bằng cả hai điểm.")
            d["manualOrder"]=order
        d["debateDone"]=True;r["phase"]="finished";auto_stage(r,"final")
    else: raise RuleError("Lệnh không hợp lệ.")
    log(r,"BTC",cmd,("Lý do: "+str(args.get("reason",""))) if args.get("reason") else cmd,t)
    return {"ok":True}
def turn_label(i): return ["Chuẩn bị","Lượt 1 · Đồng thuận","Lượt 1 · Phản đối","Lượt 2 · Đồng thuận","Lượt 2 · Phản đối","Lượt 3 · Đồng thuận","Lượt 3 · Phản đối"][i]
def snapshot(r,role,pid,online,t):
    c=r["current"];q=getq(r);admin=role=="admin";stage=role=="stage";p=next((x for x in r["players"] if x["id"]==pid),None)
    out={k:r[k] for k in ("code","title","demo","version","stage","phase","qualified")}
    out["led"]=copy.deepcopy(r.get("led",led_defaults())) if admin else {"title":r.get("led",{}).get("title",""),"message":r.get("led",{}).get("message",""),"breakEnd":r.get("led",{}).get("breakEnd"),"breakDuration":r.get("led",{}).get("breakDuration",0)}
    out.update({"serverTime":t,"completed":len(active_history(r)),"players":[{**p,"online":p["id"] in online} for p in r["players"]],"categories":CATEGORIES})
    # Only current, revealed question is made visible to contestants/stage. No future question or answer key.
    if c and (not stage or r["stage"] in ("quiz","quiz_intro","quiz_wait","quiz_result","quiz_points")):
        public_q={"category":q["category"],"id":c["id"],"number":c["number"],"start":c["start"],"deadline":c["deadline"],"reserve":q["reserve"]}
        if admin or r["phase"] in ("open","closed","revealed"):
            public_q.update({"text":q["text"],"options":q["options"]})
        if admin or r["phase"]=="revealed": public_q["correct"]=q["correct"]
        if admin:
            public_q.update({"stars":c["stars"],"answers":c["answers"],"qid":c["qid"],"note":q["note"]})
        elif p:
            public_q.update({"myStar":pid in c["stars"] and r["phase"]!="void","myAnswer":c["answers"].get(pid) if r["phase"]!="void" else None})
            if r["phase"]=="revealed": public_q["myPoints"]=r["history"][-1]["scores"].get(pid,0)
        public_q["answered"]=len(c["answers"])
        if stage:
            public_q["starCount"]=len(c["stars"])
            if r["phase"]=="revealed" and r["stage"] in ("quiz_result","quiz_points"):
                entry=r["history"][-1]
                public_q["distribution"]={k:sum(a["choice"]==k for a in c["answers"].values()) for k in LETTERS}
                public_q["distribution"]["none"]=len(r["players"])-len(c["answers"])
                public_q["points"]=[{"id":p["id"],"choice":c["answers"].get(p["id"],{}).get("choice"),"elapsed":c["answers"].get(p["id"],{}).get("elapsed"),"star":p["id"] in c["stars"],"points":entry["scores"][p["id"]]} for p in r["players"]]
        out["current"]=public_q
    else: out["current"]=None
    if admin or (stage and r["stage"] in ("ranking","ranking_a","ranking_b","ranking_c","top4","final","podium")) or (not stage and (r["stage"] in ("ranking","final") or r["phase"] in ("qualified","debate","finished"))):
        out["ranking"]=ranking(r)
    if p:
        out["me"]={**p,"score":scores(r)[pid],"starUsed":star_used(r,pid)}
    tie=r["tie"];g,eligible,slots=cutoff(r)
    if admin or (r["phase"]=="tie" and (not stage or r["stage"]=="tie")):
        out["tie"]={**tie,"eligible":eligible,"slots":slots,"guaranteed":g}
    d=r["debate"]
    if admin: out.update({"questions":r["questions"],"history":r["history"],"logs":r["logs"][-100:],"bankOk":quiz_bank_ok(r),"debate":d,"results":debate_results(r)})
    elif d["matches"] and (not stage or r["stage"] in ("draw","debate_match","debate","judge_wait","final","podium")):
        # Reveal current topic only to non-BTC; no per-judge scores until final.
        matches=[{k:v for k,v in m.items() if k!="topic" or idx<=d["match"] and not (stage and r["stage"]=="draw")} for idx,m in enumerate(d["matches"])]
        out["debate"]={k:d[k] for k in ("match","turn","timer","debateDone")}
        out["debate"]["matches"]=matches
        if stage and r["stage"]=="judge_wait":
            out["debate"]["judgeProgress"]={"received":sum(p in d["scores"].get(j,{}) for j in d["judges"] for p in r["qualified"]),"total":len(d["judges"])*len(r["qualified"])}
        if d["debateDone"] and (not stage or r["stage"] in ("final","podium")): out["results"]=debate_results(r)
    if stage:
        out["players"]=[{k:v for k,v in p.items() if k in ("id","name","group","unit")} for p in r["players"]]
        if r["stage"] not in ("top4","draw","debate_match","debate","judge_wait","ranking","ranking_a","ranking_b","ranking_c","final","podium"):
            out["qualified"]=[]
    return out
