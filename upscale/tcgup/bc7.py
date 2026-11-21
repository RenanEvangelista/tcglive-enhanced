# BC7 modo 6 (1 subconjunto, endpoints RGBA 7 bits + p-bit, índices de 4 bits)
import numpy as np
W4=np.array([0,4,9,13,17,21,26,30,34,38,43,47,51,55,60,64],np.int32)
def _put(lo,hi,val,start,width):
    val=val.astype(np.uint64)&np.uint64((1<<width)-1)
    for b in range(width):
        bit=(val>>np.uint64(b))&np.uint64(1); pos=start+b
        if pos<64: lo|=bit<<np.uint64(pos)
        else: hi|=bit<<np.uint64(pos-64)
def _get(lo,hi,start,width):
    v=np.zeros(lo.shape,np.uint64)
    for b in range(width):
        pos=start+b
        bit=(lo>>np.uint64(pos))&np.uint64(1) if pos<64 else (hi>>np.uint64(pos-64))&np.uint64(1)
        v|=bit<<np.uint64(b)
    return v.astype(np.int64)
def _palette(e0,e1):  # e: n,4 int 0..255 -> n,16,4
    return ((64-W4)[None,:,None]*e0[:,None,:]+W4[None,:,None]*e1[:,None,:]+32)>>6
def _quant(e):  # n,4 float -> melhor (c7, p) com p compartilhado
    best=None
    for p in (0,1):
        c=np.clip(np.round((e-p)/2),0,127).astype(np.int64); v=(c<<1)|p
        err=((v-e)**2).sum(1)
        if best is None: best=(c,np.full(len(e),p),v,err)
        else:
            m=err<best[3]; best=(np.where(m[:,None],c,best[0]),np.where(m,p,best[1]),np.where(m[:,None],v,best[2]),np.where(m,err,best[3]))
    return best[0],best[1],best[2]
def encode(px, refine=2):
    h,w,_=px.shape; B=px.reshape(h//4,4,w//4,4,4).transpose(0,2,1,3,4).reshape(-1,16,4).astype(np.float32); n=len(B)
    mean=B.mean(1,keepdims=True); d=B-mean; cov=np.einsum('nki,nkj->nij',d,d); v=np.ones((n,4),np.float32)
    for _ in range(10): v=np.einsum('nij,nj->ni',cov,v); v/=np.linalg.norm(v,axis=1,keepdims=True)+1e-9
    t=np.einsum('nki,ni->nk',d,v); e0=mean[:,0]+t.min(1)[:,None]*v; e1=mean[:,0]+t.max(1)[:,None]*v
    for it in range(refine+1):
        c0,p0,q0=_quant(np.clip(e0,0,255)); c1,p1,q1=_quant(np.clip(e1,0,255))
        pal=_palette(q0,q1).astype(np.float32)
        idx=((B[:,:,None,:]-pal[:,None,:,:])**2).sum(-1).argmin(2)
        if it==refine: break
        # ajuste por mínimos quadrados dos endpoints dado os índices
        a=(64-W4[idx])/64.0; b=W4[idx]/64.0
        aa=(a*a).sum(1); bb=(b*b).sum(1); ab=(a*b).sum(1); det=aa*bb-ab*ab
        ax=np.einsum('nk,nkc->nc',a,B); bx=np.einsum('nk,nkc->nc',b,B)
        ok=np.abs(det)>1e-6
        ne0=(bb[:,None]*ax-ab[:,None]*bx)/np.where(ok,det,1)[:,None]; ne1=(aa[:,None]*bx-ab[:,None]*ax)/np.where(ok,det,1)[:,None]
        e0=np.where(ok[:,None],ne0,e0); e1=np.where(ok[:,None],ne1,e1)
    # âncora: índice 0 deve ter MSB=0
    sw=idx[:,0]>=8
    c0,c1=np.where(sw[:,None],c1,c0),np.where(sw[:,None],c0,c1); p0,p1=np.where(sw,p1,p0),np.where(sw,p0,p1)
    idx=np.where(sw[:,None],15-idx,idx)
    lo=np.zeros(n,np.uint64); hi=np.zeros(n,np.uint64)
    _put(lo,hi,np.full(n,1<<6),0,7)  # modo 6
    pos=7
    for ch in range(4):
        _put(lo,hi,c0[:,ch],pos,7); pos+=7; _put(lo,hi,c1[:,ch],pos,7); pos+=7
    _put(lo,hi,p0,pos,1); pos+=1; _put(lo,hi,p1,pos,1); pos+=1
    _put(lo,hi,idx[:,0],pos,3); pos+=3
    for i in range(1,16): _put(lo,hi,idx[:,i],pos,4); pos+=4
    assert pos==128
    return np.stack([lo,hi],1).astype('<u8').tobytes()
def decode(raw,w,h):  # só modo 6 (verificação)
    a=np.frombuffer(raw,'<u8').reshape(-1,2); lo,hi=a[:,0].copy(),a[:,1].copy()
    assert (_get(lo,hi,0,7)==64).all(), "bloco não-modo-6"
    pos=7; e0=np.zeros((len(lo),4),np.int64); e1=e0.copy()
    for ch in range(4):
        e0[:,ch]=_get(lo,hi,pos,7); pos+=7; e1[:,ch]=_get(lo,hi,pos,7); pos+=7
    p0=_get(lo,hi,pos,1); p1=_get(lo,hi,pos+1,1); pos+=2
    e0=(e0<<1)|p0[:,None]; e1=(e1<<1)|p1[:,None]
    idx=[_get(lo,hi,pos,3)]; pos+=3
    for i in range(15): idx.append(_get(lo,hi,pos,4)); pos+=4
    idx=np.stack(idx,1); pal=_palette(e0,e1)
    px=np.take_along_axis(pal,idx[...,None].repeat(4,-1),1)
    return px.reshape(h//4,w//4,4,4,4).transpose(0,2,1,3,4).reshape(h,w,4).astype(np.uint8)
