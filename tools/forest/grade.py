# lights the mist (mist.c) through the rendered wood and gives it a film look
import numpy as np,ctypes,sys,math
from view import load
from PIL import Image
a=dict(x.split('=') for x in sys.argv[1:] if '=' in x); src=a.get('src','t1.exr'); out=a.get('out','g1.png'); F=lambda k,d: float(a.get(k,d))
ch=load(src); g=lambda s:[v for k,v in ch.items() if k.endswith(s)][0]
rgb=np.stack([g('Combined.R'),g('Combined.G'),g('Combined.B')],-1).astype(np.float32).copy(); al=np.clip(g('Combined.A').astype(np.float32),0,1).copy(); dep=g('Depth.Z').astype(np.float32).copy()
sm=load('sun.exr'); sz=[v for k,v in sm.items() if k.endswith('Depth.Z')][0].astype(np.float32).copy(); M=np.load('sunmat.npy').astype(np.float64)
H,W=al.shape; L=ctypes.CDLL('./mist.so'); f=lambda x:np.ascontiguousarray(np.asarray(x,np.float32)); P=lambda x:x.ctypes.data_as(ctypes.POINTER(ctypes.c_float))
el=math.radians(27); az=math.radians(8); sd=f([math.cos(el)*math.cos(az),math.cos(el)*math.sin(az),math.sin(el)])
amb=f(np.array([.62,.80,.86])*F('amb',.62)); scol=f(np.array([1.0,.80,.50])*F('sun',9.0)); sky=f(np.array([.80,.93,1.0])*F('sky',1.1)); o=np.zeros((H,W,3),np.float32)
rgb*=F('ex',2.2)
L.mist(P(rgb),P(al),P(dep),W,H,ctypes.c_float(math.radians(-26)),ctypes.c_float(math.radians(90)),P(sz),sz.shape[0],M.ravel().ctypes.data_as(ctypes.POINTER(ctypes.c_double)),ctypes.c_float(46),P(sd),ctypes.c_float(F('s0',.020)),ctypes.c_float(F('hs',7)),ctypes.c_float(F('s1',.004)),P(amb),P(scol),ctypes.c_float(F('g',.55)),P(sky),int(F('n',72)),P(o))
x=o*F('post',1.0); 
# a gentle film curve with a soft shoulder, then a little split toning: cool shadows, warm lights
def tm(x): A,B,C,D,E,Fq=.22,.30,.10,.20,.01,.30; f=lambda v:((v*(A*v+C*B)+D*E)/(v*(A*v+B)+D*Fq))-E/Fq; return f(x*2.0)/f(np.float32(11.2))
y=np.clip(tm(np.maximum(x,0)),0,1); l=y.mean(-1,keepdims=True); y=y*(1+(1-l)*np.array([-.05,.0,.04],np.float32)+l*np.array([.03,.01,-.04],np.float32)); y=l+(y-l)*F('sat',1.12); y=np.clip(y,0,1)**(1/2.2)
Image.fromarray((np.clip(y,0,1)*255+.5).astype(np.uint8)).save(out); print(o.mean((0,1)),np.percentile(o,[1,50,99]))
