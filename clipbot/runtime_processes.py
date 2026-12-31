"""Ownership-scoped shutdown for local media/AI helpers, not system Python."""
from __future__ import annotations
import logging
import os
import subprocess
import threading
import psutil

log=logging.getLogger(__name__)
# yt-dlp also launches helpers internally. Only known runtime executables
# descended from THIS process are eligible; browsers and unrelated AI stay open.
HELPERS={"ffmpeg","ffprobe","ollama","ollama_llama_server","ollama runner",
         "deno","node","yt-dlp","nvidia-smi","winget"}
class RuntimeChildren:
    def __init__(self):
        self.lock=threading.RLock()
        self.processes={}
        self.closing=False

    def _remember(self,p):
        try:
            if p.is_running(): self.processes[(p.pid,p.create_time())]=p
        except psutil.Error: pass

    def popen(self,*args,**kwargs):
        with self.lock:
            if self.closing: raise InterruptedError("Приложение завершает работу")
            child=subprocess.Popen(*args,**kwargs)
            try: self._remember(psutil.Process(child.pid))
            except psutil.Error: pass
            return child

    def collect(self):
        with self.lock:
            for key,p in list(self.processes.items()):
                if not p.is_running(): self.processes.pop(key,None)
            try:
                for p in psutil.Process(os.getpid()).children(recursive=True):
                    try:
                        name=p.name().casefold().removesuffix(".exe")
                        if name in HELPERS or name.startswith("ollama_llama_server"):
                            self._remember(p)
                    except psutil.Error: pass
            except psutil.Error: pass

    def begin_close(self):
        with self.lock:
            self.closing=True
            self.collect()

    def terminate(self):
        # Capture descendants before their parent exits. psutil sends signals
        # only to the same PID/creation-time identity, not a recycled PID.
        with self.lock:
            self.collect()
            processes=list(self.processes.values())
        for p in reversed(processes):
            try: p.terminate()
            except psutil.Error: pass
        _,alive=psutil.wait_procs(processes,timeout=1)
        for p in alive:
            try: p.kill()
            except psutil.Error: pass
        psutil.wait_procs(alive,timeout=1)

runtime=RuntimeChildren()
