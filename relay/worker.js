// Funhaus relay: one Durable Object per room. It keeps the guest list, the shared room settings and each
// guest's last position and cart, and passes messages between guests. Video and voice go browser to browser
// (WebRTC); only their small setup messages pass through here.
const MAX_PEERS = 8, MAX_BYTES = 16384, NAME = 32, CHAT = 400;
const ROOM = /^[a-z0-9][a-z0-9-]{3,47}$/;

const json = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { 'content-type': 'application/json', 'access-control-allow-origin': '*' } });
const txt = (v, n) => typeof v === 'string' ? v.replace(/[\u0000-\u001f\u007f]/g, ' ').trim().slice(0, n) : '';
const num = (v, lo, hi) => (typeof v === 'number' && isFinite(v)) ? Math.min(hi, Math.max(lo, v)) : 0;
const newId = () => { const b = new Uint8Array(6); crypto.getRandomValues(b); return Array.from(b, x => (x % 36).toString(36)).join(''); };

function originOk(origin, env) {
  if (!origin) return false;
  for (const o of String(env.ORIGINS || '').split(/\s+/).filter(Boolean)) {
    if (o.endsWith(':*')) { if (origin.startsWith(o.slice(0, -1))) return true; }
    else if (origin === o) return true;
  }
  return false;
}
function cleanCart(c) {
  if (!c || typeof c !== 'object') return null;
  const styles = Array.isArray(c.styles) ? c.styles.slice(0, 6).map(v => Math.round(num(v, 0, 5))) : [];
  return { n: Math.round(num(c.n, 1, 6)), styles, av: c.av === 'pillar' ? 'pillar' : 'stack' };
}
function cleanState(s) {
  if (!s || typeof s !== 'object') return null;
  const scr = ['off', 'bars', 'live', 'fb'].includes(s.scr) ? s.scr : 'bars';
  // tilt: how far the cart has been knocked over (0 upright, 1.57 on its side), toward (fx, fz)
  return { x: num(s.x, -60, 60), z: num(s.z, -60, 60), yaw: num(s.yaw, -1e4, 1e4), scr, tilt: num(s.tilt, -0.6, 1.6), fx: num(s.fx, -1, 1), fz: num(s.fz, -1, 1) };
}
const CFG_KEYS = { room: ['oct', 'ball', 'screens'], walls: ['crt', 'panel'] };
function cleanCfg(c) {
  if (!c || typeof c !== 'object') return null;
  const o = {};
  for (const [k, ok] of Object.entries(CFG_KEYS)) if (ok.includes(c[k])) o[k] = c[k];
  for (const [k, lo, hi] of [['sides', 3, 12], ['width', 2, 40], ['height', 2, 20], ['ballD', 2, 40], ['tile', 0.1, 20], ['center', 0, 2]]) if (typeof c[k] === 'number') o[k] = num(c[k], lo, hi);
  for (const k of ['mf', 'mc', 'door']) if (typeof c[k] === 'boolean') o[k] = c[k];
  return o;
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (url.pathname === '/status') return json({ open: true, app: 'funhaus' });
    if (url.pathname !== '/ws') return new Response('Funhaus relay', { status: 200 });
    if (req.headers.get('Upgrade') !== 'websocket') return new Response('Expected a WebSocket', { status: 426 });
    if (!originOk(req.headers.get('Origin'), env)) return new Response('Not from a Funhaus page', { status: 403 });
    const room = String(url.searchParams.get('room') || '').toLowerCase();
    if (!ROOM.test(room)) return new Response('Bad room code', { status: 400 });
    return env.ROOMS.get(env.ROOMS.idFromName(room)).fetch(req);
  }
};

export class Room {
  constructor(ctx, env) { this.ctx = ctx; this.env = env; }
  others(ws) { return this.ctx.getWebSockets().filter(w => w !== ws); }
  send(ws, o) { try { ws.send(JSON.stringify(o)); } catch (e) {} }
  async fetch(req) {
    const pair = new WebSocketPair(), [client, server] = Object.values(pair);
    this.ctx.acceptWebSocket(server);
    if (this.ctx.getWebSockets().length > MAX_PEERS) { server.close(4009, 'Room full'); return new Response(null, { status: 101, webSocket: client }); }
    const id = newId();
    server.serializeAttachment({ id, name: '', cart: null, st: null, tok: 80, at: Date.now() });
    const cfg = (await this.ctx.storage.get('cfg')) || null;
    const peers = this.others(server).map(w => { const a = w.deserializeAttachment() || {}; return { id: a.id, name: a.name, cart: a.cart, st: a.st }; }).filter(p => p.id);
    this.send(server, { t: 'welcome', id, peers, cfg });
    return new Response(null, { status: 101, webSocket: client });
  }
  async webSocketMessage(ws, raw) {
    if (typeof raw !== 'string' || raw.length > MAX_BYTES) return;
    let m; try { m = JSON.parse(raw); } catch (e) { return; }
    if (!m || typeof m !== 'object') return;
    const a = ws.deserializeAttachment() || {};
    // token bucket: 40 messages a second, bursts of 80
    const now = Date.now(); a.tok = Math.min(80, (a.tok ?? 80) + (now - (a.at || now)) * 0.04); a.at = now;
    if (a.tok < 1) { ws.serializeAttachment(a); return; }
    a.tok -= 1;
    const out = { t: m.t, from: a.id };
    switch (m.t) {
      case 'hello': a.name = txt(m.name, NAME) || 'Guest'; a.cart = cleanCart(m.cart); out.name = a.name; out.cart = a.cart; break;
      case 'cart': a.cart = cleanCart(m.cart); out.cart = a.cart; break;
      case 'st': a.st = cleanState(m); if (!a.st) break; Object.assign(out, a.st); break;
      case 'punch': out.s = m.s === 'r' ? 'r' : 'l'; break;
      case 'chat': out.text = txt(m.text, CHAT); if (!out.text) { ws.serializeAttachment(a); return; } out.name = a.name; break;
      case 'cfg': { const c = cleanCfg(m.cfg); if (!c) break; const merged = Object.assign((await this.ctx.storage.get('cfg')) || {}, c); await this.ctx.storage.put('cfg', merged); out.cfg = c; break; }
      case 'sig': case 'hit': {
        // call setup, and a landed punch (its direction), go only to the one guest they are for
        ws.serializeAttachment(a);
        if (typeof m.to !== 'string') return;
        const o = m.t === 'sig' ? (m.data && typeof m.data === 'object' ? { t: 'sig', from: a.id, data: m.data } : null)
          : { t: 'hit', from: a.id, dx: num(m.dx, -1, 1), dz: num(m.dz, -1, 1) };
        if (!o) return;
        const target = this.others(ws).find(w => (w.deserializeAttachment() || {}).id === m.to);
        if (target) this.send(target, o);
        return;
      }
      default: ws.serializeAttachment(a); return;
    }
    ws.serializeAttachment(a);
    for (const w of this.others(ws)) this.send(w, out);
  }
  async webSocketClose(ws) { this.left(ws); }
  async webSocketError(ws) { this.left(ws); }
  left(ws) {
    const a = ws.deserializeAttachment() || {};
    if (a.gone || !a.id) return;
    a.gone = true; try { ws.serializeAttachment(a); } catch (e) {}
    for (const w of this.others(ws)) this.send(w, { t: 'leave', from: a.id });
  }
}
