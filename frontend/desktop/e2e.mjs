/* 端到端冒烟：像桌面壳那样真实调用本地后端。
 *
 * 跑法（先起后端）：
 *   cd packages && python -m medserver --port 8877 --dev
 *   node frontend/desktop/e2e.mjs 8877
 *
 * 验证的是「前后端分离真的通了」：激活 → 拉方法卡 → 签名提交 → 轮询状态。
 * 不校验算法结果（那要真数据），只校验契约。
 */
const PORT = process.argv[2] || '8877';
const BASE = `http://127.0.0.1:${PORT}/api/v1`;
const enc = new TextEncoder();
const out = [];
let failed = 0;

const hex = (buf) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, '0')).join('');

function check(name, cond, detail = '') {
  out.push({ name, ok: !!cond, detail });
  if (!cond) failed += 1;
  console.log(`${cond ? '✓' : '✗'} ${name}${detail ? '（' + detail + '）' : ''}`);
}

async function sign(keyBytes, method, path, bodyBytes) {
  const ts = Math.floor(Date.now() / 1000);
  const nonce = hex(crypto.getRandomValues(new Uint8Array(8)).buffer);
  const digest = hex(await crypto.subtle.digest('SHA-256', bodyBytes));
  const msg = [method, path, String(ts), nonce, digest].join('\n');
  const k = await crypto.subtle.importKey(
    'raw', keyBytes, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  const sig = hex(await crypto.subtle.sign('HMAC', k, enc.encode(msg)));
  return { 'X-Kunai-Ts': String(ts), 'X-Kunai-Nonce': nonce, 'X-Kunai-Sign': sig };
}

// 1) 健康
const health = await (await fetch(`http://127.0.0.1:${PORT}/health`)).json();
check('后端在线', health.ok, `v${health.version}`);

// 2) 激活
const act = await fetch(`${BASE}/auth/activate`, {
  method: 'POST', headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ license_key: 'kunai-e2e-0001', machine_id: 'e2e' }),
});
const auth = await act.json();
check('激活', act.ok, act.ok ? `${auth.features.length} 模块` : auth.detail);

const token = auth.access;
const keyBytes = new Uint8Array(auth.session_key.match(/.{2}/g).map((h) => parseInt(h, 16)));

// 3) 方法卡
const methods = await (await fetch(`${BASE}/methods`, {
  headers: { Authorization: `Bearer ${token}` } })).json();
check('拉取方法卡', methods.count > 0, `${methods.count} 个`);
check('前端拿不到实现路径', !JSON.stringify(methods).includes('kunai.med'));

// 4) 签名提交
const payload = { method_id: 'cox.multivariable', params: { data: 'e2e.csv', vars: 'age' } };
const bytes = enc.encode(JSON.stringify(payload));
const headers = {
  'Content-Type': 'application/json',
  Authorization: `Bearer ${token}`,
  ...(await sign(keyBytes, 'POST', '/api/v1/jobs', bytes)),
};
const sub = await fetch(`${BASE}/jobs`, { method: 'POST', headers, body: bytes });
const job = await sub.json();
check('签名提交任务', sub.ok, sub.ok ? job.id : job.detail);

// 5) 轮询
let status = job.status || '';
for (let i = 0; i < 40 && !['done', 'failed', 'canceled'].includes(status); i += 1) {
  await new Promise((r) => setTimeout(r, 100));
  const cur = await (await fetch(`${BASE}/jobs/${job.id}`, {
    headers: { Authorization: `Bearer ${token}` } })).json();
  status = cur.status;
}
check('任务状态机收敛', ['done', 'failed'].includes(status), `status=${status}`);

// 6) 分片上传（GB 级数据通道）
const blob = new Uint8Array(1500).map((_, i) => i % 251);
const meta = { name: 'slide.svs', size: blob.length, sha256: '', chunk_size: 1024 };
const metaBytes = enc.encode(JSON.stringify(meta));
const metaHeaders = {
  'Content-Type': 'application/json',
  Authorization: `Bearer ${token}`,
  ...(await sign(keyBytes, 'POST', '/api/v1/uploads', metaBytes)),
};
const created = await fetch(`${BASE}/uploads`, {
  method: 'POST', headers: metaHeaders, body: metaBytes,
});
const sess = await created.json();
check('建上传会话', created.ok, created.ok ? sess.upload_id : sess.detail);

for (let i = 0; i < (sess.total_chunks || 0); i += 1) {
  const piece = blob.slice(i * 1024, Math.min((i + 1) * 1024, blob.length));
  const rel = `/uploads/${sess.upload_id}/chunks/${i}`;
  const res = await fetch(BASE + rel, {
    method: 'PUT',
    headers: {
      Authorization: `Bearer ${token}`,
      ...(await sign(keyBytes, 'PUT', '/api/v1' + rel, piece)),
    },
    body: piece,
  });
  check(`上传第 ${i + 1} 片`, res.ok, `HTTP ${res.status}`);
}

const doneRel = `/uploads/${sess.upload_id}/complete`;
const doneRes = await fetch(BASE + doneRel, {
  method: 'POST',
  headers: {
    Authorization: `Bearer ${token}`,
    ...(await sign(keyBytes, 'POST', '/api/v1' + doneRel, new Uint8Array())),
  },
});
const merged = await doneRes.json();
check('合并并校验', doneRes.ok && merged.size === blob.length,
  doneRes.ok ? merged.sha256.slice(0, 12) : merged.detail);
check('返回引用而非路径', String(merged.ref || '').startsWith('upload://'), merged.ref);

// 7) 未签名提交被拒
const bad = await fetch(`${BASE}/jobs`, {
  method: 'POST',
  headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
  body: bytes,
});
check('无签名被拒', bad.status === 401, `HTTP ${bad.status}`);

console.log(`\n${out.filter((o) => o.ok).length} 通过，${failed} 失败`);
process.exit(failed ? 1 : 0);
