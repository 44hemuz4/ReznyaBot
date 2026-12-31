"""Private loopback Ollama runtime: on-demand installation, model pull, release."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import shutil
import socket
import subprocess
from ..runtime_processes import runtime
import threading
import time
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import URLError
from ..paths import MODELS_DIR, LOG_DIR

log = logging.getLogger(__name__)
MODELS = {"qwen2.5vl:3b", "qwen2.5vl:7b"}
OPENER = build_opener(ProxyHandler({}))


def locate_ollama():
    found=shutil.which("ollama")
    if found: return found
    if os.name=="nt":
        candidate=Path(os.environ.get("LOCALAPPDATA",""))/"Programs"/"Ollama"/"ollama.exe"
        if candidate.is_file(): return str(candidate)
    return None


def _flags():
    return getattr(subprocess,"CREATE_NO_WINDOW",0) if os.name=="nt" else 0


def _wait(p, check, timeout=3600):
    deadline=time.monotonic()+timeout
    try:
        while p.poll() is None:
            check()
            if time.monotonic()>deadline: raise TimeoutError("Превышено время установки AI")
            time.sleep(.25)
        if p.returncode: raise RuntimeError(f"Команда завершилась с кодом {p.returncode}")
    finally:
        if p.poll() is None:
            p.kill(); p.wait()


class LocalAI:
    def __init__(self, model, check, progress=lambda _:None):
        if model not in MODELS: raise ValueError("Неизвестная модель анализа")
        self.model=model; self.check=check; self.progress=progress
        self.server=None; self.logfile=None
        self.url=""

    def __enter__(self):
        try:
            return self.start()
        except BaseException:
            self.close()
            raise

    def start(self):
        binary=locate_ollama()
        LOG_DIR.mkdir(parents=True,exist_ok=True)
        self.logfile=(LOG_DIR/"ollama.log").open("ab")
        if not binary and os.name=="nt":
            winget=shutil.which("winget")
            if winget:
                self.progress("Установка Ollama (однократно)…")
                p=runtime.popen([winget,"install","--id","Ollama.Ollama","--exact","--silent",
                    "--accept-package-agreements","--accept-source-agreements","--disable-interactivity"],
                    stdout=self.logfile,stderr=self.logfile,creationflags=_flags())
                _wait(p,self.check)
                binary=locate_ollama()
        if not binary: raise RuntimeError("Ollama не найден. Установи Ollama и повтори задачу.")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0)); port=sock.getsockname()[1]
        self.url=f"http://127.0.0.1:{port}"
        root=MODELS_DIR/"ollama"; root.mkdir(parents=True,exist_ok=True)
        env=dict(os.environ, OLLAMA_HOST=f"127.0.0.1:{port}", OLLAMA_MODELS=str(root),
                 OLLAMA_NO_CLOUD="1", OLLAMA_NUM_PARALLEL="1", OLLAMA_MAX_LOADED_MODELS="1")
        self.server=runtime.popen([binary,"serve"],env=env,stdout=self.logfile,stderr=self.logfile,creationflags=_flags())
        for _ in range(100):
            self.check()
            if self.server.poll() is not None: raise RuntimeError("Ollama не запустился (см. logs/ollama.log)")
            try:
                tags=self._http("/api/tags",None,2)
                break
            except (OSError,URLError):
                time.sleep(.3)
        else: raise RuntimeError("Ollama не отвечает")
        if not any(m.get("name")==self.model for m in tags.get("models",[])):
            self.progress(f"Загрузка модели {self.model} (несколько ГБ, один раз)…")
            if shutil.disk_usage(root).free < (9 if self.model.endswith("7b") else 6)*1024**3:
                raise RuntimeError("Не хватает диска для модели анализа")
            p=runtime.popen([binary,"pull",self.model],env=env,stdout=self.logfile,stderr=self.logfile,creationflags=_flags())
            _wait(p,self.check)
        return self

    def _http(self, path, body, timeout):
        data=json.dumps(body).encode() if body is not None else None
        request=Request(self.url+path,data=data,headers={"Content-Type":"application/json"})
        with OPENER.open(request,timeout=timeout) as response:
            return json.loads(response.read())

    def ask(self, prompt, images=(), max_tokens=450):
        # A daemon waits for the local reply; main worker remains cancellable.
        result=[]; error=[]
        def run():
            try:
                result.append(self._http("/api/generate",dict(model=self.model,prompt=prompt,images=list(images),
                    format="json",stream=False,keep_alive="2m",options={"temperature":.2,"num_ctx":4096,"num_predict":max_tokens}),180))
            except Exception as exc: error.append(exc)
        thread=threading.Thread(target=run,daemon=True); thread.start()
        while thread.is_alive():
            self.check(); thread.join(.25)
        self.check()
        if error: raise error[0]
        obj=json.loads(result[0]["response"])
        if not isinstance(obj,dict): raise ValueError("Модель вернула не объект JSON")
        return obj

    def close(self):
        if self.server is not None:
            if self.server.poll() is None:
                # The Ollama model runner is a child process on Windows.
                import psutil
                children=[]
                try: children=psutil.Process(self.server.pid).children(recursive=True)
                except psutil.Error: pass
                self.server.terminate()
                try: self.server.wait(timeout=5)
                except subprocess.TimeoutExpired: self.server.kill(); self.server.wait()
                for child in children:
                    try: child.terminate()
                    except psutil.Error: pass
                _,alive=psutil.wait_procs(children,timeout=3)
                for child in alive:
                    try: child.kill()
                    except psutil.Error: pass
            self.server=None
        if self.logfile:
            self.logfile.close(); self.logfile=None

    def __exit__(self,*_):
        self.close()
