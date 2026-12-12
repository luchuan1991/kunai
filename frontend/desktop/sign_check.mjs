/* 跨语言签名一致性检查：前端（WebCrypto）与后端（Python hmac）必须算出同一个签名。
 *
 * 这里最容易出的问题是编码：JS 的 JSON.stringify 与 Python 的 json.dumps 默认
 * 分隔符不同（前者 `{"a":1}`，后者 `{"a": 1}`），字节不一致签名就永远对不上。
 * 所以前端**必须**先 stringify 再编码，服务端**必须**读原始字节而不是重新序列化。
 *
 * 跑法：node frontend/desktop/sign_check.mjs
 */
const KEY_HEX = '00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff';
const BODY = '{"method_id":"cox.multivariable","params":{"data":"a.csv","vars":"age"}}';
const TS = 1764326400;
const NONCE = 'deadbeefcafe0001';

function hex(buf) {
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, '0')).join('');
}

const keyBytes = new Uint8Array(KEY_HEX.match(/.{2}/g).map((h) => parseInt(h, 16)));
const bodyBytes = new TextEncoder().encode(BODY);

const digest = hex(await crypto.subtle.digest('SHA-256', bodyBytes));
const canonical = ['POST', '/api/v1/jobs', String(TS), NONCE, digest].join('\n');

const key = await crypto.subtle.importKey(
  'raw', keyBytes, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
const sign = hex(await crypto.subtle.sign('HMAC', key, new TextEncoder().encode(canonical)));

console.log(JSON.stringify({ digest, canonical, sign }));
