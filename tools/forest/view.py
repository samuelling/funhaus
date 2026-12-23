# reads a multilayer EXR; run on its own it makes a quick PNG of one
import OpenEXR,numpy as np,sys
from PIL import Image
def load(p):
    f=OpenEXR.File(p,separate_channels=True); ch={}
    for part in f.parts:
        for k,c in part.channels.items(): ch[(part.name() or '')+'|'+k]=np.asarray(c.pixels,np.float32)
    return ch
if __name__=='__main__':
    ch=load(sys.argv[1]); print({k:(v.shape,float(np.nanmin(v)),float(np.nanmax(np.where(np.isfinite(v),v,0)))) for k,v in ch.items()})
    g=lambda s:[v for k,v in ch.items() if k.endswith(s)][0]
    rgb=np.stack([g('Combined.R'),g('Combined.G'),g('Combined.B')],-1); a=g('Combined.A')
    ex=float(sys.argv[3]) if len(sys.argv)>3 else 1.0
    x=np.maximum(rgb,0)*ex; x=x*(2.51*x+.03)/(x*(2.43*x+.59)+.14); x=np.clip(x,0,1)**(1/2.2)
    x=x*a[...,None]+(1-a[...,None])*np.array([.93,.96,.99]); Image.fromarray((np.clip(x,0,1)*255).astype(np.uint8)).save(sys.argv[2])
