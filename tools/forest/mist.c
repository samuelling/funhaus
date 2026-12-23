// mist and shafts of light over the rendered forest: march each pixel's ray through a height fog, asking the sun's depth map whether each step is lit
#include <math.h>
#include <stdlib.h>
#include <stdio.h>
static float smp(const float*d,int n,float u,float v){ int x=(int)(u*n),y=(int)(v*n); if(x<0||y<0||x>=n||y>=n) return 1e9f; return d[y*n+x]; }
void mist(const float*rgb,const float*alpha,const float*dep,int W,int H,float lat0,float lat1,const float*sun,int SN,const double*M,float R,const float*sd,
          float sig0,float hs,float sig1,const float*amb,const float*scol,float g,const float*sky,int steps,float*out){
  #pragma omp parallel for schedule(dynamic,8)
  for(int y=0;y<H;y++) for(int x=0;x<W;x++){
    float lon=((x+.5f)/W-.5f)*6.2831853f, lat=lat1-(y+.5f)/H*(lat1-lat0);
    float cl=cosf(lat), d[3]={cl*cosf(lon),-cl*sinf(lon),sinf(lat)};
    int i=y*W+x; float D=alpha[i]>.02f? dep[i]:160.f; if(D>160.f) D=160.f; 
    float c=d[0]*sd[0]+d[1]*sd[1]+d[2]*sd[2], ph=(1-g*g)/(4*3.14159f*powf(1+g*g-2*g*c,1.5f)), ph2=(1-.8f*.8f)/(4*3.14159f*powf(1+.64f-1.6f*c,1.5f));
    float T=1,a=0,s=0; unsigned h=(x*73856093u)^(y*19349663u); h=(h^(h>>13))*1274126177u; float j=((h^(h>>16))&0xffff)/65536.f;
    float lmax=fminf(D,90.f), tp=0;
    for(int k=0;k<steps;k++){ float q=(k+j)/steps, t=lmax*q*q; float q1=(k+1.f)/steps, t1=lmax*q1*q1, dt=t1-tp; tp=t1;
      float p[3]={d[0]*t,d[1]*t,1.6f+d[2]*t}, z=p[2]<0?0:p[2]; float sg=sig0*expf(-z/hs)+sig1;
      double u=M[0]*p[0]+M[1]*p[1]+M[2]*p[2]+M[3], v=M[4]*p[0]+M[5]*p[1]+M[6]*p[2]+M[7], w=-(M[8]*p[0]+M[9]*p[1]+M[10]*p[2]+M[11]);
      float vis=0; { float uu=(float)(u/(2*R)+.5), vv=(float)(.5-v/(2*R)); float o=1.2f/SN; for(int m=0;m<4;m++) vis+=(w<smp(sun,SN,uu+((m&1)?o:-o),vv+((m&2)?o:-o))+.05)?.25f:0; }
      float A=1-expf(-sg*dt); a+=T*A; s+=T*A*vis; T*=1-A; }
    if(D>lmax){ float A=1-expf(-sig1*(D-lmax)); a+=T*A; s+=T*A*.35f; T*=1-A; }
    float al=alpha[i];
    for(int k=0;k<3;k++){ float b=rgb[3*i+k]+(1-al)*(sky[k]+scol[k]*.05f*ph2); out[3*i+k]=b*T+a*amb[k]+s*scol[k]*(ph*.8f+ph2*.2f); }
  }
}
