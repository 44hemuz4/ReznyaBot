"""Conservative local highlight signals and edit decisions (no cloud/API)."""
from __future__ import annotations
import re
import wave
import math
import numpy as np

GAME_PROFILES = {
    "": ("Любая игра", ""),
    "dota": ("Dota 2", "Ищи неожиданные смерти, промахи способностей, комичные ошибки, рейдж, камбэки, спасения и решающие драки. Обычный фарм и меню неинтересны."),
    "minecraft": ("Minecraft", "Ищи неожиданные смерти, ловушки, провалы строительства, редкие находки, смешные взаимодействия и победы."),
    "shooter": ("Шутеры", "Ищи clutch, неожиданные промахи, смешные смерти, спасения и редкие удачные серии; обычную стрельбу не считать событием."),
    "horror": ("Хорроры", "Ищи внезапные испуги, реакции, неожиданные провалы, смешные диалоги и побеги."),
    "other": ("Другие игры / общение", "Ищи понятные без контекста реакции, фейлы, шутки и неожиданные события."),
}

LAUGH_TEXT = re.compile(r"(?:[\[\(](?:смех|сме[её]тся|laughter|laughing)[\]\)]|(?:ха[ -]?){3,}|(?:хе[ -]?){3,}|(?:ах[ -]?){3,})", re.I)

def laughter_signal(wav_path, check=lambda: None):
    """Estimate laugh-like bursts, not a trained sound-event classifier.
    100ms energy modulation and repeated short voiced pulses; speech/music can
    trigger this signal, so it only boosts candidates, never asserts laughter.
    """
    values = []
    with wave.open(str(wav_path), "rb") as wav:
        if (wav.getframerate(),wav.getnchannels(),wav.getsampwidth()) != (16000,1,2):
            return []
        while True:
            check()
            raw = wav.readframes(16000)
            if not raw: break
            samples = np.frombuffer(raw, dtype="<i2").astype(np.float32)/32768
            samples = np.pad(samples, (0,16000-len(samples))).reshape(10,1600)
            rms = np.sqrt(np.mean(samples*samples,axis=1))
            threshold = max(.012,float(np.max(rms))*.42)
            active = rms > threshold
            pulses = int(np.sum(active[1:] & ~active[:-1])) + int(active[0])
            crossings = float(np.mean(samples[:,1:]*samples[:,:-1]<0))
            contrast = float(np.max(rms)-np.min(rms))
            values.append(min(1.,pulses/3)*min(1.,contrast/.08) if 2<=pulses<=4 and .015<crossings<.28 else 0.)
    return values

def requested_count(prompt,default):
    """Only explicit counts adjacent to clip/ролик; timestamps/numbers in context ignored."""
    match=re.search(r"\b(\d{1,2}|один|одну|два|две|три|четыре|пять|шесть|семь|восемь|девять|десять)\s+(?:клип(?:а|ов)?|ролик(?:а|ов)?)\b",prompt,re.I)
    if not match: return default
    raw=match.group(1).lower()
    words={"один":1,"одну":1,"два":2,"две":2,"три":3,"четыре":4,"пять":5,"шесть":6,"семь":7,"восемь":8,"девять":9,"десять":10}
    count=int(raw) if raw.isdigit() else words[raw]
    if not 1<=count<=30: raise ValueError("Количество клипов в промпте: от 1 до 30.")
    return count

def query_terms(prompt):
    terms = re.findall(r"[а-яёa-z]{3,}",prompt.lower())
    skip = {"сделай","клип","клипа","клипов","нарезку","нарезкой","нарезка","где","мои","моими","меня","когда","момент","моменты","найди","это","для"}
    return [t[:max(3,len(t)-2)] for t in terms if t not in skip][:30]

def query_hint(text, prompt, features):
    if not prompt: return 0.
    words = query_terms(prompt)
    lower = text.lower()
    relevance = sum(t in lower for t in words)/max(1,len(words))
    if re.search(r"рейдж|ору|крик|зл[оы]|rage",prompt,re.I):
        relevance += .30*features.get("audio_burst",0)+.2*features.get("score_text_cues",0)+.40*features.get("shout_signal",0)
    if re.search(r"сме|шут|смеш|рж",prompt,re.I):
        relevance += .45*features.get("laugh_signal",0)
    return min(1.,relevance)

def audience_potential(features):
    """Editorial estimate, not predicted views or a measured probability."""
    if "audience_ai" in features:
        return round(100*max(0.,min(1.,float(features["audience_ai"])) ))
    return round(100*min(1.,.35*features.get("base_score",0)+.20*features.get("score_text_cues",0)+.15*features.get("audio_burst",0)+.15*features.get("visual_sustained",0)+.15*features.get("laugh_signal",0)))

def pause_cuts(start,end,rms,segments,visual=None):
    """Cut only internal long near-silent, speech-free, visually calm spans.
    Keep edges and at least eight seconds; no speech-only cuts in game footage.
    """
    if not visual or not len(visual[0]): return []
    rows,step=visual
    local=np.asarray(rms[int(start):math.ceil(end)],dtype=float)
    if not len(local): return []
    threshold=min(350.,max(25.,float(np.percentile(local,75))*.08))
    silent=[]
    for sec in range(math.ceil(start+1),math.floor(end-1)):
        if sec>=len(rms) or rms[sec]>threshold: continue
        if any(s["start"]<sec+1.35 and s["end"]>sec-.35 for s in segments): continue
        row=rows[min(len(rows)-1,int(sec/step))]
        if row[0]>.025: continue
        silent.append(sec)
    groups=[]
    for sec in silent:
        if groups and sec==groups[-1][-1]+1: groups[-1].append(sec)
        else: groups.append([sec])
    cuts=[]; remaining=end-start
    for g in groups:
        if len(g)<4: continue
        a,b=g[0]+.5,g[-1]+.5
        if remaining-(b-a)<8: continue
        cuts.append((round(a-start,3),round(b-start,3))); remaining-=b-a
    return cuts

def kept_intervals(duration,cuts):
    out=[]; pos=0.
    for a,b in cuts:
        if not (pos<=a<b<=duration): raise ValueError("Invalid pause interval")
        if a>pos: out.append((pos,a))
        pos=b
    if pos<duration: out.append((pos,duration))
    return out
