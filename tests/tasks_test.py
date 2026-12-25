#!/usr/bin/python3
"""On-disk transactions with real helpers, entirely under a private temporary directory."""
from concurrent.futures import ThreadPoolExecutor
import fcntl,json,os,stat,subprocess,tempfile,unittest
from pathlib import Path
from todo_cost import fixture
ROOT=Path(__file__).resolve().parents[1]
PROGRAM=ROOT/'build/desktop-widgets-next@local/dw-tasks'
NOW="2026-11-01T01:34:56.999Z"
class TestTransactions(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix="dwn-tx-")
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.dir=self.base/'플래너 테스트'
        self.dir.mkdir(mode=0o700)
        self.path=self.dir/'tasks.json'
        self.runtime=self.base/'runtime'
        self.runtime.mkdir(mode=0o700)
        self.backup=self.dir/'.dwn-tasks.previous'
    def call(self,**request):
        run=subprocess.run([PROGRAM,self.dir,self.runtime],text=True,input=json.dumps(request),
            capture_output=True,check=True,timeout=5)
        self.assertEqual(run.stderr,"")
        self.assertLess(len(run.stdout),512*1024)
        return json.loads(run.stdout)
    def change(self,rev,kind="add",id="new",text="  하루 계획  ",**extra):
        return self.call(revision=rev,action=dict(id=id,now=NOW,type=kind,text=text),**extra)
    def test_first_write(self):
        tag=self.call()["revision"]
        self.assertEqual(tag,"missing")
        self.assertFalse(self.path.exists())
        first=self.change(tag)
        self.assertEqual(first["active"][0]["text"],"하루 계획")
        self.assertEqual(self.change(tag)["error"],"Conflict")
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode),0o600)
        self.assertFalse(self.backup.exists())
        before=self.path.read_bytes()
        done=self.change(first["revision"],"complete")
        self.assertEqual(done["completed"][0]["completedAt"],NOW)
        self.assertEqual(self.backup.read_bytes(),before)
        self.assertEqual(stat.S_IMODE(self.backup.stat().st_mode),0o600)
        self.assertNotIn("completedAt",self.change(done["revision"],"restore")["active"][0])
    def test_exact_undo_preserves_private_fields_and_order(self):
        tasks=fixture(4)
        tasks["active"][0]["other"]={"key":2**92,"tag":["미리 보기"]}
        raw=json.dumps(tasks,indent=2,ensure_ascii=False).encode()+b"\n"
        active=tasks["active"][0]["id"]
        for kind,uid in [("delete",active),("add","new"),("edit",active),("complete",active),
                         ("restore",tasks["completed"][2]["id"])]:
            self.path.write_bytes(raw)
            state=self.change(self.call()["revision"],kind,uid)
            changed=self.path.read_bytes()
            self.assertNotEqual(changed,raw)
            self.assertNotIn("other",json.dumps(state))
            req={"revision":state["revision"],"undo":state["undoRevision"]}
            result=self.call(**req)
            self.assertEqual(self.path.read_bytes(),raw)
            self.assertEqual(self.backup.read_bytes(),changed)
            self.assertNotIn("undoRevision",result)
            self.assertEqual(self.call(**req),{"error":"Conflict"})
            self.assertEqual(self.path.read_bytes(),raw)
    def test_undo_guards_both_files_and_refuses_mixed_request(self):
        self.path.write_text(json.dumps(fixture(5)))
        state=self.call()
        changed=self.change(state["revision"],"delete",state["active"][0]["id"])
        cmd=dict(revision=changed["revision"],undo=changed["undoRevision"])
        self.assertEqual(self.change(cmd["revision"],undo=cmd["undo"]),{"error":"Input"})
        self.assertEqual(self.call(undo=cmd["undo"]),{"error":"Conflict"})
        current=self.path.read_bytes()
        self.backup.write_text(json.dumps(fixture(7)))
        self.assertEqual(self.call(**cmd),{"error":"Conflict"})
        self.assertEqual(self.path.read_bytes(),current)
        self.backup.unlink()
        self.assertEqual(self.call(**cmd),{"error":"Conflict"})
        self.backup.symlink_to(self.path)
        self.assertEqual(self.call(**cmd),{"error":"Unsafe"})
        self.assertEqual(self.path.read_bytes(),current)
        self.backup.unlink()
        state=self.change(changed["revision"])
        latest=json.dumps(fixture(11))
        self.path.write_text(latest)
        self.assertEqual(self.call(revision=state["revision"],undo=state["undoRevision"]),{"error":"Conflict"})
        self.assertEqual(self.path.read_text(),latest)
    def test_initial_creation_never_offers_a_stale_backup(self):
        self.backup.write_text(json.dumps(fixture(5)))
        state=self.change("missing")
        self.assertNotIn("undoRevision",state)
        self.assertEqual(len(state["active"]),1)
    def test_only_one_writer_can_undo(self):
        raw=json.dumps(fixture(3)).encode()
        self.path.write_bytes(raw)
        state=self.call()
        changed=self.change(state["revision"],"delete",state["active"][0]["id"])
        args=dict(revision=changed["revision"],undo=changed["undoRevision"])
        with ThreadPoolExecutor(max_workers=5) as pool:
            result=list(pool.map(lambda _:self.call(**args),range(5)))
        self.assertEqual(sum("revision" in v for v in result),1)
        self.assertTrue(all(v.get("error") in (None,"Conflict","Locked") for v in result))
        self.assertEqual(self.path.read_bytes(),raw)
    def test_v41_dates_extra_fields_and_exact_integers(self):
        source=fixture(3)
        source["metadata"]={"id":2**80+42}
        source["active"][0].update(createdAt="2025-02-28",tag=["x",12345678901234567891])
        self.path.write_text(json.dumps(source))
        entry=source["active"][0]
        source["active"][0]["text"]="회議 🏖️"
        tag=self.call()["revision"]
        for op in ["edit","complete","restore"]:
            tag=self.change(tag,op,entry["id"],"회議 🏖️")["revision"]
        source["active"].append(source["active"].pop(0))
        self.assertEqual(source,json.loads(self.path.read_bytes()))
    def test_large_windows_search_and_persistence(self):
        items=fixture(35000)
        items["completed"][1440]["text"]="보관한 Record 1440"
        self.path.write_text(json.dumps(items,separators=(",",":"),ensure_ascii=False))
        view=self.call(completed_page=4999)
        self.assertEqual(view["completedTotal"],35000)
        self.assertEqual(len(view["completed"]),25)
        self.assertEqual(view["completedOffset"],24975)
        self.assertEqual(view["completed"][0]["id"],items["completed"][-24976]["id"])
        found=self.call(search="record 1440")
        self.assertEqual((found["completedTotal"],found["activeTotal"]),(1,0))
        restored=self.change(view["revision"],"restore",found["completed"][0]["id"],search="보관")
        self.assertEqual(restored["completedTotal"],0)
        self.assertEqual(restored["activeTotal"],1)
        one=items["completed"].pop(1440)
        del one["completedAt"]
        items["active"].append(one)
        self.assertEqual(json.loads(self.path.read_bytes()),items)
    def test_bad_document_does_not_overwrite(self):
        for d,code in [
            (b'not json',"Invalid"),(b'{"version":1,"active":[],"completed":[],"active":[]}',"Invalid"),
            (b'{"version":1,"active":[],"completed":null}',"Invalid"),(b'x'*(8*1024*1024+1),"Large")]:
            self.path.write_bytes(d)
            self.assertEqual(self.call(),{"error":code})
            self.assertIn("error",self.change("unexpected"))
            self.assertEqual(self.path.read_bytes(),d)
        data=fixture(1)
        for val in [dict(id=data["completed"][0]["id"]),dict(createdAt="2025-02-30"),dict(text="  "),dict(text="🎉"*251)]:
            original={**data,"active":[{**data['active'][0],**val}]}
            self.path.write_text(json.dumps(original))
            self.assertEqual(self.call(),{"error":"Invalid"})
    def test_private_backup_does_not_follow_redirects(self):
        outside=self.base/'keep'
        outside.write_text("unchanged")
        for path in [self.path,self.backup]:
            if path==self.backup:
                self.path.write_text(json.dumps(fixture(1)))
                tag=self.call()["revision"]
            path.symlink_to(outside)
            self.assertEqual((self.call() if path==self.path else self.change(tag))["error"],"Unsafe")
            self.assertEqual(outside.read_text(),"unchanged")
            self.assertTrue(path.is_symlink())
            path.unlink()
    def test_no_overflow_truncation(self):
        data=fixture(1)
        data["payload"]=""
        remaining=8*1024**2-len(json.dumps(data,separators=(",",":")).encode())
        data["payload"]="x"*remaining
        before=json.dumps(data,separators=(",",":")).encode()
        self.path.write_bytes(before)
        tag=self.call()["revision"]
        self.assertEqual(self.change(tag),{"error":"Large"})
        self.assertEqual(self.path.read_bytes(),before)
        self.assertFalse(self.backup.exists())
    def test_active_limit(self):
        tasks=fixture(1000)
        tasks["active"]=tasks.pop("completed")
        tasks["completed"]=[]
        self.path.write_text(json.dumps(tasks))
        tag=self.call()["revision"]
        self.assertEqual(self.change(tag),{"error":"Full"})
        self.assertEqual(json.loads(self.path.read_bytes()),tasks)
    def test_inputs_and_invalid_names(self):
        self.assertEqual(self.change("missing",text=""),{"error":"Input"})
        self.assertEqual(self.change("missing",text="🎉"*251),{"error":"Input"})
        self.assertEqual(self.change("missing",text="a\u0000b"),{"error":"Input"})
        self.assertEqual(self.change("missing",kind="skip"),{"error":"Input"})
        self.assertFalse(self.path.exists())
    def test_concurrent_writers(self):
        tag=self.change("missing")["revision"]
        with ThreadPoolExecutor(max_workers=6) as pool:
            responses=list(pool.map(lambda i:self.change(tag,id=str(i)),range(18)))
        self.assertEqual(sum("error" not in x for x in responses),1)
        self.assertTrue(all(r.get("error") in (None,"Locked","Conflict") for r in responses))
        self.assertEqual(self.call()["activeTotal"],2)
        self.assertEqual(len(json.loads(self.backup.read_bytes())["active"]),1)
        self.assertEqual(set(p.name for p in self.dir.iterdir()),{"tasks.json",".dwn-tasks.previous"})
    def test_shared_restore_lock(self):
        current=self.change("missing")
        with (self.runtime/"dw-next"/"profile.lock").open("rb") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            self.assertEqual(self.change(current["revision"],"delete"),{"error":"Locked"})
        self.assertEqual(self.call(),current)
    def test_unexpected_external_write(self):
        tag=self.change("missing")["revision"]
        self.path.write_text(json.dumps(fixture(2)))
        self.assertEqual(self.change(tag,"delete"),{"error":"Conflict"})
        self.assertEqual(self.call(revision=tag),{"error":"Conflict"})
        self.assertEqual(self.call()["completedTotal"],2)
if __name__=="__main__":unittest.main(verbosity=2)
