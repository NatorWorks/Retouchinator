"""Erzeugt Trainingspaare: echte Fotos (CC BY) + physikalisch nachgebildetes Rauschen bzw. Sterne."""
import numpy as np, cv2, glob, os
R=np.random.default_rng
def fractal(r,n,beta):
    f=np.fft.rfft2(r.standard_normal((n,n)).astype(np.float32)); y=np.fft.fftfreq(n)[:,None]; x=np.fft.rfftfreq(n)[None]
    k=np.sqrt(x*x+y*y); k[0,0]=1; a=np.fft.irfft2(f/k**beta,s=(n,n)).astype(np.float32); a-=a.min(); return a/(a.max()+1e-6)
def rot(r,p):
    p=np.rot90(p,r.integers(4)); return p[:,::-1] if r.random()<.5 else p
def star_layer(r,n,dens=None):
    """linearer Sternenhimmel n x n x 3"""
    S=np.zeros((n,n,3),np.float32); d=dens if dens is not None else 10**r.uniform(-4.3,-2.0)
    m=min(int(r.poisson(d*n*n)),260); fw=float(np.exp(r.uniform(np.log(1.3),np.log(7)))); beta=r.uniform(2.2,4.5)
    ell=r.uniform(.8,1); th=r.uniform(0,np.pi); spikes=r.random()<.25; sa=r.uniform(0,np.pi/2); off=r.normal(0,.12,(3,2))*(r.random()<.5)
    halo=r.uniform(0,.02) if r.random()<.5 else 0
    fl=0.004*(1-r.random(m))**(-1/r.uniform(.6,1.1)); fl=np.minimum(fl,60)
    for f in fl:
        cx,cy=r.uniform(-4,n+4,2); rad=int(min(n,max(4,fw*(1.5+ (f/0.00015)**(1/(2*beta)) )+ (30 if spikes and f>1 else 0)))); rad=min(rad,150)
        x0,x1=max(0,int(cx)-rad),min(n,int(cx)+rad+1); y0,y1=max(0,int(cy)-rad),min(n,int(cy)+rad+1)
        if x1<=x0 or y1<=y0: continue
        t=r.normal(0,.35); col=np.array([1+t,1,1-t],np.float32).clip(.25,2)
        yy,xx=np.mgrid[y0:y1,x0:x1].astype(np.float32); W=np.clip((1-np.hypot(xx-cx,yy-cy)/(rad+1e-3))*4,0,1); a2=(fw/2)**2/(2**(1/beta)-1)
        for c in range(3):
            dx=xx-cx-off[c,0]*fw; dy=yy-cy-off[c,1]*fw; u=dx*np.cos(th)+dy*np.sin(th); v=(-dx*np.sin(th)+dy*np.cos(th))/ell
            p=(1+(u*u+v*v)/a2)**-beta
            if halo: p=p+halo*np.exp(-np.sqrt(dx*dx+dy*dy)/(fw*2.5))
            if spikes and f>.3:
                u=dx*np.cos(sa)+dy*np.sin(sa); v=-dx*np.sin(sa)+dy*np.cos(sa); w=fw*.3
                p=p+.05*(np.exp(-np.abs(u)/(fw*4)-(v/w)**2)+np.exp(-np.abs(v)/(fw*4)-(u/w)**2))
            S[y0:y1,x0:x1,c]+=f*col[c]*p*W
    return S
class Synth:
    def __init__(s,files,n=128):
        s.im=[cv2.imread(f)[:,:,::-1].copy() for f in files]; s.n=n
    def photo(s,r,n):
        im=s.im[r.integers(len(s.im))]; H,W=im.shape[:2]; z=n
        if r.random()<.3: z=min(int(n*r.uniform(1,2.5)),H)
        y,x=r.integers(H-z+1),r.integers(W-z+1); p=im[y:y+z,x:x+z].astype(np.float32)/255
        if z!=n: p=cv2.resize(p,(n,n),interpolation=cv2.INTER_AREA)
        return rot(r,p)
    def sky(s,r,n):
        """linearer Himmelshintergrund: Nebel, Dunkelwolken, Galaxien, Fotostruktur"""
        base=r.uniform(.002,.05,3)*(.5+.5*r.random()); L=np.ones((n,n,3),np.float32)*base
        k=r.random()
        if k<.75:
            for _ in range(r.integers(1,4)):
                a=fractal(r,n,r.uniform(1.1,2.2)); a=a if r.random()<.6 else 1-np.abs(2*a-1); a=np.clip((a-r.uniform(.1,.5))*1.6,0,None)**r.uniform(1,3)
                L+=a[...,None]*r.uniform(0,1,3).astype(np.float32)*10**r.uniform(-2.2,-.6)
            if r.random()<.5: L*=(1-r.uniform(.3,.95)*np.clip(fractal(r,n,1.5)*2-.8,0,1))[...,None]
        if k>.55:
            p=s.photo(r,n); p=cv2.GaussianBlur(p,(0,0),r.uniform(.6,4)); L+=(p**2.2)*10**r.uniform(-2.2,-.5)
        if r.random()<.25:
            cx,cy=r.uniform(0,n,2); yy,xx=np.mgrid[:n,:n].astype(np.float32); t=r.uniform(0,3.14); q=r.uniform(.25,1); re=r.uniform(8,40)
            u=(xx-cx)*np.cos(t)+(yy-cy)*np.sin(t); v=(-(xx-cx)*np.sin(t)+(yy-cy)*np.cos(t))/q; rr=np.sqrt(u*u+v*v+4)
            g=np.exp(-rr/re)*(1+.4*np.cos(2*np.arctan2(v,u)-3*np.log(rr))*r.random()); L+=g[...,None]*r.uniform(.6,1.1,3).astype(np.float32)*10**r.uniform(-1.5,-.3)
        return L.astype(np.float32)
    def stretch(s,r):
        k=r.random(); m=10**r.uniform(-2.2,-.5)
        if k<.5: return lambda x:(lambda c:((m-1)*c)/((2*m-1)*c-m))(np.clip(x,0,1))
        if k<.85:
            a=1/m*r.uniform(.5,2); return lambda x:np.arcsinh(a*np.clip(x,0,1))/np.arcsinh(a)
        return lambda x:np.clip(x,0,1)**(1/2.4)
    def stars(s,r):
        n=s.n; L=s.sky(r,n); S=star_layer(r,n); T=s.stretch(r)
        if r.random()<.35: S=cv2.GaussianBlur(S,(0,0),r.uniform(.4,1))
        nz=r.standard_normal((n,n,3)).astype(np.float32)*10**r.uniform(-3,-1.3)
        if r.random()<.5: nz=cv2.GaussianBlur(nz,(0,0),.7)*1.8
        g=np.sqrt(np.maximum(T(L),.02)); x=np.clip(T(L+S)+nz*g*.5,0,1); y=np.clip(T(L)+nz*g*.5,0,1)
        if r.random()<.15:
            p=s.photo(r,n); return p,p,np.zeros((n,n,1),np.float32)   # ohne Sterne: Bild bleibt unveraendert
        return x,y,(np.abs(x-y).max(2,keepdims=True)>.02).astype(np.float32)
    def noise(s,r):
        n=s.n
        if r.random()<.18:
            T=s.stretch(r); y=np.clip(T(s.sky(r,n)+star_layer(r,n)),0,1)
        else:
            y=s.photo(r,n)
            if r.random()<.3: y=y*r.uniform(.15,.8)
        y=y.astype(np.float32).copy(); sg=0 if r.random()<.04 else np.exp(r.uniform(np.log(1.5),np.log(70)))/255
        e=r.standard_normal((n,n,3)).astype(np.float32); k=r.random()
        if k<.35: # Bayer-aehnlich: Farbkanaele aus groeberem Raster
            for c,z in ((0,2),(1,1),(2,2)):
                if z>1: e[...,c]=cv2.resize(e[::2,::2,c],(n,n),interpolation=cv2.INTER_LINEAR)
            e=cv2.GaussianBlur(e,(0,0),.55)
        elif k<.65: e=cv2.GaussianBlur(e,(0,0),r.uniform(.4,1.5))
        if r.random()<.5: # Farbrauschen
            lum=e.mean(2,keepdims=True); e=lum*r.uniform(.6,1.8)+(e-lum)*r.uniform(.5,2)
        e/=e.std()+1e-6
        a=r.random(); e*=sg*np.sqrt(a+(1-a)*np.maximum(y,.01)/.4)
        x=y+e
        if r.random()<.25 and sg>0:
            q=int(r.integers(55,97)); u=cv2.imencode('.jpg',(np.clip(x,0,1)*255+.5).astype(np.uint8)[:,:,::-1],[1,q])[1]; x=cv2.imdecode(u,1)[:,:,::-1].astype(np.float32)/255
        x=np.clip(x,0,1); m=np.sqrt(np.maximum(cv2.blur((x-y)**2,(33,33)).mean(2,keepdims=True),0))
        if r.random()<.35: m=m*r.uniform(.8,1.25)
        return np.concatenate([x,m],2),y,None
