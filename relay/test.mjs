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
A.ws.send(JSON.stringify({ t: 'cfg', cfg: { room: 'ball', width: 12, evil: 1 } }));
const cf = await B.next('cfg'); ok(cf.cfg.room === 'ball' && cf.cfg.width === 12 && !('evil' in cf.cfg), 'room settings cleaned and shared');
B.ws.close(); ok((await A.next('leave')).from === wb.id, 'leaving is announced');
const C = await open(); const wc = await C.next('welcome'); ok(wc.cfg && wc.cfg.room === 'ball', 'late joiner gets the room settings');
A.ws.close(); C.ws.close(); process.exit(0);
