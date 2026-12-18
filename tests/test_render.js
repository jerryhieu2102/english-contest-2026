// Pure render smoke test (not a browser): real engine snapshots, mocked markup target.
const {spawnSync}=require('node:child_process'),vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict'),path=require('node:path');
const dir=path.resolve(__dirname,'..');
const py=spawnSync(process.env.PYTHON||'python',['-c',`
import json, copy
from engine import *
r=fresh_room("SAMPLE","Sample",True)
t=100000
out=[]
def collect():
  for role,pid in [("admin",None),("player","01"),("stage",None)]:
    out.append([role,snapshot(r,role,pid,{"01"},t)])
def host(cmd,**args):action(r,"admin",None,cmd,args,t)
seen=set()
def led_collect():
  prev=r["stage"]
  for view in sorted(LED_VIEWS-seen):
    if stage_allowed(r,view):
      host("stage",view=view)
      snap=snapshot(r,"stage",None,{"01"},t)
      assert snap["stage"]==view
      out.append(["stage",snap]);seen.add(view)
  r["stage"]=prev
collect();led_collect()
for q in r["questions"][:20]:
  host("prepare",qid=q["id"]);collect()
  host("open");collect()
  for p in ("01","02","03","04"):action(r,"player",p,"answer",{"window":r["current"]["id"],"choice":q["correct"]},t)
  t+=20000;expire(r,t);collect();host("reveal");collect();led_collect()
main=r
r=copy.deepcopy(main)
for h in r["history"]:h["scores"]["05"]=h["scores"]["04"]
host("tie_prompt",prompt="Tie question")
host("tie_start");collect();led_collect()
action(r,"player","05","buzz",{"window":r["tie"]["window"]["id"]},t)
collect();host("tie_judge",correct=True);collect()
r=main
host("qualify");collect();led_collect()
host("debate_setup",topics=["Topic 1","Topic 2"],judges=["Jury"]);host("draw");collect();led_collect()
for match in range(2):
  for turn in range(7):
    host("debate_timer",mode="start");collect()
    t=r["debate"]["timer"]["end"];expire(r,t);collect()
    if turn<6:host("debate_timer",mode="next")
  if match==0:host("debate_timer",mode="next_match")
for i,p in enumerate(r["qualified"]):host("judge_score",judge="Jury",id=p,values=[20+i,20,20,10])
host("finish");collect();led_collect()
assert seen==LED_VIEWS, LED_VIEWS-seen
print(json.dumps(out,ensure_ascii=False))
`],{cwd:dir,encoding:'utf8',maxBuffer:64*1024*1024});
assert.equal(py.status,0,py.stderr);
const fixtures=JSON.parse(py.stdout);const app={innerHTML:''},toast={};const context=vm.createContext({console,location:{pathname:'/',search:'',origin:'http://localhost',host:'localhost',protocol:'http:'},sessionStorage:{getItem:()=>null,setItem:()=>{},removeItem:()=>{}},document:{querySelector:s=>s==='#app'?app:s==='#toast'?toast:null,addEventListener:()=>{},querySelectorAll:()=>[],activeElement:null},window:{addEventListener:()=>{}},setInterval:()=>{},setTimeout:()=>{},clearTimeout:()=>{},URLSearchParams,Date,Math,Map,JSON,Number,String,Array,Object});
vm.runInContext(fs.readFileSync(path.join(dir,'public/app.js'),'utf8'),context);
assert.ok(app.innerHTML.includes('Vòng chung kết'));
let count=0;
for(const [role,snap] of fixtures){
  context.testRole=role;context.testSnap=snap;
  vm.runInContext('role=testRole;session={token:"fake"};state=testSnap;code=state.code;connected=true;accepted=null;pending=null;bankDraft=null;rosterDraft=null;bankDirty=false;rosterDirty=false;debateDraft=null;ledDraft=null;',context);
  if(role==='admin')for(const tab of ['quiz','roster','bank','ranking','debate','led','network','logs','help']){
    context.testTab=tab;vm.runInContext('tab=testTab;render()',context);assert.ok(app.innerHTML.includes('Trung tâm điều hành'));count++;
  }else{vm.runInContext('render()',context);assert.ok(app.innerHTML.length>200);count++}
}
console.log('PASS: '+count+' rendered states across organizer tabs, contestant and all 34 LED modes; no JavaScript render exceptions.');
