"""Local YAMNet audio-event inference, verified ONNX weights, no audio upload.

Google YAMNet (Apache 2.0), converted by mydubber-org:
https://huggingface.co/mydubber-org/yamnet-onnx
Class mapping: https://github.com/tensorflow/models/blob/master/research/audioset/yamnet/yamnet_class_map.csv
"""
from __future__ import annotations
import hashlib
import logging
import wave
import math
from pathlib import Path
from urllib.request import urlopen
import numpy as np

log=logging.getLogger(__name__)
MODEL_URL="https://huggingface.co/mydubber-org/yamnet-onnx/resolve/main/yamnet.onnx"
MODEL_SHA256="844ee869ca5426d12c6aa1876280c40099487bda74827da1ccbeeaffbe7143dd"
MAX_BYTES=25*1024**2

def verified_model(root,check,report):
    path=Path(root)/"yamnet"/"yamnet.onnx"; path.parent.mkdir(parents=True,exist_ok=True)
    if path.is_file() and path.stat().st_size<=MAX_BYTES and hashlib.sha256(path.read_bytes()).hexdigest()==MODEL_SHA256: return path
    report("Загрузка модели YAMNet · около 15 МБ (однократно)")
    tmp=path.with_suffix(".partial")
    try:
        sha=hashlib.sha256(); size=0
        with urlopen(MODEL_URL,timeout=20) as response,tmp.open("wb") as file:
            while True:
                check(); block=response.read(128*1024)
                if not block: break
                size+=len(block)
                if size>MAX_BYTES: raise ValueError("Размер YAMNet превышает лимит")
                sha.update(block); file.write(block)
        if sha.hexdigest()!=MODEL_SHA256: raise ValueError("Контрольная сумма YAMNet не совпала")
        tmp.replace(path)
        return path
    finally: tmp.unlink(missing_ok=True)

def classify_waveform(wav_path,session,check,report=lambda _:None):
    """Bounded 30s windows, score laughter and shouting per second."""
    laugh=[]; shout=[]
    with wave.open(str(wav_path),"rb") as wav:
        if (wav.getframerate(),wav.getnchannels(),wav.getsampwidth())!=(16000,1,2): raise ValueError("YAMNet requires mono PCM16 16 kHz")
        total=wav.getnframes(); rate=16000
        while True:
            check(); raw=wav.readframes(30*rate)
            if not raw: break
            samples=np.frombuffer(raw,dtype="<i2").astype(np.float32)/32768
            length=math.ceil(len(samples)/rate)
            waveform=np.pad(samples,(0,max(0,rate-len(samples))))
            scores=np.asarray(session.run(None,{session.get_inputs()[0].name:waveform})[0])
            if scores.ndim!=2 or scores.shape[1]!=521 or not np.isfinite(scores).all(): raise ValueError("Некорректный выход YAMNet")
            l=np.zeros(length); s=np.zeros(length)
            for i,score in enumerate(scores):
                sec=min(length-1,int(i*.48+.48))
                l[sec]=max(l[sec],float(np.max(score[13:19])))
                s[sec]=max(s[sec],float(np.max(score[6:12])))
            laugh.extend(np.clip(l,0,1).tolist()); shout.extend(np.clip(s,0,1).tolist())
            report(f"YAMNet · поиск смеха и криков · {int(wav.tell()/max(1,total)*100)}%")
    return laugh,shout

def detect_audio_events(wav_path,root,check,report):
    """Use ONNXRuntime already used by Faster-Whisper; fall back in offline mode."""
    try:
        import onnxruntime as ort
        model=verified_model(root,check,report)
        opts=ort.SessionOptions(); opts.intra_op_num_threads=2; opts.inter_op_num_threads=1
        session=ort.InferenceSession(str(model),sess_options=opts,providers=["CPUExecutionProvider"])
        return (*classify_waveform(wav_path,session,check,report),"yamnet")
    except Exception:
        check()
        log.warning("YAMNet unavailable; falling back to acoustic hints",exc_info=True)
        from .highlights import laughter_signal
        report("YAMNet недоступна · резервные акустические признаки")
        return laughter_signal(wav_path,check),[],"heuristic"
