#!/usr/bin/env python3
"""Tests of harness-api with a stand-in for the agent: no Docker, no model. harness-update runs them before a switch."""
import base64, json, os, signal, socket, subprocess, sys, tempfile, time, unittest, urllib.error, urllib.request

HERE = os.path.dirname(os.path.realpath(__file__))
FAKE = r'''#!/usr/bin/env python3
import json, os, sys, time
a = sys.argv; ev = a[a.index("--events") + 1]; msg = a[-1]; assert a[-2] == "--"
last = msg.split("The user now says:")[-1].strip()
def step(cmd):
    with open(ev, "a") as f: f.write(json.dumps({"type": "tool_execution_start", "toolCallId": "x", "toolName": "bash", "args": {"command": cmd}, "_t": 1.0}) + "\n")
step("ls -la")
with open(os.environ["TEAM_CHECKPOINT"], "w") as checkpoint:
    json.dump({"state": "running", "turns": 1}, checkpoint)
if last.startswith("slow"): time.sleep(60)
if last.startswith("wait"): time.sleep(2)
if last.startswith("crash"): sys.exit(3)
if last.startswith("context-limit"):
    print(json.dumps({"final": "", "tripped": "context"}))
    sys.exit(1)
if last.startswith("link"): os.symlink("/etc/passwd", "REPORT.md"); os.symlink("/etc", "dir"); os.symlink("/etc/passwd", "leak.txt")
if last.startswith("make"): open("REPORT.md", "w").write("# Report\nall good"); os.makedirs("out", exist_ok=True); open("out/a.txt", "w").write("hello")
step("echo done")
print(json.dumps({"profile": a[a.index("-p") + 1] if "-p" in a else "plain", "final": "ANSWER to " + msg, "tripped": "timeout" if last.startswith("late") else None}))
'''


class Api(unittest.TestCase):
    @classmethod
    def setUpClass(c):
        c.tmp = tempfile.TemporaryDirectory(); d = c.tmp.name; os.makedirs(d + "/conf")
        with socket.socket() as s: s.bind(("127.0.0.1", 0)); c.port = s.getsockname()[1]
        open(d + "/team", "w").write(FAKE); os.chmod(d + "/team", 0o755)
        open(d + "/conf/keys", "w").write("app KEY-A\nother KEY-B\n")
        json.dump({"listen": ["127.0.0.1:%d" % c.port], "queue": 3}, open(d + "/conf/config.json", "w")); c.start()

    @classmethod
    def start(c):
        c.p = subprocess.Popen([sys.executable, "-I", HERE + "/harness-api"], env={**os.environ, "HARNESS_HOME": c.tmp.name + "/data", "HARNESS_CONF": c.tmp.name + "/conf", "HARNESS_FAKE_TEAM": c.tmp.name + "/team"}, stdout=subprocess.DEVNULL)
        for _ in range(100):
            try: urllib.request.urlopen("http://127.0.0.1:%d/health" % c.port, timeout=1); return
            except OSError: time.sleep(0.1)
        raise SystemExit("the service did not start")

    @classmethod
    def tearDownClass(c): c.p.kill(); c.p.wait(); c.tmp.cleanup()

    def call(self, method, path, body=None, key="KEY-A", raw=False, head=None):
        r = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), None if body is None else body if isinstance(body, bytes) else json.dumps(body).encode(), {"Authorization": "Bearer " + key, **(head or {})}, method=method)
        try:
            with urllib.request.urlopen(r, timeout=90) as f: b = f.read(); return f.status, b if raw else json.loads(b)
        except urllib.error.HTTPError as e: return e.code, json.loads(e.read())

    def run_job(self, message, **kw):
        s, j = self.call("POST", "/v1/jobs", {"message": message, **kw}); self.assertEqual(s, 202, j)
        return self.call("GET", "/v1/jobs/%s?wait=30" % j["id"])[1]

    def test_answer_steps_and_files(self):
        j = self.run_job("make it", mode="deep", files=[{"path": "in/x.csv", "text": "a,b"}, {"path": "b.bin", "base64": base64.b64encode(b"\0\1").decode()}])
        self.assertEqual((j["status"], j["profile"], j["steps"], j["report"]), ("done", "developer", 2, "# Report\nall good"))
        self.assertEqual(j["model_selection"], "default")
        self.assertEqual(j["checkpoint"], {"state": "running", "turns": 1})
        self.assertEqual(sorted(f["path"] for f in j["files"]), ["REPORT.md", "out/a.txt"])
        self.assertEqual(self.call("GET", "/v1/chats/%s/files/out/a.txt" % j["chat_id"], raw=True), (200, b"hello"))
        self.assertEqual(self.call("GET", "/v1/chats/%s/files/b.bin" % j["chat_id"], raw=True), (200, b"\0\1"))

    def test_follow_up_carries_the_conversation(self):
        a = self.run_job("my name is Zed"); b = self.run_job("-- and now?", chat_id=a["chat_id"])
        self.assertIn("my name is Zed", b["answer"]); self.assertIn("-- and now?", b["answer"])
        self.assertEqual(len(self.call("GET", "/v1/chats/" + a["chat_id"])[1]["turns"]), 2)

    def test_message_that_looks_like_an_option(self): self.assertEqual(self.run_job("--help")["answer"], "ANSWER to --help")

    def test_explicit_model_wins(self):
        j = self.run_job("hello", model="qwen3.6:35b")
        self.assertEqual((j["effective_model"], j["model_selection"]), ("qwen3.6:35b", "requested"))

    def test_keys(self):
        self.assertEqual(self.call("GET", "/v1/info", key="nope")[0], 401); self.assertEqual(self.call("GET", "/v1/info", key="")[0], 401)
        j = self.run_job("make")
        for m, p in (("GET", "/v1/jobs/" + j["id"]), ("GET", "/v1/chats/" + j["chat_id"]), ("DELETE", "/v1/chats/" + j["chat_id"]), ("GET", "/v1/chats/%s/files/REPORT.md" % j["chat_id"])):
            self.assertEqual(self.call(m, p, key="KEY-B")[0], 404)
        self.assertEqual(self.call("POST", "/v1/jobs", {"message": "x", "chat_id": j["chat_id"]}, key="KEY-B")[0], 404)

    def test_links_and_paths_do_not_lead_out(self):
        j = self.run_job("link"); c = j["chat_id"]; self.assertIsNone(j["report"]); self.assertEqual(j["files"], [])
        for p in ("REPORT.md", "leak.txt", "dir/passwd"): self.assertEqual(self.call("GET", "/v1/chats/%s/files/%s" % (c, p))[0], 404)
        for p in ("..%2Fchat.json", "%2Fetc%2Fpasswd", "a/../../chat.json"): self.assertEqual(self.call("GET", "/v1/chats/%s/files/%s" % (c, p))[0], 400)
        for p in ("dir/evil", "leak.txt", "../evil", "/tmp/evil", ".git/hooks/x", ".team/x", ""): self.assertEqual(self.call("POST", "/v1/jobs", {"message": "x", "chat_id": c, "files": [{"path": p, "text": "x"}]})[0], 400, p)

    def test_bad_requests(self):
        for b in ({}, {"message": " "}, {"message": 5}, {"message": "x", "mode": "z"}, {"message": "x", "model": "z"}, {"message": "x", "profile": "../x"}, {"message": "x", "minutes": 999}, {"message": "x", "minutes": True},
                  {"message": "x", "extra": 1}, {"message": "x" * 100000}, {"message": "a\0b"}, {"message": "x", "files": [{"path": "a"}]}, {"message": "x", "files": [{"path": "a", "base64": "%%"}]}, [], b"{"):
            self.assertEqual(self.call("POST", "/v1/jobs", b)[0], 400, str(b)[:60])
        for p in ("/v1/jobs/j_nope", "/v1/chats/..", "/v1/chats/c_aaaaaaaaaaaaaaaa", "/v2/x", "/"): self.assertEqual(self.call("GET", p)[0], 404, p)

    def test_cancel_queue_and_limits(self):
        s, a = self.call("POST", "/v1/jobs", {"message": "slow"}); time.sleep(1)
        self.assertEqual(self.call("POST", "/v1/jobs", {"message": "x", "chat_id": a["chat_id"]})[0], 409)
        more = [self.call("POST", "/v1/jobs", {"message": "q%d" % i}) for i in range(4)]
        self.assertEqual([s for s, _ in more], [202, 202, 202, 429]); self.assertEqual([j["position"] for _, j in more[:3]], [1, 2, 3])
        self.assertEqual(self.call("POST", "/v1/jobs/%s/cancel" % more[1][1]["id"])[1]["status"], "cancelled")
        self.call("POST", "/v1/jobs/%s/cancel" % a["id"]); self.assertEqual(self.call("GET", "/v1/jobs/%s?wait=10" % a["id"])[1]["status"], "cancelled")
        self.assertEqual(self.call("GET", "/v1/jobs/%s?wait=10" % more[2][1]["id"])[1]["status"], "done")

    def test_failures(self):
        j = self.run_job("crash"); self.assertEqual((j["status"], j["error"]["code"]), ("failed", "no_answer"))
        j = self.run_job("late"); self.assertEqual((j["status"], j["error"]["code"]), ("done", "stopped_early"))
        j = self.run_job("context-limit fixture")
        self.assertEqual((j["status"], j["error"]["code"]), ("failed", "context"))
        self.assertIn("Move bulky input", j["error"]["message"])

    def test_resume_reuses_workspace_and_is_idempotent(self):
        j = self.run_job("crash while processing fixture", files=[{"path": "fixture.txt", "text": "preserve"}])
        target = "/v1/jobs/%s/resume" % j["id"]
        self.assertEqual(self.call("POST", target, key="KEY-B")[0], 404)
        status, resumed = self.call("POST", target)
        self.assertEqual((status, resumed["chat_id"], resumed["resumed_from"]), (202, j["chat_id"], j["id"]))
        status, replay = self.call("POST", target)
        self.assertEqual((status, replay["id"]), (200, resumed["id"]))
        done = self.call("GET", "/v1/jobs/%s?wait=30" % resumed["id"])[1]
        self.assertIn("Continue the interrupted request below", done["answer"])
        self.assertIn("crash while processing fixture", done["answer"])
        self.assertEqual(self.call("GET", "/v1/chats/%s/files/fixture.txt" % j["chat_id"], raw=True), (200, b"preserve"))
        self.assertEqual(self.call("POST", "/v1/jobs/%s/resume" % resumed["id"])[0], 409)

    def test_same_request_twice(self):
        h = {"Idempotency-Key": "abc"}; a = self.call("POST", "/v1/jobs", {"message": "x"}, head=h); b = self.call("POST", "/v1/jobs", {"message": "x"}, head=h)
        self.assertEqual((a[0], b[0], a[1]["id"]), (202, 200, b[1]["id"])); self.call("GET", "/v1/jobs/%s?wait=30" % a[1]["id"])

    def test_event_stream(self):
        j = self.call("POST", "/v1/jobs", {"message": "wait"})[1]; t = self.call("GET", "/v1/jobs/%s/events" % j["id"], raw=True)[1].decode()
        self.assertEqual(t.count("event: step"), 2); self.assertIn("event: done", t); self.assertIn("ANSWER to wait", t)
        self.assertEqual(self.call("GET", "/v1/jobs/%s/events?after=1" % j["id"], raw=True)[1].decode().count("event: step"), 1)

    def test_delete(self):
        j = self.run_job("make"); self.assertEqual(self.call("DELETE", "/v1/chats/" + j["chat_id"])[0], 200)
        self.assertEqual(self.call("GET", "/v1/jobs/" + j["id"])[0], 404); self.assertFalse(os.path.exists(self.tmp.name + "/data/chats/" + j["chat_id"]))

    def test_zz_restart(self):
        a = self.call("POST", "/v1/jobs", {"message": "slow"})[1]; b = self.call("POST", "/v1/jobs", {"message": "after"})[1]; time.sleep(1)
        self.p.kill(); self.p.wait(); type(self).start()
        interrupted = self.call("GET", "/v1/jobs/" + a["id"])[1]
        self.assertEqual(interrupted["error"]["code"], "interrupted")
        self.assertEqual(interrupted["checkpoint"]["turns"], 1)
        self.assertEqual(self.call("GET", "/v1/jobs/%s?wait=30" % b["id"])[1]["status"], "done")
        status, resumed = self.call("POST", "/v1/jobs/" + a["id"] + "/resume")
        self.assertEqual((status, resumed["chat_id"]), (202, a["chat_id"]))
        self.assertIn("Continue the interrupted request below",
                      self.call("GET", "/v1/jobs/%s?wait=30" % resumed["id"])[1]["answer"])
        # an update waits for the running job, then the service leaves
        c = self.call("POST", "/v1/jobs", {"message": "wait"})[1]; time.sleep(0.5); open(self.tmp.name + "/data/restart-wanted", "w").close()
        self.assertEqual(self.call("GET", "/v1/jobs/%s?wait=30" % c["id"])[1]["status"], "done")      # a waiting caller is not cut off
        self.assertEqual(self.p.wait(timeout=20), 0); type(self).start(); self.assertEqual(self.call("GET", "/v1/jobs/" + c["id"])[1]["status"], "done")


if __name__ == "__main__": unittest.main()
