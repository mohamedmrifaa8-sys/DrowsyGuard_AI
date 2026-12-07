"""Tiny background-job runner: threads for Python work, subprocesses for the project's scripts."""
import subprocess
import sys
import threading
import time
import uuid
from collections import deque


class Job:
    def __init__(self, kind, title):
        self.id = uuid.uuid4().hex[:10]
        self.kind = kind
        self.title = title
        self.status = "running"      # running | done | error | stopped
        self.progress = 0.0
        self.lines = deque(maxlen=4000)
        self.total_lines = 0
        self.result = None
        self.started = time.time()
        self.ended = None
        self.proc = None
        self.cancel = threading.Event()

    def log(self, text):
        for ln in str(text).splitlines():
            self.lines.append(ln)
            self.total_lines += 1

    def finish(self, status, result=None):
        self.status = status
        self.result = result
        self.ended = time.time()
        if status == "done":
            self.progress = 1.0

    def to_dict(self, since=0):
        lines = list(self.lines)
        base = self.total_lines - len(lines)
        start = max(0, since - base)
        return {
            "id": self.id, "kind": self.kind, "title": self.title, "status": self.status,
            "progress": self.progress, "result": self.result,
            "started": self.started, "ended": self.ended,
            "lines": lines[start:], "next": self.total_lines,
        }


class JobManager:
    def __init__(self):
        self.jobs = {}
        self.lock = threading.Lock()

    def _add(self, job):
        with self.lock:
            self.jobs[job.id] = job
            if len(self.jobs) > 30:
                for jid in sorted(self.jobs, key=lambda i: self.jobs[i].started)[:10]:
                    if self.jobs[jid].status != "running":
                        self.jobs.pop(jid, None)
        return job

    def get(self, jid):
        return self.jobs.get(jid)

    def running(self, kind):
        return next((j for j in self.jobs.values() if j.kind == kind and j.status == "running"), None)

    def run_thread(self, kind, title, fn):
        job = self._add(Job(kind, title))

        def target():
            try:
                result = fn(job)
                job.finish("stopped" if job.cancel.is_set() else "done", result)
            except Exception as exc:  # noqa: BLE001
                job.log(f"{type(exc).__name__}: {exc}")
                job.finish("error", {"error": f"{type(exc).__name__}: {exc}"})

        threading.Thread(target=target, daemon=True).start()
        return job

    def run_script(self, kind, title, script, cwd, args=()):
        job = self._add(Job(kind, title))

        def target():
            try:
                cmd = [sys.executable, "-u", str(script), *args]
                job.log("$ " + " ".join(cmd))
                job.proc = subprocess.Popen(
                    cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", bufsize=1)
                for line in job.proc.stdout:
                    job.log(line.rstrip("\n"))
                code = job.proc.wait()
                if job.cancel.is_set():
                    job.finish("stopped", {"exit_code": code})
                else:
                    job.finish("done" if code == 0 else "error", {"exit_code": code})
            except Exception as exc:  # noqa: BLE001
                job.log(f"{type(exc).__name__}: {exc}")
                job.finish("error", {"error": str(exc)})

        threading.Thread(target=target, daemon=True).start()
        return job

    def stop(self, jid):
        job = self.jobs.get(jid)
        if not job or job.status != "running":
            return False
        job.cancel.set()
        if job.proc and job.proc.poll() is None:
            job.proc.terminate()
        return True
