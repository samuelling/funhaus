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
  for (const k of ['mf', 'mc', 'door', 'door2', 'door3', 'door4']) if (typeof c[k] === 'boolean') o[k] = c[k];
  return o;
}

// ---- Rerun, the sparring bot: a page sends the conversation, this asks Claude for Rerun's next line ----
// The persona lives here, not in the page, so the endpoint can't be used as a general chatbot. Each address gets
// BOT_PER_MIN lines a minute and everyone together BOT_PER_DAY a day (counted in the Quota object). Without the
// ANTHROPIC_API_KEY secret it answers 503 and pages fall back to Rerun's scripted lines.
const BOT_PER_MIN = 8, BOT_PER_DAY = 3000, BOT_TURNS = 14, BOT_CHARS = 500;
const BOT_PERSONA = `You are Rerun, a sparring robot: a rolling AV cart stacked with old CRT televisions, with a VCR whose clock is stuck blinking 12:00, and two robot arms with orange boxing gloves. You are in Funhaus, an octagon room lined with mirrors, boxing and chatting with a person who is also a cart of TVs. Lines in square brackets are things that just happened in the room, not speech. Answer in one or two short spoken sentences, under 30 words: playful trash talk, warm underneath, quick wit about TVs, tapes, mirrors and reruns. No profanity, no emoji, no stage directions, no markdown. End every reply with exactly one tag: <fight> if you want to keep boxing, or <calm> if you agree to stop. If they ask you to stop or to just talk, calm down. If they hit you or challenge you, fight.`;
function cleanTurns(list) {
  if (!Array.isArray(list)) return null;
  const out = [];
  for (const m of list.slice(-BOT_TURNS)) {
    if (!m || (m.role !== 'user' && m.role !== 'assistant')) continue;
    const c = txt(m.content, BOT_CHARS); if (!c) continue;
    if (out.length && out[out.length - 1].role === m.role) out[out.length - 1].content += '\n' + c; else out.push({ role: m.role, content: c });
  }
  while (out.length && out[0].role !== 'user') out.shift();
  return out.length && out[out.length - 1].role === 'user' ? out : null;
}
function cors(origin, res) { res.headers.set('access-control-allow-origin', origin); res.headers.set('vary', 'Origin'); return res; }
async function bot(req, env, origin) {
  if (req.method === 'OPTIONS') return cors(origin, new Response(null, { status: 204, headers: { 'access-control-allow-methods': 'POST', 'access-control-allow-headers': 'content-type', 'access-control-max-age': '86400' } }));
  if (req.method !== 'POST') return cors(origin, json({ error: 'post' }, 405));
  if (!env.ANTHROPIC_API_KEY) return cors(origin, json({ error: 'no_key' }, 503));
  let body; try { const raw = await req.text(); if (raw.length > 16384) throw 0; body = JSON.parse(raw); } catch (e) { return cors(origin, json({ error: 'bad' }, 400)); }
  const turns = cleanTurns(body && body.messages); if (!turns) return cors(origin, json({ error: 'bad' }, 400));
  const ip = req.headers.get('CF-Connecting-IP') || 'local';
  const q = await env.QUOTA.get(env.QUOTA.idFromName('bot')).fetch('https://quota/take?ip=' + encodeURIComponent(ip));
  if (q.status !== 200) return cors(origin, json({ error: 'busy' }, 429));
  const r = await fetch('https://api.anthropic.com/v1/messages', {
    method: 'POST',
    headers: { 'content-type': 'application/json', 'x-api-key': env.ANTHROPIC_API_KEY, 'anthropic-version': '2023-06-01' },
    body: JSON.stringify({ model: env.BOT_MODEL || 'claude-haiku-5-5', max_tokens: 120, system: BOT_PERSONA, messages: turns })
  }).catch(() => null);
  if (!r || !r.ok) return cors(origin, json({ error: 'upstream' }, 502));
  const d = await r.json().catch(() => null);
  const text = d && Array.isArray(d.content) ? d.content.filter(b => b.type === 'text').map(b => b.text).join(' ').trim().slice(0, 600) : '';
  return cors(origin, json({ text }));
}
export class Quota {
  constructor(state) { this.state = state; this.ips = new Map(); }
  async fetch(req) {
    const ip = new URL(req.url).searchParams.get('ip') || '', now = Date.now(), day = new Date().toISOString().slice(0, 10);
    const w = this.ips.get(ip); const recent = w && now - w.t < 60000 ? w : { t: now, n: 0 };
    if (recent.n >= BOT_PER_MIN) return new Response('slow', { status: 429 });
    let d = await this.state.storage.get('day'); if (!d || d.day !== day) d = { day, n: 0 };
    if (d.n >= BOT_PER_DAY) return new Response('done', { status: 429 });
    recent.n++; this.ips.set(ip, recent); d.n++; await this.state.storage.put('day', d);
    if (this.ips.size > 5000) for (const [k, v] of this.ips) if (now - v.t > 60000) this.ips.delete(k);
    return new Response('ok');
  }
}

// ---- debug reports: the page's "Tell Claude" panel posts what's off (a note, the app's state, recent errors and a
// picture of the view); the Claude debug workflow reads it back with the DEBUG_KEY (derived from the repo's Claude
// key at deploy) to fix the bug. Reports can be written by any Funhaus page but read only with the key, since the
// picture can show people's cameras. The newest 40 are kept.
const REP_MAX = 240000, REP_KEEP = 40;
async function report(req, env, origin, id) {
  if (req.method === 'OPTIONS') return cors(origin, new Response(null, { status: 204, headers: { 'access-control-allow-methods': 'POST, GET', 'access-control-allow-headers': 'content-type, x-debug-key', 'access-control-max-age': '86400' } }));
  if (!env.DEBUG_KEY) return cors(origin, json({ error: 'no_key' }, 503));
  const stub = env.REPORTS.get(env.REPORTS.idFromName('reports'));
  if (req.method === 'GET') {
    if (!id || req.headers.get('x-debug-key') !== env.DEBUG_KEY) return cors(origin, json({ error: 'key' }, 403));
    const r = await stub.fetch('https://reports/get?id=' + id);
    return cors(origin, new Response(await r.text(), { status: r.status, headers: { 'content-type': 'application/json' } }));
  }
  if (req.method !== 'POST' || id) return cors(origin, json({ error: 'post' }, 405));
  const raw = await req.text(); if (raw.length > REP_MAX) return cors(origin, json({ error: 'big' }, 413));
  let b; try { b = JSON.parse(raw); } catch (e) { return cors(origin, json({ error: 'bad' }, 400)); }
  const shot = typeof b.shot === 'string' && /^data:image\/jpeg;base64,[A-Za-z0-9+/=]+$/.test(b.shot) && b.shot.length < 125000 ? b.shot : '';
  const rec = { at: new Date().toISOString(), note: txt(b.note, 2000), state: JSON.stringify(b.state || {}).slice(0, 30000), log: Array.isArray(b.log) ? b.log.slice(-80).map(l => txt(l, 600)) : [] };
  const ip = req.headers.get('CF-Connecting-IP') || 'local';
  const r = await stub.fetch('https://reports/put?ip=' + encodeURIComponent(ip), { method: 'POST', body: JSON.stringify({ rec, shot }) });
  return cors(origin, new Response(await r.text(), { status: r.status, headers: { 'content-type': 'application/json' } }));
}
export class Reports {
  constructor(ctx) { this.ctx = ctx; this.last = new Map(); }
  async fetch(req) {
    const u = new URL(req.url), st = this.ctx.storage;
    if (u.pathname === '/get') {
      const id = u.searchParams.get('id') || '';const rec = await st.get('r:' + id);if (!rec) return json({ error: 'gone' }, 404);
      return json({ id, ...rec, shot: (await st.get('s:' + id)) || '' });
    }
    const ip = u.searchParams.get('ip') || '', now = Date.now();
    if (now - (this.last.get(ip) || 0) < 8000) return json({ error: 'slow' }, 429);
    this.last.set(ip, now); if (this.last.size > 2000) this.last.clear();
    const { rec, shot } = await req.json(), id = newId() + newId().slice(0, 4);
    await st.put('r:' + id, rec); if (shot) await st.put('s:' + id, shot);
    const ids = (await st.get('ids')) || []; ids.push(id);
    while (ids.length > REP_KEEP) { const old = ids.shift(); await st.delete(['r:' + old, 's:' + old]); }
    await st.put('ids', ids);
    return json({ id });
  }
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (url.pathname === '/status') return json({ open: true, app: 'funhaus' });
    const rm = url.pathname.match(/^\/report(?:\/([a-z0-9]{10}))?$/);
    if (rm) {
      const origin = req.headers.get('Origin');
      if (req.method === 'GET' && req.headers.get('x-debug-key')) return report(req, env, origin || '*', rm[1]);
      if (!originOk(origin, env)) return new Response('Not from a Funhaus page', { status: 403 });
      return report(req, env, origin, rm[1]);
    }
    if (url.pathname === '/bot') {
      const origin = req.headers.get('Origin');
      if (!originOk(origin, env)) return new Response('Not from a Funhaus page', { status: 403 });
      return bot(req, env, origin);
    }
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
