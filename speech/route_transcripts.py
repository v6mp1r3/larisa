"""Experiment: route the saved transcripts (records/transcripts.csv) with one model or two combined.

    .venv/bin/python -m speech.route_transcripts      after speech.compare_records

Every phrase is scored by a router that never trained on it, on a near copy of it, or (last block)
on that person's voice. Two models are combined by averaging their text vectors.
"""
import csv
import numpy as np
from sklearn.model_selection import StratifiedKFold
from router.common import embed,DEPARTMENTS,load_recording_texts
from router.train import load_generated,classifier,decide,NEAR_COPY
T=list(csv.DictReader(open('records/transcripts.csv',encoding='utf-8'))); lab={r['file']:r for r in csv.DictReader(open('records/labels.csv',encoding='utf-8'))}
T=[r for r in T if lab[r['file']]['department'] in DEPARTMENTS]; gold=np.array([lab[r['file']]['department'] for r in T]); who=np.array([r['file'][:3] for r in T])
_,y,tx=map(np.array,zip(*load_recording_texts())); X=embed(list(tx)); gid,gy,gt=map(np.array,zip(*load_generated())); GX=embed(list(gt)); near=GX@X.T>=NEAR_COPY
S=[k for k in T[0] if k!='file']; V={s:embed([r[s] or ' ' for r in T]) for s in S}
V['frapiz ro + whisper ru']=V['frapiz ro']+V['whisper ru']; V['parakeet + frapiz']=V['parakeet']+V['frapiz ro']
for k in list(V)[-2:]: V[k]/=np.linalg.norm(V[k],axis=1,keepdims=True)
txt=np.array([r['text'] for r in T]); f=gold=='FRAUD'
from sklearn.metrics import f1_score
def go(noisy,seeds=3,cross=False):
    out={}
    for k in V:
        if k in('text','whisper ro','whisper ro+hint','frapiz ro+hint'): continue
        acc=[];fr=[];fa=[]
        for sd in range(seeds):
            P=np.empty(len(T),object)
            for tr,te in StratifiedKFold(5,shuffle=True,random_state=sd).split(X,y):
                u=~np.isin(gid,np.unique(gid[(near[:,te]).any(1)])); held=np.isin(txt,tx[te])
                for w in (('p01','p02') if cross else (None,)):
                    i=np.where(held&((who==w) if w else True))[0]
                    A=[X[tr],GX[u]];b=[y[tr],gy[u]]
                    if noisy:
                        j=np.where(~held&((who!=w) if w else True))[0]; A+=[V[k][j]]*3; b+=[gold[j]]*3
                    m=classifier(.03).fit(np.vstack(A),np.concatenate(b)); P[i]=decide(m.predict_proba(V[k][i]),m.classes_)
            acc.append((P==gold).mean()); fr.append((P[f]=='FRAUD').sum()); fa.append((P[~f]=='FRAUD').sum())
        print(f"  {k:24} {np.mean(acc):.1%}  fraud {np.mean(fr):.1f}/{f.sum()}  false alarms {np.mean(fa):.1f}/{(~f).sum()}")
print('router trained on clean text'); go(False)
print('+ transcripts of other phrases, both voices'); go(True)
print('+ transcripts of other phrases, only the OTHER voice'); go(True,cross=True)
