#!/bin/sh
# Makes assets/forest*.webp, the wood on the Forest's screens, from nothing: forest.py builds and renders it in Blender,
# grade.py adds the mist and the shafts of light, pack.py cuts it to size. About an hour on two cores.
# Needs gcc and Python with bpy 5.3, OpenEXR, numpy and Pillow.
set -e
cd "$(dirname "$0")"
gcc -O3 -march=native -ffast-math -fopenmp -shared -fPIC mist.c -o mist.so -lm
python forest.py mode=sunmap w=3072 out=sun      # what the sun sees, so the mist knows where the shadows are
python forest.py w=6144 spp=26 out=final
python grade.py src=final.exr out=final.png sun=40 amb=.27 s0=.013 hs=10 s1=.0040 ex=4.2 sat=1.46 g=.5 post=1.0
python pack.py final.exr final.png 3072
