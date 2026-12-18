import copy, unittest, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import *
class EngineTests(unittest.TestCase):
    def setUp(self):
        self.r=fresh_room("TEST01","Test",True);self.t=100000
    def host(self,cmd,**args):return action(self.r,"admin",None,cmd,args,self.t)
    def player(self,p,cmd,**args):return action(self.r,"player",p,cmd,args,self.t)
    def prepare(self,q=None):
        self.host("prepare",qid=(q or self.r["questions"][0])["id"]);return self.r["current"]["id"]
    def test_points_boundaries(self):
        self.assertEqual([points(t) for t in (0,5000,5001,10000,10001,15000,15001,20000)],[10,10,8,8,6,6,4,4])
        self.assertEqual(question_score({"choice":"B","elapsed":1000},"A",True),-5)
        self.assertEqual(question_score(None,"A",True),0)
        self.assertEqual(question_score({"choice":"A","elapsed":1000},"A",True),20)
    def test_first_answer_no_stale(self):
        w=self.prepare()
        with self.assertRaises(RuleError):self.player("01","answer",window=w,choice="A")
        self.player("01","star",window=w)
        self.host("open");self.t+=100
        self.player("01","answer",window=w,choice="A");self.t+=100
        self.assertEqual(self.player("01","answer",window=w,choice="B")["answer"]["choice"],"A")
        self.t+=21000;expire(self.r,self.t)
        with self.assertRaises(RuleError):self.player("02","answer",window=w,choice="A")
        self.host("reveal");self.assertEqual(scores(self.r)["01"],20)
        nw=self.prepare(self.r["questions"][1]);self.host("open")
        with self.assertRaises(RuleError):self.player("01","answer",window=w,choice="A")
        self.assertNotEqual(nw,w)
    def test_void_restores_star_score(self):
        w=self.prepare();self.player("01","star",window=w);self.host("open");self.player("01","answer",window=w,choice="A");self.t+=20000;expire(self.r,self.t);self.host("reveal")
        self.assertEqual(scores(self.r)["01"],20);self.assertTrue(star_used(self.r,"01"))
        self.host("void",confirm="HUY",reason="Sự cố chung")
        self.assertEqual(scores(self.r)["01"],0);self.assertFalse(star_used(self.r,"01"));self.assertEqual(len(active_history(self.r)),0)
        with self.assertRaises(RuleError):self.prepare(self.r["questions"][1])
        w=self.prepare(self.r["questions"][20]);self.player("01","star",window=w);self.assertEqual(self.r["current"]["number"],1)
    def test_hidden_question_and_key(self):
        w=self.prepare();p=snapshot(self.r,"player","01",set(),self.t)
        self.assertNotIn("text",p["current"]);self.assertNotIn("correct",p["current"]);self.assertNotIn("questions",p)
        self.host("open")
        p=snapshot(self.r,"player","01",set(),self.t);stage=snapshot(self.r,"stage",None,set(),self.t)
        self.assertIn("text",p["current"]);self.assertNotIn("correct",p["current"]);self.assertNotIn("correct",stage["current"]);self.assertNotIn("answers",p["current"])
        with self.assertRaises(RuleError): self.player("01","reveal")
    def test_bank_roster(self):
        official=fresh_room("REAL01","Real");self.assertFalse(quiz_bank_ok(official));self.assertTrue(quiz_bank_ok(self.r))
        with self.assertRaises(RuleError):action(official,"admin",None,"prepare",{"qid":"x"},self.t)
        with self.assertRaises(RuleError):self.host("roster",players=[{"id":"01"} for _ in range(12)])
    def complete_quiz(self):
        for q in self.r["questions"][:20]:
            w=self.prepare(q);self.host("open")
            for pid in ("01","02","03","04","05"):
                self.player(pid,"answer",window=w,choice=q["correct"])
            self.t+=20000;expire(self.r,self.t);self.host("reveal")
    def test_tie_debate_finish(self):
        self.complete_quiz();self.assertEqual(scores(self.r)["01"],200)
        with self.assertRaises(RuleError):self.host("qualify",manual=["06","07","08","09"],confirm="BGK",reason="invalid")
        for pid in ("01","02","03","04"):
            self.host("tie_start");w=self.r["tie"]["window"]["id"]
            self.player(pid,"buzz",window=w)
            with self.assertRaises(RuleError):self.player("05","buzz",window=w)
            self.host("tie_judge",correct=True)
        self.host("qualify");self.assertEqual(set(self.r["qualified"]),{"01","02","03","04"})
        self.host("debate_setup",topics=["Topic 1","Topic 2"],judges=["BGK1","BGK2"]);self.host("draw")
        self.assertEqual(len({p for m in self.r["debate"]["matches"] for p in (m["pro"],m["con"])}),4)
        for match in range(2):
            for turn in range(7):
                self.host("debate_timer",mode="start")
                self.t+=180000;expire(self.r,self.t)
                if turn<6:self.host("debate_timer",mode="next")
            p=self.r["debate"]["matches"][match]["pro"]
            for i in range(2):
                self.host("debate_timer",mode="qa",id=p);self.t+=120000;expire(self.r,self.t)
            with self.assertRaises(RuleError):self.host("debate_timer",mode="qa",id=p)
            if match==0:self.host("debate_timer",mode="next_match")
        with self.assertRaises(RuleError):self.host("judge_score",judge="BGK1",id="01",values=[36,25,25,15])
        for j in ["BGK1","BGK2"]:
            for i,p in enumerate(["01","02","03","04"]):
                self.host("judge_score",judge=j,id=p,values=[35-i,25,25,15])
        self.host("finish");self.assertEqual(self.r["phase"],"finished");self.assertEqual(debate_results(self.r)[0]["id"],"01")
if __name__=='__main__':unittest.main(verbosity=2)
