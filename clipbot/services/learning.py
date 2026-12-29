"""Small, genuine CPU preference model; validated on entirely unseen VOD jobs.
No pickle, cloud, heavy ML wheel or arbitrary code loading. Uses regularized
logistic regression in NumPy; avoids mixing old raw scores with labels.
"""
from __future__ import annotations
import hashlib
import json
import math
import numpy as np

FEATURES=("score_speech","score_text_cues","score_audio","score_peak","audio_burst",
          "visual_motion","visual_sustained","visual_detail","semantic_score","semantic_visual",
          "visual_available","semantic_available","cat_funny","cat_epic","cat_emotional","base_score")
MINIMUM=30
VERSION=2


def vector(f):
    result=[]
    for key in FEATURES:
        try:
            v=float(f.get(key,0)) if not key.startswith("cat_") else float(f.get("category")==key[4:])
            result.append(max(0.,min(1.,v)) if math.isfinite(v) else 0.)
        except (TypeError,ValueError): result.append(0.)
    return result


def sigmoid(v):
    return 1/(1+np.exp(-np.clip(v,-30,30)))


def auc(y,p):
    good=p[y==1]; bad=p[y==0]
    if not len(good) or not len(bad): return .5
    # Rank by binary searches instead of allocating an N² matrix.
    bad=np.sort(bad)
    left=np.searchsorted(bad,good,"left"); right=np.searchsorted(bad,good,"right")
    return float(np.mean((left+right)/(2*len(bad))))


def fit(x,y):
    # Class-balanced fit; mild L2 prevents overfitting small personal datasets.
    x=np.column_stack([np.ones(len(x)),x])
    weights=np.where(y==1,.5/max(1,np.sum(y==1)),.5/max(1,np.sum(y==0)))
    w=np.zeros(x.shape[1])
    for _ in range(350):
        grad=x.T@((sigmoid(x@w)-y)*weights)
        grad[1:]+=.035*w[1:]
        w-=.8*grad
    return w


def build(rows):
    x=[]; y=[]; groups=[]; base=[]
    for row in rows:
        if row.get("reason") in {"Плохой монтаж / субтитры","Нет предыстории","Обрезана развязка"}: continue
        try: f=json.loads(row["features_json"])
        except (ValueError,TypeError): continue
        if not isinstance(f,dict) or not f.get("ranker") or f.get("ranker")=="manual_hint" or row["rating"] not in (-1,1): continue
        # Old feedback still helps on common audio/speech features.
        if "base_score" not in f:
            f["base_score"]=.3*vector(f)[0]+.3*vector(f)[1]+.25*vector(f)[2]+.15*vector(f)[3]
        x.append(vector(f)); y.append(int(row["rating"]==1))
        groups.append(str(row.get("group_id") or row.get("job_id") or "unknown"))
        base.append(vector(f)[-1])
    status={"version":VERSION,"samples":len(x),"likes":sum(y),"dislikes":len(y)-sum(y),"active":False}
    if len(x)<MINIMUM or min(sum(y),len(y)-sum(y))<8:
        return dict(status,reason="Нужно 30+ оценок, минимум 8 каждого типа")
    x=np.array(x); y=np.array(y); base=np.array(base); groups=np.array(groups)
    unique=sorted(set(groups),key=lambda g:hashlib.sha256(g.encode()).hexdigest())
    if len(unique)<3: return dict(status,reason="Нужны оценки минимум из трёх разных записей")
    # Deterministic disjoint group holdout. Never split clips from one VOD.
    test_groups=set(unique[:max(1,len(unique)//4)])
    test=np.isin(groups,list(test_groups)); train=~test
    if len(set(y[test]))<2 or len(set(y[train]))<2 or sum(test)<6 or sum(train)<16:
        return dict(status,reason="В отложенной выборке пока мало обеих оценок")
    w=fit(x[train],y[train])
    prediction=sigmoid(w[0]+x[test]@w[1:])
    baseline_auc=auc(y[test],base[test])
    model_auc=auc(y[test],prediction)
    blended_auc=auc(y[test],.65*base[test]+.35*prediction)
    status.update(test_samples=int(sum(test)),baseline_auc=round(baseline_auc,3),
                  model_auc=round(model_auc,3),blended_auc=round(blended_auc,3))
    if blended_auc<=baseline_auc+.005:
        return dict(status,reason="Персональный отбор пока не превзошёл базовый на новых VOD")
    return dict(status,active=True,weights=w.tolist(),reason="Персональный ранжировщик активен")


def train_if_needed(database):
    rows=database.fetch_all("""SELECT feedback.rating,feedback.reason,feedback.features_json,feedback.job_id,
        COALESCE(NULLIF(feedback.source_group,''),jobs.source_url,feedback.job_id,'unknown') AS group_id
        FROM feedback LEFT JOIN jobs ON jobs.id=feedback.job_id
        WHERE feedback.clip_id IS NOT NULL ORDER BY feedback.created_at DESC LIMIT 5000""")
    signature=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()
    old=database.fetch_one("SELECT signature,state_json FROM ranker_state WHERE id=1")
    if old and old["signature"]==signature:
        try:
            state=json.loads(old["state_json"])
            if state.get("version")==VERSION: return state
        except (ValueError,TypeError): pass
    state=build(rows)
    database.execute("INSERT OR REPLACE INTO ranker_state(id,signature,state_json) VALUES(1,?,?)",
                     (signature,json.dumps(state,ensure_ascii=False)))
    return state


def predictor(state):
    if not state.get("active"): return None
    w=np.asarray(state.get("weights",[]),dtype=float)
    if w.shape!=(len(FEATURES)+1,) or not np.isfinite(w).all(): return None
    return lambda f:float(sigmoid(w[0]+np.asarray(vector(f))@w[1:]))
