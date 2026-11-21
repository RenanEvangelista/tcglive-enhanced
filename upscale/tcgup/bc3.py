import numpy as np
def _565(c):
    c=c.astype(np.int32); return np.stack([((c>>11)&31)*255//31,((c>>5)&63)*255//63,(c&31)*255//31],-1)
def decode(raw,w,h):
    bl=np.frombuffer(raw[:w*h],np.uint8).reshape(-1,16); n=len(bl)
    a0=bl[:,0].astype(np.int32); a1=bl[:,1].astype(np.int32)
    ab=np.zeros(n,np.uint64)
    for i in range(6): ab|=bl[:,2+i].astype(np.uint64)<<np.uint64(8*i)
    ai=np.stack([(ab>>np.uint64(3*i))&np.uint64(7) for i in range(16)],1).astype(np.int64)
    k=np.arange(8)
    p8=np.where(k[None]==0,a0[:,None],np.where(k[None]==1,a1[:,None],((8-k[None])*a0[:,None]+(k[None]-1)*a1[:,None])//7))
    p6=np.where(k[None]==0,a0[:,None],np.where(k[None]==1,a1[:,None],((6-k[None])*a0[:,None]+(k[None]-1)*a1[:,None])//5))
    p6[:,6]=0; p6[:,7]=255
    pal_a=np.where((a0>a1)[:,None],p8,p6); A=np.take_along_axis(pal_a,ai,1)
    c=bl[:,8:16]; c0=c[:,0].astype(np.uint16)|(c[:,1].astype(np.uint16)<<8); c1=c[:,2].astype(np.uint16)|(c[:,3].astype(np.uint16)<<8)
    bits=c[:,4:8].copy().view('<u4')[:,0]; ci=np.stack([(bits>>(2*i))&3 for i in range(16)],1).astype(np.int64)
    x,y=_565(c0),_565(c1); pal=np.stack([x,y,(2*x+y)//3,(x+2*y)//3],1)
    C=np.take_along_axis(pal,ci[...,None].repeat(3,-1),1)
    px=np.concatenate([C,A[...,None]],-1).reshape(h//4,w//4,4,4,4).transpose(0,2,1,3,4).reshape(h,w,4)
    return px.astype(np.uint8)
def _to565(rgb):
    r=(rgb[...,0].astype(np.int32)*31+127)//255; g=(rgb[...,1].astype(np.int32)*63+127)//255; b=(rgb[...,2].astype(np.int32)*31+127)//255
    return (r<<11)|(g<<5)|b
def encode(px, **_):
    h,w,_=px.shape; B=px.reshape(h//4,4,w//4,4,4).transpose(0,2,1,3,4).reshape(-1,16,4).astype(np.float32); n=len(B)
    # alpha: 8-level mode, a0=max>a1=min
    amax=B[...,3].max(1); amin=B[...,3].min(1)
    a0=np.round(amax).astype(np.int32); a1=np.round(amin).astype(np.int32)
    k=np.arange(8); pal=np.where(k[None]==0,a0[:,None],np.where(k[None]==1,a1[:,None],((8-k[None])*a0[:,None]+(k[None]-1)*a1[:,None])//7))
    ai=np.abs(B[...,3][:,:,None]-pal[:,None,:]).argmin(2)
    same=a0==a1; ai[same]=0
    ab=np.zeros(n,np.uint64)
    for i in range(16): ab|=ai[:,i].astype(np.uint64)<<np.uint64(3*i)
    out=np.zeros((n,16),np.uint8); out[:,0]=a0; out[:,1]=a1
    for i in range(6): out[:,2+i]=((ab>>np.uint64(8*i))&np.uint64(255)).astype(np.uint8)
    # color: principal axis endpoints
    rgb=B[...,:3]; mean=rgb.mean(1,keepdims=True); d=rgb-mean
    cov=np.einsum('nki,nkj->nij',d,d); v=np.ones((n,3),np.float32)
    for _ in range(8): v=np.einsum('nij,nj->ni',cov,v); v/=np.linalg.norm(v,axis=1,keepdims=True)+1e-9
    t=np.einsum('nki,ni->nk',d,v); e0=mean[:,0]+t.max(1)[:,None]*v; e1=mean[:,0]+t.min(1)[:,None]*v
    c0=_to565(np.clip(e0,0,255)); c1=_to565(np.clip(e1,0,255))
    sw=c0<c1; c0,c1=np.where(sw,c1,c0),np.where(sw,c0,c1)
    x,y=_565(c0),_565(c1); pal=np.stack([x,y,(2*x+y)//3,(x+2*y)//3],1).astype(np.float32)
    ci=((rgb[:,:,None,:]-pal[:,None,:,:])**2).sum(-1).argmin(2)
    ci[c0==c1]=0
    # force 4-color mode: c0>c1 required; if equal, all index 0 already
    bits=np.zeros(n,np.uint32)
    for i in range(16): bits|=ci[:,i].astype(np.uint32)<<np.uint32(2*i)
    out[:,8]=c0&255; out[:,9]=c0>>8; out[:,10]=c1&255; out[:,11]=c1>>8
    out[:,12:16]=bits.view(np.uint8).reshape(-1,4)
    return out.tobytes()
