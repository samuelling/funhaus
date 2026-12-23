# A forest for Funhaus's Forest room: a clearing among tall conifers with an understory of broadleaf saplings, ferns,
# moss, rocks and a fallen log, seen all round from 1.6 m up. Renders an equirectangular band (25 degrees below the horizon
# to straight up) plus a depth pass, so the page can drift mist between the trunks.
import bpy, sys, math, numpy as np, os
args = dict(a.split('=') for a in sys.argv[1:] if '=' in a)
W = int(args.get('w', 1024)); SPP = int(args.get('spp', 16)); OUT = args.get('out', 'test'); MODE = args.get('mode', 'day')
LAT0, LAT1 = -26.0, 90.0
H = int(round(W * (LAT1 - LAT0) / 360.0))
rng = np.random.default_rng(11)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

# ---------- mesh helpers ----------
def mesh_from(name, verts, quads, var=None, smooth=False):
    me = bpy.data.meshes.new(name)
    v = np.asarray(verts, np.float32); q = np.asarray(quads, np.int32)
    me.vertices.add(len(v)); me.vertices.foreach_set('co', v.ravel())
    me.loops.add(q.size); me.loops.foreach_set('vertex_index', q.ravel())
    me.polygons.add(len(q)); me.polygons.foreach_set('loop_start', np.arange(0, q.size, q.shape[1], dtype=np.int32))
    if var is not None:
        a = me.attributes.new('var', 'FLOAT', 'POINT'); a.data.foreach_set('value', np.asarray(var, np.float32))
    me.update(calc_edges=True); me.validate()
    if smooth: me.polygons.foreach_set('use_smooth', np.ones(len(q), bool))
    return me

class Geo:
    def __init__(s): s.v = []; s.q = []; s.a = []; s.n = 0
    def add(s, v, q, a):
        v = np.asarray(v, float); s.v.append(v); s.q.append(np.asarray(q, int) + s.n); s.a.append(np.broadcast_to(np.asarray(a, float), (len(v),))); s.n += len(v)
    def mesh(s, name, smooth=False): return mesh_from(name, np.concatenate(s.v), np.concatenate(s.q), np.concatenate(s.a), smooth)

def tube(path, rad, seg=20, lobes=None):
    path = np.asarray(path, float); M = len(path); t = np.gradient(path, axis=0); t /= np.linalg.norm(t, axis=1)[:, None] + 1e-9
    ref = np.array([1.0, 0, 0]) if abs(t[0][0]) < 0.9 else np.array([0, 1.0, 0])
    x = np.cross(t, ref); x /= np.linalg.norm(x, axis=1)[:, None]; y = np.cross(t, x)
    ph = np.linspace(0, 2 * np.pi, seg, endpoint=False); r = np.asarray(rad)[:, None] * np.ones((M, seg))
    if lobes is not None: r = r * lobes(ph[None, :], np.linspace(0, 1, M)[:, None])
    v = path[:, None, :] + r[..., None] * (np.cos(ph)[None, :, None] * x[:, None, :] + np.sin(ph)[None, :, None] * y[:, None, :])
    i = np.arange(M - 1)[:, None] * seg; j = np.arange(seg)[None, :]; jn = (j + 1) % seg
    q = np.stack([i + j, i + jn, i + seg + jn, i + seg + j], -1).reshape(-1, 4)
    return v.reshape(-1, 3), q

def kites(base, dirv, side, L, Wd, fold=0.25):
    # leaves: base point, direction, sideways vector; a kite folded a little along the midrib. 4 corners each
    n = np.cross(dirv, side); n /= np.linalg.norm(n, axis=1)[:, None] + 1e-9
    L = np.asarray(L)[:, None]; Wd = np.asarray(Wd)[:, None]
    mid = base + dirv * L * 0.42
    a = base; b = mid + side * Wd * 0.5 + n * Wd * fold; c = base + dirv * L; d = mid - side * Wd * 0.5 + n * Wd * fold
    v = np.stack([a, b, c, d], 1).reshape(-1, 3); k = np.arange(len(base))[:, None] * 4 + np.arange(4)[None, :]
    return v, k

def rotz(a): c, s = math.cos(a), math.sin(a); return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])
def norm(v): return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-9)

# ---------- conifers ----------
def conifer_spray(r):
    # a flat drooping branch, 1 unit long along +x, clothed in needles
    base = []; dv = []; sd = []; L = []; Wd = []
    def axis(o, d, ln, n, droop):
        t = np.linspace(0.08, 1, n); p = o[None] + d[None] * (t * ln)[:, None]; p[:, 2] -= droop * (t * ln) ** 2
        return t, p
    T = []
    t, p = axis(np.zeros(3), np.array([1.0, 0, 0.06]), 1.0, 30, 0.32)
    T.append((p, np.array([1.0, 0, 0.0]), 0.055 * np.ones(len(p))))
    for i in range(13):
        s = 0.10 + 0.86 * i / 12 + r.uniform(-0.02, 0.02); o = np.array([s, 0, 0.06 * s - 0.32 * s * s])
        ln = 0.44 * (1 - s) ** 0.75 * r.uniform(0.75, 1.1) + 0.05
        for sg in (-1, 1):
            a = sg * r.uniform(0.75, 1.0); d = np.array([math.cos(a), math.sin(a), r.uniform(-0.14, 0.0)])
            _, q = axis(o, d, ln, max(4, int(ln * 34)), 0.9); T.append((q, d, 0.05 * np.ones(len(q))))
    for p, d, sz in T:
        sidev = norm(np.cross(np.array([0, 0, 1.0]), d))
        for sg in (-1, 1):
            a = r.uniform(0.7, 1.05, len(p)); dd = norm(d[None] * np.cos(a)[:, None] + sg * sidev[None] * np.sin(a)[:, None] + np.array([0, 0, 1.0]) * r.uniform(-0.25, 0.2, len(p))[:, None])
            base.append(p); dv.append(dd); sd.append(norm(np.cross(dd, np.array([0, 0, 1.0]) + r.normal(0, 0.25, (len(p), 3))))); L.append(sz * r.uniform(0.8, 1.4, len(p))); Wd.append(np.full(len(p), 0.016))
    return [np.concatenate(z) for z in (base, dv, sd, L, Wd)]

def conifer(seed):
    r = np.random.default_rng(seed); g = Geo(); gb = Geo()
    h = r.uniform(22, 32); r0 = r.uniform(0.24, 0.52); M = 70
    z = np.linspace(0, 1, M) ** 1.6 * h; w = 0.25 * r.uniform(0.3, 1)
    path = np.stack([w * np.sin(z * 0.17 + r.uniform(0, 6)) * (z / h), w * np.cos(z * 0.13 + r.uniform(0, 6)) * (z / h), z - 0.25], 1)
    rad = r0 * (1 - z / h) ** 0.85 + 0.008 + r0 * 0.75 * np.exp(-z / 0.38)
    k = int(r.integers(4, 7)); p0 = r.uniform(0, 6)
    def lob(ph, u): zz = (u ** 1.6) * h; return 1 + 0.26 * np.exp(-zz / 0.5) * np.cos(k * ph + p0) + 0.05 * np.sin(ph * 9 + np.sin(zz * 1.4) * 1.2) + 0.03 * np.sin(ph * 17 + zz * 0.8)
    v, q = tube(path, rad, 44, lob); gb.add(v, q, r.random())
    at = lambda zz: np.array([np.interp(zz, path[:, 2], path[:, 0]), np.interp(zz, path[:, 2], path[:, 1]), zz])
    sprays = [conifer_spray(r) for _ in range(3)]
    zc = h * r.uniform(0.22, 0.36); n = int(r.integers(105, 140)); zs = np.sort(zc + (h * 0.985 - zc) * r.random(n) ** 0.9); az = r.uniform(0, 6.28)
    for i, zz in enumerate(zs):
        az += 2.4 + r.uniform(-0.4, 0.4); f = (zz - zc) / (h - zc); ln = (3.9 * (1 - f) ** 0.8 + 0.25) * r.uniform(0.7, 1.12) * (0.55 + 0.45 * min(1, f * 6 + 0.25))
        b, d, s, L, Wd = sprays[i % 3]; pit = r.uniform(-0.30, 0.02) - 0.18 * (1 - f)
        Ry = np.array([[math.cos(pit), 0, -math.sin(pit)], [0, 1, 0], [math.sin(pit), 0, math.cos(pit)]]); roll = r.uniform(-0.35, 0.35)
        Rx = np.array([[1, 0, 0], [0, math.cos(roll), -math.sin(roll)], [0, math.sin(roll), math.cos(roll)]]); R = rotz(az) @ Ry @ Rx; o = at(zz)
        vv, kk = kites((b * ln) @ R.T + o, d @ R.T, s @ R.T, L * (0.6 + 0.4 * ln), Wd * (0.8 + 0.35 * ln)); g.add(vv, kk, np.repeat(r.random(len(b)), 4))
        # the branch wood
        tt = np.linspace(0, 0.9, 6); pb = np.stack([tt * ln, 0 * tt, (0.06 * tt - 0.32 * tt * tt) * ln], 1) @ R.T + o
        vb, qb = tube(pb, 0.010 + 0.022 * (1 - tt) * ln / 3, 5); gb.add(vb, qb, 0.5)
    for i in range(int(r.integers(5, 12))):                                                  # dead stubs low on the trunk
        zz = r.uniform(1.8, zc); a = r.uniform(0, 6.28); ln = r.uniform(0.25, 1.5); d = np.array([math.cos(a), math.sin(a), r.uniform(-0.25, 0.15)])
        tt = np.linspace(0, 1, 6); pb = at(zz)[None] + d[None] * (tt * ln + r0 * 0.6)[:, None]; pb[:, 2] -= 0.12 * (tt * ln) ** 2
        vb, qb = tube(pb, 0.018 * (1 - tt * 0.85), 6); gb.add(vb, qb, 0.3)
    return gb.mesh('trunk%d' % seed, True), g.mesh('needles%d' % seed)

# ---------- broadleaf saplings ----------
def leaf_spray(r):
    base = []; dv = []; sd = []; L = []; Wd = []
    def put(p, d, sz):
        up = np.array([0, 0, 1.0]) + r.normal(0, 0.22, 3); base.append(p); dv.append(norm(d + np.array([0, 0, -0.12]))); sd.append(norm(np.cross(d, up))); L.append(sz); Wd.append(sz * 0.62)
    for i in range(11):
        s = 0.1 + 0.9 * i / 10; o = np.array([s, 0, 0.10 * s - 0.26 * s * s]); ln = 0.40 * (1 - 0.75 * s) * r.uniform(0.7, 1.15)
        for sg in (-1, 1):
            a = sg * r.uniform(0.6, 0.95); d = np.array([math.cos(a), math.sin(a), 0.0]); n = max(2, int(ln / 0.062))
            for j in range(n):
                t = (j + 0.6) / n; p = o + d * ln * t + np.array([0, 0, -0.18 * (ln * t) ** 2]); b = a + (0.75 if j % 2 else -0.75)
                put(p, np.array([math.cos(b), math.sin(b), r.uniform(-0.2, 0.12)]), r.uniform(0.055, 0.085))
            put(o + d * ln, d, 0.085)
    put(np.array([1.0, 0, -0.16]), np.array([1.0, 0, -0.3]), 0.09)
    return [np.array(z) for z in (base, dv, sd, L, Wd)]

def sapling(seed):
    r = np.random.default_rng(seed); g = Geo(); gb = Geo(); h = r.uniform(5.5, 10); r0 = r.uniform(0.045, 0.09); M = 34
    z = np.linspace(0, h, M); lean = r.uniform(-0.09, 0.09, 2)
    path = np.stack([lean[0] * z + 0.16 * np.sin(z * 0.8 + r.uniform(0, 6)), lean[1] * z + 0.16 * np.cos(z * 0.7 + r.uniform(0, 6)), z - 0.05], 1)
    v, q = tube(path, r0 * (1 - z / h) ** 0.7 + 0.004 + r0 * 0.5 * np.exp(-z / 0.12), 14); gb.add(v, q, 0.8)
    sp = [leaf_spray(r) for _ in range(3)]; n = int(r.integers(46, 74)); az = 0; zc = h * r.uniform(0.2, 0.34)
    for i in range(n):
        zz = zc + (h - zc) * (i + r.random()) / n; az += 2.4 + r.uniform(-0.5, 0.5); f = (zz - zc) / (h - zc); ln = (1.9 * (1 - f) ** 0.6 + 0.35) * r.uniform(0.6, 1.15)
        o = np.array([np.interp(zz, path[:, 2], path[:, 0]), np.interp(zz, path[:, 2], path[:, 1]), zz]); pit = r.uniform(0.0, 0.35); roll = r.uniform(-0.25, 0.25)
        Ry = np.array([[math.cos(pit), 0, -math.sin(pit)], [0, 1, 0], [math.sin(pit), 0, math.cos(pit)]]); Rx = np.array([[1, 0, 0], [0, math.cos(roll), -math.sin(roll)], [0, math.sin(roll), math.cos(roll)]]); R = rotz(az) @ Ry @ Rx
        b, d, s, L, Wd = sp[i % 3]; vv, kk = kites((b * ln) @ R.T + o, d @ R.T, s @ R.T, L * r.uniform(0.85, 1.2, len(L)), Wd); g.add(vv, kk, np.repeat(r.random(len(b)), 4))
        tt = np.linspace(0, 1, 6); pb = np.stack([tt * ln, 0 * tt, (0.10 * tt - 0.26 * tt * tt) * ln], 1) @ R.T + o; vb, qb = tube(pb, 0.003 + 0.010 * (1 - tt), 4); gb.add(vb, qb, 0.8)
    return gb.mesh('stem%d' % seed, True), g.mesh('leaves%d' % seed)

# ---------- ferns, herbs, litter ----------
def fern(seed):
    r = np.random.default_rng(seed); g = Geo(); n = int(r.integers(10, 16))
    for i in range(n):
        a = 6.283 * (i + r.uniform(-0.3, 0.3)) / n; ln = r.uniform(0.5, 1.0); el = r.uniform(0.75, 1.15); N = 22; t = np.linspace(0.12, 1, N)
        x = ln * (t * math.cos(el) + 0.45 * t * t); z = ln * (t * math.sin(el) - 0.72 * t * t); R = rotz(a)
        p = np.stack([x, 0 * x, z], 1) @ R.T; d = np.gradient(p, axis=0); d = norm(d); up = np.array([0, 0, 1.0]); s0 = norm(np.cross(d, up))
        w = 0.30 * ln * np.sin(np.pi * np.clip(t * 0.93 + 0.05, 0, 1)) ** 0.7
        for sg in (-1, 1):
            dd = norm(sg * s0 + d * 0.32 + np.array([0, 0, -0.12])); v, k = kites(p, dd, norm(np.cross(dd, up)), w, 0.032 * np.ones(N) * (0.5 + ln), 0.15); g.add(v, k, np.repeat(r.random() * 0.5 + 0.5 * r.random(N), 4))
    return g.mesh('fern%d' % seed)

def litter(n, rmax, z, sz, seed, flat=0.35):
    r = np.random.default_rng(seed); a = r.uniform(0, 6.283, n); q = rmax * np.sqrt(r.random(n)); p = np.stack([q * np.cos(a), q * np.sin(a), 0 * q], 1); p[:, 2] = ground_z(p[:, 0], p[:, 1]) + z + r.uniform(0, 0.012, n)
    b = r.uniform(0, 6.283, n); d = norm(np.stack([np.cos(b), np.sin(b), r.normal(0, flat, n)], 1)); s = norm(np.cross(d, np.array([0, 0, 1.0]) + r.normal(0, flat, (n, 3)))); L = r.uniform(0.7, 1.3, n) * sz
    v, k = kites(p, d, s, L, L * 0.6, 0.12); g = Geo(); g.add(v, k, np.repeat(r.random(n), 4)); return g.mesh('litter%d' % seed)

def ground_z(x, y):
    r = np.sqrt(x * x + y * y); k = np.clip((r - 2.5) / 6, 0, 1)
    return k * (0.30 * np.sin(x * 0.23 + 1.3) * np.cos(y * 0.19 - 0.4) + 0.16 * np.sin(x * 0.61 + y * 0.37) + 0.10 * np.sin(y * 0.93 - x * 0.5)) + 0.022 * r * k

# ---------- materials ----------
def nodes(name):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); out = nt.nodes.new('ShaderNodeOutputMaterial'); return m, nt, out
def N(nt, t, **kw):
    n = nt.nodes.new(t)
    for k, v in kw.items():
        if k.startswith('i_'): n.inputs[k[2:].replace('_', ' ')].default_value = v
        else: setattr(n, k, v)
    return n
def ramp(nt, stops):
    n = nt.nodes.new('ShaderNodeValToRGB'); e = n.color_ramp.elements
    while len(e) < len(stops): e.new(0.5)
    for i, (p, c) in enumerate(stops): e[i].position = p; e[i].color = (*c, 1)
    return n

def mat_leaf(name, stops, trans, rough=0.45):
    m, nt, out = nodes(name); L = nt.links
    a = N(nt, 'ShaderNodeAttribute', attribute_name='var'); oi = N(nt, 'ShaderNodeObjectInfo'); add = N(nt, 'ShaderNodeMath', operation='MULTIPLY_ADD'); add.inputs[1].default_value = 0.65; L.new(a.outputs['Fac'], add.inputs[0])
    mu = N(nt, 'ShaderNodeMath', operation='MULTIPLY'); mu.inputs[1].default_value = 0.35; L.new(oi.outputs['Random'], mu.inputs[0]); L.new(mu.outputs[0], add.inputs[2])
    c = ramp(nt, stops); L.new(add.outputs[0], c.inputs[0])
    d = N(nt, 'ShaderNodeBsdfDiffuse'); t = N(nt, 'ShaderNodeBsdfTranslucent'); mx = N(nt, 'ShaderNodeMixShader'); mx.inputs[0].default_value = trans
    hs = N(nt, 'ShaderNodeHueSaturation'); hs.inputs['Saturation'].default_value = 1.15; hs.inputs['Value'].default_value = 1.7; hs.inputs['Hue'].default_value = 0.485; L.new(c.outputs[0], hs.inputs['Color'])
    L.new(c.outputs[0], d.inputs[0]); L.new(hs.outputs[0], t.inputs[0]); L.new(d.outputs[0], mx.inputs[1]); L.new(t.outputs[0], mx.inputs[2])
    g = N(nt, 'ShaderNodeBsdfGlossy'); g.inputs['Roughness'].default_value = rough; fr = N(nt, 'ShaderNodeFresnel'); fr.inputs[0].default_value = 1.16; m2 = N(nt, 'ShaderNodeMixShader')
    L.new(fr.outputs[0], m2.inputs[0]); L.new(mx.outputs[0], m2.inputs[1]); L.new(g.outputs[0], m2.inputs[2]); L.new(m2.outputs[0], out.inputs[0]); return m

def mat_bark(name, dark, light, moss, mossh):
    m, nt, out = nodes(name); L = nt.links; tc = N(nt, 'ShaderNodeTexCoord'); geo = N(nt, 'ShaderNodeNewGeometry')
    mp = N(nt, 'ShaderNodeMapping'); mp.inputs['Scale'].default_value = (7.5, 7.5, 0.95); L.new(tc.outputs['Object'], mp.inputs[0])
    n1 = N(nt, 'ShaderNodeTexNoise'); n1.inputs['Scale'].default_value = 2.2; n1.inputs['Detail'].default_value = 9; n1.inputs['Roughness'].default_value = 0.62; n1.inputs['Distortion'].default_value = 0.6; L.new(mp.outputs[0], n1.inputs['Vector'])
    vo = N(nt, 'ShaderNodeTexVoronoi', feature='DISTANCE_TO_EDGE'); vo.inputs['Scale'].default_value = 1.7; L.new(mp.outputs[0], vo.inputs['Vector'])
    crack = N(nt, 'ShaderNodeMapRange'); crack.inputs['From Max'].default_value = 0.16; L.new(vo.outputs['Distance'], crack.inputs[0])
    hgt = N(nt, 'ShaderNodeMath', operation='MULTIPLY'); L.new(crack.outputs[0], hgt.inputs[0]); L.new(n1.outputs[0], hgt.inputs[1])
    c = ramp(nt, [(0.05, dark), (0.62, light)]); L.new(hgt.outputs[0], c.inputs[0])
    # moss: low on the trunk, on one side, in patches
    n2 = N(nt, 'ShaderNodeTexNoise'); n2.inputs['Scale'].default_value = 2.6; n2.inputs['Detail'].default_value = 6; L.new(tc.outputs['Object'], n2.inputs['Vector'])
    sx = N(nt, 'ShaderNodeSeparateXYZ'); L.new(geo.outputs['Position'], sx.inputs[0]); hh = N(nt, 'ShaderNodeMapRange'); hh.inputs['From Min'].default_value = 0.0; hh.inputs['From Max'].default_value = mossh; hh.inputs['To Min'].default_value = 0.42; hh.inputs['To Max'].default_value = -0.12; L.new(sx.outputs['Z'], hh.inputs[0])
    nx = N(nt, 'ShaderNodeSeparateXYZ'); L.new(geo.outputs['Normal'], nx.inputs[0]); s1 = N(nt, 'ShaderNodeMath', operation='MULTIPLY_ADD'); s1.inputs[1].default_value = 0.20; L.new(nx.outputs['Y'], s1.inputs[0]); L.new(hh.outputs[0], s1.inputs[2])
    s2 = N(nt, 'ShaderNodeMath', operation='MULTIPLY_ADD'); s2.inputs[1].default_value = 0.30; L.new(nx.outputs['Z'], s2.inputs[0]); L.new(s1.outputs[0], s2.inputs[2])
    s3 = N(nt, 'ShaderNodeMath', operation='ADD'); L.new(n2.outputs[0], s3.inputs[0]); L.new(s2.outputs[0], s3.inputs[1])
    mk = N(nt, 'ShaderNodeMapRange'); mk.inputs['From Min'].default_value = 0.58; mk.inputs['From Max'].default_value = 0.74; L.new(s3.outputs[0], mk.inputs[0])
    n3 = N(nt, 'ShaderNodeTexNoise'); n3.inputs['Scale'].default_value = 60; n3.inputs['Detail'].default_value = 4; L.new(tc.outputs['Object'], n3.inputs['Vector']); mc = ramp(nt, [(0.3, tuple(x * 0.35 for x in moss)), (0.7, moss)]); L.new(n3.outputs[0], mc.inputs[0])
    mx = N(nt, 'ShaderNodeMix', data_type='RGBA'); L.new(mk.outputs[0], mx.inputs[0]); L.new(c.outputs[0], mx.inputs[6]); L.new(mc.outputs[0], mx.inputs[7])
    hb = N(nt, 'ShaderNodeMix', data_type='FLOAT'); L.new(mk.outputs[0], hb.inputs[0]); L.new(hgt.outputs[0], hb.inputs[2]); L.new(n3.outputs[0], hb.inputs[3])
    b = N(nt, 'ShaderNodeBump'); b.inputs['Strength'].default_value = 0.9; b.inputs['Distance'].default_value = 0.045; L.new(hb.outputs[0], b.inputs['Height'])
    p = N(nt, 'ShaderNodeBsdfDiffuse'); p.inputs['Roughness'].default_value = 0.6; L.new(mx.outputs[2], p.inputs[0]); L.new(b.outputs[0], p.inputs['Normal']); L.new(p.outputs[0], out.inputs[0]); return m

def mat_ground():
    m, nt, out = nodes('ground'); L = nt.links; tc = N(nt, 'ShaderNodeTexCoord')
    n1 = N(nt, 'ShaderNodeTexNoise'); n1.inputs['Scale'].default_value = 0.55; n1.inputs['Detail'].default_value = 8; L.new(tc.outputs['Object'], n1.inputs['Vector'])
    n2 = N(nt, 'ShaderNodeTexNoise'); n2.inputs['Scale'].default_value = 34; n2.inputs['Detail'].default_value = 5; L.new(tc.outputs['Object'], n2.inputs['Vector'])
    moss = ramp(nt, [(0.3, (0.012, 0.028, 0.004)), (0.72, (0.10, 0.17, 0.022))]); L.new(n2.outputs[0], moss.inputs[0]); lit = ramp(nt, [(0.3, (0.018, 0.010, 0.005)), (0.7, (0.12, 0.066, 0.028))]); L.new(n2.outputs[0], lit.inputs[0])
    mk = N(nt, 'ShaderNodeMapRange'); mk.inputs['From Min'].default_value = 0.43; mk.inputs['From Max'].default_value = 0.56; L.new(n1.outputs[0], mk.inputs[0]); mx = N(nt, 'ShaderNodeMix', data_type='RGBA'); L.new(mk.outputs[0], mx.inputs[0]); L.new(lit.outputs[0], mx.inputs[6]); L.new(moss.outputs[0], mx.inputs[7])
    b = N(nt, 'ShaderNodeBump'); b.inputs['Strength'].default_value = 1.0; b.inputs['Distance'].default_value = 0.05; L.new(n2.outputs[0], b.inputs['Height']); p = N(nt, 'ShaderNodeBsdfDiffuse'); L.new(mx.outputs[2], p.inputs[0]); L.new(b.outputs[0], p.inputs['Normal']); L.new(p.outputs[0], out.inputs[0]); return m

M_bark = mat_bark('bark', (0.012, 0.008, 0.006), (0.17, 0.115, 0.078), (0.13, 0.20, 0.028), 3.4)
M_stem = mat_bark('stem', (0.04, 0.036, 0.03), (0.26, 0.24, 0.20), (0.11, 0.17, 0.03), 1.2)
M_log = mat_bark('log', (0.016, 0.010, 0.007), (0.14, 0.085, 0.05), (0.15, 0.23, 0.03), 60)
M_need = mat_leaf('needle', [(0, (0.010, 0.030, 0.010)), (0.6, (0.026, 0.070, 0.018)), (1, (0.070, 0.125, 0.024))], 0.22, 0.5)
M_leaf = mat_leaf('leaf', [(0, (0.055, 0.145, 0.012)), (0.6, (0.12, 0.26, 0.018)), (1, (0.27, 0.36, 0.03))], 0.55)
M_fern = mat_leaf('fern', [(0, (0.035, 0.115, 0.012)), (0.7, (0.095, 0.225, 0.02)), (1, (0.22, 0.33, 0.035))], 0.45)
M_dead = mat_leaf('dead', [(0, (0.05, 0.022, 0.008)), (0.5, (0.17, 0.078, 0.022)), (1, (0.33, 0.17, 0.05))], 0.2)
M_clov = mat_leaf('clover', [(0, (0.02, 0.075, 0.01)), (1, (0.075, 0.18, 0.02))], 0.35)
M_ground = mat_ground()

col = bpy.data.collections.new('forest'); sc.collection.children.link(col)
def obj(me, mat, loc=(0, 0, 0), rz=0, s=1, tilt=(0, 0)):
    if not me.materials: me.materials.append(mat)
    o = bpy.data.objects.new(me.name, me); o.location = loc; o.rotation_euler = (tilt[0], tilt[1], rz); o.scale = (s, s, s) if np.isscalar(s) else s; col.objects.link(o); return o

# ground
gn = 220; xs = np.sinh(np.linspace(-1, 1, gn) * 3.2) / np.sinh(3.2) * 95; X, Y = np.meshgrid(xs, xs); Z = ground_z(X, Y)
i = np.arange(gn - 1)[:, None] * gn; j = np.arange(gn - 1)[None, :]; q = np.stack([i + j, i + j + 1, i + gn + j + 1, i + gn + j], -1).reshape(-1, 4)
obj(mesh_from('ground', np.stack([X, Y, Z], -1).reshape(-1, 3), q, smooth=True), M_ground)

# where things stand: trunks keep their distance from each other and leave a clearing 4 m across the middle
C = [conifer(100 + k) for k in range(6)]; S = [sapling(300 + k) for k in range(5)]; F = [fern(500 + k) for k in range(7)]
pts = []
def place(n, r0, r1, gap, tries=60):
    out = []
    for _ in range(n):
        for _ in range(tries):
            a = rng.uniform(0, 6.283); r = math.sqrt(rng.uniform(r0 * r0, r1 * r1)); p = (r * math.cos(a), r * math.sin(a))
            if all((p[0] - x) ** 2 + (p[1] - y) ** 2 > max(gap, g) ** 2 for x, y, g in pts): pts.append((*p, gap)); out.append(p); break
    return out
# a few great trees near by, set by hand so the view is composed: leave the sun's side (+x) more open
for a, r in [(35, 5.2), (92, 6.0), (138, 4.7), (196, 5.6), (243, 4.9), (301, 6.3), (338, 7.4)]:
    p = (r * math.cos(math.radians(a)), r * math.sin(math.radians(a))); pts.append((*p, 2.2)); k = int(rng.integers(6)); s = rng.uniform(0.95, 1.25)
    for me, mt in zip(C[k], (M_bark, M_need)): obj(me, mt, (*p, float(ground_z(*map(np.float64, p))) - 0.05), rng.uniform(0, 6.28) * 0 + a, s)
for p in place(150, 7.5, 34, 2.1) + place(230, 26, 74, 2.3):
    ang = math.degrees(math.atan2(p[1], p[0])) - 8; rr = math.hypot(*p)
    if abs(ang) < 9 + 30 / max(rr, 1) and rng.random() < 0.72: continue
    k = int(rng.integers(6)); s = rng.uniform(0.7, 1.15); rz = rng.uniform(0, 6.28); z = float(ground_z(np.float64(p[0]), np.float64(p[1]))) - 0.05
    for me, mt in zip(C[k], (M_bark, M_need)): obj(me, mt, (*p, z), rz, s)
for p in [(4.1 * math.cos(math.radians(a)), 4.1 * math.sin(math.radians(a))) for a in (64, 170, 272)] + place(170, 5.2, 34, 0.85):
    k = int(rng.integers(5)); s = rng.uniform(0.55, 1.25); rz = rng.uniform(0, 6.28); z = float(ground_z(np.float64(p[0]), np.float64(p[1])))
    for me, mt in zip(S[k], (M_stem, M_leaf)): obj(me, mt, (*p, z), rz, s)
for r0, r1, n in ((2.9, 4.6, 70), (3.6, 9, 330), (8, 26, 1150)):
    for _ in range(n):
        a = rng.uniform(0, 6.283); r = math.sqrt(rng.uniform(r0 * r0, r1 * r1)); x, y = r * math.cos(a), r * math.sin(a)
        if math.sin(x * 0.7 + 1) * math.cos(y * 0.6) + rng.uniform(-0.5, 0.9) < 0: continue                                     # ferns come in drifts
        obj(F[int(rng.integers(7))], M_fern, (x, y, float(ground_z(x, y)) - 0.02), rng.uniform(0, 6.28), rng.uniform(0.6, 1.45), (rng.uniform(-0.12, 0.12), rng.uniform(-0.12, 0.12)))
obj(litter(26000, 13, 0.004, 0.055, 71), M_dead); obj(litter(15000, 9, 0.02, 0.032, 72, 0.25), M_clov)
# rocks and a fallen log, both mossy
def rock(seed):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=5, radius=1); o = bpy.context.object; me = o.data; v = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', v); v = v.reshape(-1, 3); r = np.random.default_rng(seed); d = np.ones(len(v))
    for _ in range(26): n = norm(r.normal(size=3)); d = np.minimum(d, 0.55 + 0.42 * r.random() + 0 * d + np.maximum(0, 0.75 - v @ n) * 0.9)
    v = v * (d * (1 + 0.03 * np.sin(v[:, 0] * 9) * np.sin(v[:, 1] * 8)))[:, None]; me.vertices.foreach_set('co', v.ravel()); me.polygons.foreach_set('use_smooth', np.ones(len(me.polygons), bool)); me.update(); bpy.data.objects.remove(o); return me
RK = [rock(s) for s in (1, 2, 3)]
for a, r, s in [(18, 3.6, 0.42), (24, 4.3, 0.7), (118, 4.0, 0.5), (212, 3.9, 0.62), (219, 4.6, 0.38), (318, 4.4, 0.55), (150, 9, 1.2), (60, 11, 1.5), (285, 10, 1.1)]:
    x, y = r * math.cos(math.radians(a)), r * math.sin(math.radians(a)); obj(RK[int(rng.integers(3))], M_log, (x, y, float(ground_z(x, y)) + s * 0.12), rng.uniform(0, 6.28), (s, s * rng.uniform(0.8, 1.2), s * 0.62))
t = np.linspace(0, 1, 40); lp = np.stack([-9.5 + 8.2 * t, 5.4 + 3.4 * t, 0.34 + 0.35 * t + 0.03 * np.sin(t * 9)], 1); lv, lq = tube(lp, 0.34 - 0.10 * t, 40, lambda ph, u: 1 + 0.05 * np.sin(ph * 7 + u * 5)); g = Geo(); g.add(lv, lq, 0.5); obj(g.mesh('log', True), M_log)

# ---------- light ----------
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; nt = w.node_tree; bg = nt.nodes['Background']
if MODE in ('day', 'sunmap'):
    bg.inputs[0].default_value = (0.72, 0.86, 1.0, 1); bg.inputs[1].default_value = 1.25
    sun = bpy.data.lights.new('sun', 'SUN'); sun.energy = 9.5; sun.angle = math.radians(1.2); sun.color = (1.0, 0.83, 0.58); so = bpy.data.objects.new('sun', sun); so.rotation_euler = (math.radians(90 - 27), 0, math.radians(90 + 8)); col.objects.link(so)   # from +x, 27 degrees up
else:
    bg.inputs[0].default_value = (0.16, 0.26, 0.62, 1); bg.inputs[1].default_value = 0.30
    sun = bpy.data.lights.new('moon', 'SUN'); sun.energy = 1.6; sun.angle = math.radians(0.8); sun.color = (0.62, 0.76, 1.0); so = bpy.data.objects.new('moon', sun); so.rotation_euler = (math.radians(90 - 48), 0, math.radians(90 + 118)); col.objects.link(so)

cam = bpy.data.cameras.new('cam'); cam.type = 'PANO'; cam.panorama_type = 'EQUIRECTANGULAR'
cam.latitude_min = math.radians(LAT0); cam.latitude_max = math.radians(LAT1); cam.longitude_min = -math.pi; cam.longitude_max = math.pi
co = bpy.data.objects.new('cam', cam); co.location = (0, 0, 1.6); co.rotation_euler = (math.pi / 2, 0, -math.pi / 2); col.objects.link(co); sc.camera = co       # the picture's centre looks along +x

sc.render.engine = 'CYCLES'; cy = sc.cycles; cy.device = 'CPU'; cy.samples = SPP; cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.02
cy.max_bounces = 6; cy.diffuse_bounces = 4; cy.glossy_bounces = 2; cy.transmission_bounces = 4; cy.transparent_max_bounces = 4; cy.sample_clamp_indirect = 6; cy.use_denoising = True; cy.denoiser = 'OPENIMAGEDENOISE'
cy.caustics_reflective = False; cy.caustics_refractive = False
sc.render.resolution_x = W; sc.render.resolution_y = H; sc.render.resolution_percentage = 100; sc.render.film_transparent = True; sc.render.threads_mode = 'AUTO'; sc.render.use_persistent_data = False
vl = sc.view_layers[0]; vl.use_pass_z = True
sc.view_settings.view_transform = 'Raw'
im = sc.render.image_settings; im.media_type = 'MULTI_LAYER_IMAGE' if hasattr(im, 'media_type') else im.media_type if hasattr(im, 'media_type') else None
im.file_format = 'OPEN_EXR_MULTILAYER'; im.color_depth = '16'; im.exr_codec = 'ZIP'
sc.render.filepath = os.path.abspath(OUT + '.exr')
if MODE == 'sunmap':
    R = 46.0; cam.type = 'ORTHO'; cam.ortho_scale = 2 * R; cam.clip_end = 400
    co.rotation_euler = so.rotation_euler; d = so.matrix_basis.to_3x3() @ __import__('mathutils').Vector((0, 0, 1)); co.location = d * 120 + __import__('mathutils').Vector((0, 0, 6))
    sc.render.resolution_x = sc.render.resolution_y = H = W; cy.samples = 1; cy.use_denoising = False; cy.max_bounces = 0
    M = co.matrix_basis.copy(); np.save('sunmat.npy', np.array(co.matrix_basis.inverted()))
print('size', W, H, 'objects', len(col.objects), 'tris', sum(len(m.polygons) * 2 for m in bpy.data.meshes))
bpy.ops.render.render(write_still=True)
print('done')
