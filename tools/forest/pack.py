# cuts the graded picture into what the page loads: forest.webp, forest-small.webp (phones, and while the big one comes) and how far off each bit is
import sys,os,numpy as np
from view import load
from PIL import Image
src,name,small=sys.argv[1],sys.argv[2],int(sys.argv[3])
im=Image.open(name).convert('RGB'); W,H=im.size; out=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','assets','')
if W>=4096: im.save(out+'forest.webp',quality=80,method=6)
s=im.resize((small,round(H*small/W)),Image.LANCZOS); s.save(out+'forest-small.webp',quality=80,method=6)
ch=load(src); g=lambda s:[v for k,v in ch.items() if k.endswith(s)][0]; d=g('Depth.Z').copy(); a=g('Combined.A'); d=np.where(a>.3,d,90.); d=np.minimum(d,90)
f=np.clip((d-7)/38,0,1); f=f*f*(3-2*f); m=Image.fromarray((f*255).astype(np.uint8)).resize((768,round(H*768/W)),Image.BOX); m.convert('RGB').save(out+'forest-depth.webp',quality=70,method=6)
for x in ('forest.webp','forest-small.webp','forest-depth.webp'):
    if os.path.exists(out+x): print(x,os.path.getsize(out+x)//1024,'KB',Image.open(out+x).size)
