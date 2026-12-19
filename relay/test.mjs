// Two guests join a room, see each other, exchange state, chat and a signaling message, then one leaves.
import WebSocket from 'ws';
const base = process.argv[2] || 'ws://127.0.0.1:8787';
const room = 'test-' + Math.random().toString(36).slice(2, 8);
const open = () => new Promise((res, rej) => {
  const ws = new WebSocket(`${base}/ws?room=${room}`, { headers: { Origin: 'http://localhost:8000' } });
  const inbox = []; let wake = null;
  ws.on('message', d => { inbox.push(JSON.parse(d)); if (wake) wake(); });
  ws.on('open', () => res({ ws, next: async t => { for (;;) { const i = inbox.findIndex(m => m.t === t); if (i >= 0) return inbox.splice(i, 1)[0]; await new Promise(r => { wake = r; setTimeout(r, 3000); }); } } }));
  ws.on('error', rej);
});
const ok = (c, msg) => { if (!c) { console.error('FAIL', msg); process.exit(1); } console.log('ok', msg); };
const A = await open(); const wa = await A.next('welcome'); ok(wa.id && wa.peers.length === 0, 'first guest welcomed alone');
A.ws.send(JSON.stringify({ t: 'hello', name: 'Ann', cart: { n: 4, styles: [0, 2, 3, 4] } }));
await new Promise(r => setTimeout(r, 200));
const B = await open(); const wb = await B.next('welcome'); ok(wb.peers.length === 1 && wb.peers[0].name === 'Ann', 'second guest sees the first');
B.ws.send(JSON.stringify({ t: 'hello', name: 'Bo', cart: { n: 2 } }));
ok((await A.next('hello')).name === 'Bo', 'first guest hears the second arrive');
B.ws.send(JSON.stringify({ t: 'st', x: 1, z: 2, yaw: 0.5, scr: 'live' }));
const st = await A.next('st'); ok(st.x === 1 && st.scr === 'live' && st.from === wb.id, 'state relayed');
A.ws.send(JSON.stringify({ t: 'chat', text: 'hi <b>there</b>' }));
ok((await B.next('chat')).text === 'hi <b>there</b>', 'chat relayed as plain text');
A.ws.send(JSON.stringify({ t: 'sig', to: wb.id, data: { d: { type: 'offer', sdp: 'x' } } }));
ok((await B.next('sig')).data.d.type === 'offer', 'signaling reaches only its target');
A.ws.send(JSON.stringify({ t: 'cfg', cfg: { room: 'ball', width: 12, door: true, evil: 1 } }));
const cf = await B.next('cfg'); ok(cf.cfg.room === 'ball' && cf.cfg.width === 12 && cf.cfg.door === true && !('evil' in cf.cfg), 'room settings cleaned and shared');
B.ws.send(JSON.stringify({ t: 'punch', s: 'r' }));
ok((await A.next('punch')).s === 'r', 'punch shown to others');
A.ws.send(JSON.stringify({ t: 'hit', to: wb.id, dx: 0.6, dz: -9 }));
const hit = await B.next('hit'); ok(hit.from === wa.id && hit.dx === 0.6 && hit.dz === -1, 'hit reaches its target, cleaned');
B.ws.send(JSON.stringify({ t: 'st', x: 1, z: 2, yaw: 0, scr: 'bars', tilt: 1.57, fx: 0, fz: 1 }));
const st2 = await A.next('st'); ok(st2.tilt === 1.57 && st2.fz === 1, 'knocked-over state relayed');
const http = base.replace(/^ws/, 'http');
const post = (o, origin = 'http://localhost:8000') => fetch(http + '/bot', { method: 'POST', headers: { origin, 'content-type': 'application/json' }, body: JSON.stringify(o) });
ok((await post({ messages: [{ role: 'user', content: 'hi' }] }, 'https://evil.example')).status === 403, 'bot refuses other sites');
const br = await post({ messages: [{ role: 'user', content: 'hi' }] });
ok(br.status === 503 || br.status === 200 || br.status === 400, 'bot answers (503 without a key) ' + br.status);
// debug reports: written from a Funhaus page, read back only with the key (DEBUG_KEY is set only in local tests)
const rp = await fetch(http + '/report', { method: 'POST', headers: { origin: 'http://localhost:8000', 'content-type': 'application/json' }, body: JSON.stringify({ note: 'the snakes are purple', state: { room: 'oct' }, log: ['err 1'], shot: 'data:image/jpeg;base64,/9j/AAAA' }) });
if (rp.status === 503) ok(true, 'reports off without a key');
else {
  const { id } = await rp.json(); ok(/^[a-z0-9]{10}$/.test(id || ''), 'report stored ' + id);
  ok((await fetch(http + '/report/' + id)).status === 403, 'report not readable without the key');
  const key = process.env.DEBUG_KEY;
  if (key) { const g = await (await fetch(http + '/report/' + id, { headers: { 'x-debug-key': key } })).json(); ok(g.note === 'the snakes are purple' && g.shot.startsWith('data:image/jpeg') && g.log[0] === 'err 1', 'report read back with the key'); }
  ok((await fetch(http + '/report', { method: 'POST', headers: { origin: 'https://evil.example' }, body: '{}' })).status === 403, 'reports refused from other sites');
}
B.ws.close(); ok((await A.next('leave')).from === wb.id, 'leaving is announced');
const C = await open(); const wc = await C.next('welcome'); ok(wc.cfg && wc.cfg.room === 'ball', 'late joiner gets the room settings');
A.ws.close(); C.ws.close(); process.exit(0);
