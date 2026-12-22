"""Compare fast_delta.py with the original of mlx-lm 0.32.2. Run inside this folder: python check.py"""
import mlx.core as mx, fast_delta as F
from mlx_lm.models.gated_delta import gated_delta_update as ref, normalize_qk
mx.random.seed(0)
def data(B,T): 
    r=mx.random.normal; q,k=normalize_qk(r((B,T,16,128)),r((B,T,16,128)),inv_scale=128**-.5,eps=1e-6); k=(k+.9*k[:,:1]); k=k/mx.linalg.norm(k,axis=-1,keepdims=True)
    return q,k,r((B,T,32,128)),r((B,T,32)),r((B,T,32)),mx.log(mx.random.uniform(0.01,16,(32,)))-5,mx.ones(32)
for T in (40,192):
    d=data(2,T); a,_=ref(*d,None,None,use_kernel=True); b,_=F.update(*d); print('T',T,'largest difference',float(mx.abs(a-b).max()),'typical size',float(mx.abs(a).mean()))
d=data(1,40); L=lambda f: (lambda q,k,v,a,b: (f(q,k,v,a,b,d[5],d[6],None,None,use_kernel=False)[0]*mx.sin(mx.arange(128))).sum())
g1=mx.grad(L(ref),argnums=(0,1,2,3,4))(*d[:5]); g2=mx.grad(L(F.update),argnums=(0,1,2,3,4))(*d[:5])
print('gradient differences',[round(float(mx.abs(x-y).max()/mx.abs(x).max()),7) for x,y in zip(g1,g2)])
