"""微信支付在线购买与 402 购买提示：下单签名、回调验签解密、权益发放、轮询兜底。

测试用自带的临时 RSA 密钥对与纯 Python AES-GCM 加密构造回调报文，不访问真实微信支付。
"""
import base64
import json
import secrets
import time
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import accounts, billing, llm_costing, membership, payments, registration, rewards
from app import security, wxpay, wxpay_crypto
from app.api.account import router as account_router
from app.api.billing import router as billing_router

MCH = "1900000001"
APP = "wx_test_app"
SERIAL = "TEST_SERIAL_001"
API_V3_KEY = "0123456789abcdef0123456789abcdef"

TEST_PRIVATE = """-----BEGIN RSA PRIVATE KEY-----
MIIEowIBAAKCAQEAvZzM3HSTb91V3SNE3ojtiz/gn1gfGBiC2P3L9dCjSJW1Ueoz
mpdktln2Flw/DThK+jQaaSsuH4OsrAvSyGymvEl1jAcK3wR/15Powg2QavY1eO9s
TcYUPN8T9Km5t23DsilfGyl8Z93utVxB8tMfMA6CAxOeUkVIXIUUIcVLgBKldXvw
Nb6JkvIG5kM8jOh7HKYy5XdY3FsKZUbM7kiAxFUewSUrtSF/tJlNag1qw5YrGwh+
q3nCsdaafi7U5jUGZkEj4DCiKbGPrclQeAwNYc0VfB2UZGePLfV2uP4RPn3Bp1vx
4/Y5g6P6CnFSZGAQM0CG+8omGy7CaeEPdTTFmQIDAQABAoIBABSrSwmdC5VeI0X/
2joH4x0S0YGNMZaG1Xyh7eHV5Ha9Gw7a4NUxO6FFHTZCx/zA7itoEpj0RArbZ685
eriuX16XA2FIQz8cVnNBhFXi9KM0Q4/zSXMQ7JPWHW7GMaB1Lqf1KpDjbNRFtQfA
DtBRg0zRyApd0RxWwRSUzSUBRMGpFqFSjvG1bByrhFFAzeO9tCiASdeILshv41KZ
Mcz6yLjY6O3mbs/F9KsSPHzSdS5DIoRXfa7v2PFPm/hgums34eBtG+6Lk62hVDhd
AZ1HYU69IhorGTCp9K7YrlXPJfqg7snnBYSyufCApDLA7VkW9qFtFOKeD7IPc+xN
E+9kToECgYEA44DjtfO93vkrCEs/wiymO3a7n3geuaMuralx3ICYTHpac4Oz28B6
2PBpWePCCejvfZlSwcFsOKbxZWwzKWLQD66oiLLBJYSzIKOKXuouUfUHCDoxgnT9
biCqb08WWl4Knebrpca/IjNWBDqOQ6AdALE7lF8lsgS+4cVCMTpPzyUCgYEA1Vzm
xEgnKKmOxWLtuLVFsTxCyZ1vVGERkRsh5Zmr/ItISz8vfr9yB+l+hArGk5HTFZaQ
rzXSxn1CL+kbY/1vY1sJZkxp9d1KDKZwd6LB+bNZ8gxqFhm6x5SynouJQ0iNLRxA
uux4ycvEwvL21aVu7obCf/P48H/2r8YgJk/QHGUCgYEAhs3Ln/fyjNmVzw9Pk04D
nf6HxEFX62Wu9gYOSrsEA2UIjaP/gfn2kO87baEQS/DzX7fnGpny90qshQ1s71v2
ryQuBvnsir+rqG5fQkh+8989sHlS9ts9g/DlLJlvRFKu9ctr3En83VYP5OeRfq60
IMHj7NHIM0iulnbc9vB3c+UCgYAl57JLrrHeRHlL0e5/wRyXhygqX2DW8cPILrTP
8IQggrIeRCRw9RwSEcZbOPrcXqzMigo8RmiiwMAQeO5Xzj+KvDKoTO0KM/0i0DLs
3ipt7RIOsWvrbzjCmkU9a3bAUFRcbkeFrdsrpprXM4jsnc5ea+yEBNj2CRXPVniB
te44DQKBgHs23YS6Xxnp6mAAtcEST1F5CNzck9GRdDT5cAwp1MQQuw2lwKAbXq7N
DkgBno5F83W7nQEES3DSfSdd0zwIec2s/jveWaEZqOHbagNQ8V/kSMgi7PUnPDGU
wgOBJzAo12G/LrR1fZwWJkwgtOK8YhN3uOzZJ79WG8agsTo9MZI+
-----END RSA PRIVATE KEY-----
"""


def _public_pem_from_private(pem: str) -> str:
    seq = wxpay_crypto._der_read(wxpay_crypto._pem_body(pem), 0)[1]
    pos = wxpay_crypto._der_read(seq, 0)[2]          # version
    _, n_raw, pos = wxpay_crypto._der_read(seq, pos)
    _, e_raw, _ = wxpay_crypto._der_read(seq, pos)
    n, e = int.from_bytes(n_raw, "big"), int.from_bytes(e_raw, "big")

    def length(v):
        raw = v.to_bytes((v.bit_length() + 7) // 8 or 1, "big")
        return (b"\x00" + raw) if raw[0] & 0x80 else raw

    def tlv(tag, body):
        size = len(body)
        if size < 128:
            return bytes([tag, size]) + body
        raw = size.to_bytes((size.bit_length() + 7) // 8, "big")
        return bytes([tag, 0x80 | len(raw)]) + raw + body

    def der_int(v):
        return tlv(0x02, length(v))

    rsa_pub = tlv(0x30, der_int(n) + der_int(e))
    alg = bytes.fromhex("300d06092a864886f70d0101010500")
    spki = tlv(0x30, alg + tlv(0x03, b"\x00" + rsa_pub))
    b64 = base64.b64encode(spki).decode()
    return "-----BEGIN PUBLIC KEY-----\n" + "\n".join(b64[i:i + 64] for i in range(0, len(b64), 64)) + "\n-----END PUBLIC KEY-----\n"


def _fake_cert_from_private(pem: str, serial: str = "7585B342BC17B66762EB8DF377329703DD4E61D9") -> str:
    """构造一个结构合法的 X.509 证书（自签占位），内嵌 pem 对应的 RSA 公钥。"""
    spki_pem = _public_pem_from_private(pem)
    spki = base64.b64decode("".join(spki_pem.splitlines()[1:-1]))

    def tlv(tag, body):
        size = len(body)
        if size < 128:
            return bytes([tag, size]) + body
        raw = size.to_bytes((size.bit_length() + 7) // 8, "big")
        return bytes([tag, 0x80 | len(raw)]) + raw + body

    def der_int(v):
        raw = v.to_bytes((v.bit_length() + 7) // 8 or 1, "big")
        if raw[0] & 0x80:
            raw = b"\x00" + raw
        return tlv(0x02, raw)

    alg = bytes.fromhex("300d06092a864886f70d0101010500")
    name = tlv(0x30, tlv(0x31, tlv(0x30, bytes.fromhex("06035504030c00"))))
    validity = tlv(0x30, tlv(0x17, b"260101000000Z") + tlv(0x17, b"360101000000Z"))
    tbs = tlv(0x30, tlv(0xA0, der_int(2)) + der_int(int(serial, 16)) + alg + name + validity + name + spki)
    cert = tlv(0x30, tbs + alg + tlv(0x03, b"\x00" + b"\x00" * 16))
    b64 = base64.b64encode(cert).decode()
    return "-----BEGIN CERTIFICATE-----\n" + "\n".join(b64[i:i + 64] for i in range(0, len(b64), 64)) + "\n-----END CERTIFICATE-----\n"


def _gcm_encrypt(key: bytes, nonce: bytes, plaintext: bytes, aad: bytes = b"") -> bytes:
    words, nr = wxpay_crypto._aes_expand(key)
    h = int.from_bytes(wxpay_crypto._aes_encrypt_block(words, nr, bytes(16)), "big")
    j0 = nonce + b"\x00\x00\x00\x01"
    stream, counter = b"", j0
    for _ in range(0, len(plaintext), 16):
        counter = wxpay_crypto._inc32(counter)
        stream += wxpay_crypto._aes_encrypt_block(words, nr, counter)
    body = bytes(a ^ b for a, b in zip(plaintext, stream))
    aad_pad = aad + b"\x00" * (-len(aad) % 16)
    body_pad = body + b"\x00" * (-len(body) % 16)
    lengths = (len(aad) * 8).to_bytes(8, "big") + (len(body) * 8).to_bytes(8, "big")
    digest = wxpay_crypto._ghash(h, aad_pad + body_pad + lengths)
    mask = wxpay_crypto._aes_encrypt_block(words, nr, j0)
    tag = bytes(a ^ b for a, b in zip(mask, digest.to_bytes(16, "big")))
    return body + tag


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(accounts, "ACCOUNTS_DIR", tmp_path)
    monkeypatch.setattr(accounts, "DB_PATH", tmp_path / "account.db")
    monkeypatch.setattr(accounts, "_PHONE_SALT", None)
    for name in ("KUNAI_WXPAY_MCH_ID", "KUNAI_WXPAY_APP_ID", "KUNAI_WXPAY_SERIAL_NO",
                 "KUNAI_WXPAY_PRIVATE_KEY_PATH", "KUNAI_WXPAY_API_V3_KEY",
                 "KUNAI_WXPAY_PLATFORM_PUBLIC_KEY_PATH", "KUNAI_WXPAY_PLATFORM_SERIAL",
                 "KUNAI_WXPAY_NOTIFY_URL", "KUNAI_PUBLIC_BASE_URL",
                 "KUNAI_WXPAY_JSAPI_APP_ID", "KUNAI_WXPAY_JSAPI_APP_SECRET",
                 "KUNAI_WXPAY_JSAPI_REDIRECT_URI"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("KUNAI_SECURITY", "strict")
    monkeypatch.setenv("KUNAI_REQUIRE_LOGIN", "1")
    monkeypatch.delenv("KUNAI_ADMIN_USERS", raising=False)
    accounts.init_db()
    billing.init_db()
    registration.save(registration.Settings(mode="open"), "", 0)
    app = FastAPI()
    app.middleware("http")(security.guard)
    app.include_router(account_router)
    app.include_router(billing_router)
    with TestClient(app, client=("127.0.0.1", 12345)) as browser:
        yield browser


@pytest.fixture
def enabled(client, tmp_path, monkeypatch):
    key_path = tmp_path / "apiclient_key.pem"
    key_path.write_text(TEST_PRIVATE, encoding="utf-8")
    pub_path = tmp_path / "wechatpay_pub.pem"
    pub_path.write_text(_public_pem_from_private(TEST_PRIVATE), encoding="utf-8")
    for name, value in {
        "KUNAI_WXPAY_MCH_ID": MCH, "KUNAI_WXPAY_APP_ID": APP,
        "KUNAI_WXPAY_SERIAL_NO": SERIAL, "KUNAI_WXPAY_PRIVATE_KEY_PATH": str(key_path),
        "KUNAI_WXPAY_API_V3_KEY": API_V3_KEY, "KUNAI_WXPAY_PLATFORM_PUBLIC_KEY_PATH": str(pub_path),
        "KUNAI_WXPAY_PLATFORM_SERIAL": "PUB_KEY_ID_TEST",
        "KUNAI_WXPAY_NOTIFY_URL": "https://research.example.com/api/billing/wechat/notify",
    }.items():
        monkeypatch.setenv(name, value)
    return client


def _user(phone="13800001000", password="fixture-password"):
    user = accounts.create_user(phone, "buyer", password)
    return user, {"Authorization": "Bearer " + accounts.issue_session(user["id"], "test")}


def _mock_wechat(monkeypatch, calls, native=None, query=None):
    def fake_request(method, url, data=None, headers=None, timeout=None):
        calls.append({"method": method, "url": url, "data": data, "headers": headers or {}})
        if method == "POST":
            payload = native if native is not None else {"code_url": "weixin://wxpay/bizpayurl?pr=test123"}
            status = 200
        else:
            payload = query if query is not None else {"trade_state": "NOTPAY", "amount": {"total": 0}}
            status = 200
        if isinstance(payload, dict) and payload.get("_status"):
            status = payload["_status"]
        return SimpleNamespace(status_code=status, content=json.dumps(payload).encode(),
                               headers={}, json=lambda: payload)

    monkeypatch.setattr(wxpay.requests, "request", fake_request)


def _notify(client, order_no, total_fen, transaction_id="wx-tx-1", *, key=API_V3_KEY,
            sign_key=TEST_PRIVATE, tamper=False, appid=APP):
    tx = {"mchid": MCH, "appid": appid, "out_trade_no": order_no, "transaction_id": transaction_id,
          "trade_state": "SUCCESS", "amount": {"total": total_fen, "payer_total": total_fen}}
    nonce = secrets.token_hex(6)
    aad = "transaction"
    cipher = _gcm_encrypt(key.encode(), nonce.encode(), json.dumps(tx).encode(), aad.encode())
    body = json.dumps({
        "id": "evt-1", "event_type": "TRANSACTION.SUCCESS",
        "resource": {"algorithm": "AEAD_AES_256_GCM",
                     "ciphertext": base64.b64encode(cipher).decode(),
                     "nonce": nonce, "associated_data": aad, "original_type": "transaction"},
    }).encode()
    timestamp = str(int(time.time()))
    header_nonce = secrets.token_hex(8)
    signature = wxpay_crypto.rsa_sign_sha256(
        sign_key, f"{timestamp}\n{header_nonce}\n".encode() + body + b"\n")
    if tamper:
        signature = ("A" if signature[0] != "A" else "B") + signature[1:]
    return client.post("/api/billing/wechat/notify", content=body, headers={
        "Wechatpay-Timestamp": timestamp, "Wechatpay-Nonce": header_nonce,
        "Wechatpay-Signature": signature, "Wechatpay-Serial": "PUB_KEY_ID_TEST",
        "Content-Type": "application/json"})


def test_purchase_options_and_requires_login(client):
    data = client.get("/api/billing/purchase-options").json()
    assert data["ok"] and data["wechat_pay"] is False and data["jsapi"] is False
    assert [c["code"] for c in data["cards"]] == ["month", "quarter", "year"]
    assert data["points"]["points_per_yuan"] == membership.POINTS_PER_YUAN
    assert client.post("/api/billing/purchase-orders", json={"item": "card:month"}).status_code == 401
    user, headers = _user()
    unconfigured = client.post("/api/billing/purchase-orders", json={"item": "card:month"},
                               headers=headers)
    assert unconfigured.status_code == 400 and "尚未开通" in unconfigured.json()["detail"]


def test_card_purchase_notify_and_idempotency(enabled, monkeypatch):
    client = enabled
    assert client.get("/api/billing/purchase-options").json()["wechat_pay"] is True
    calls = []
    _mock_wechat(monkeypatch, calls)
    user, headers = _user()
    created = client.post("/api/billing/purchase-orders", json={"item": "card:month"}, headers=headers)
    assert created.status_code == 200, created.text
    order = created.json()["order"]
    assert order["amount"] == membership.CARDS["month"]["price"] == 99
    assert order["qr"].startswith("data:image/png;base64,")
    assert order["code_url"] == "weixin://wxpay/bizpayurl?pr=test123"
    assert order["status"] == "pending"
    # 下单请求：金额按分、带 v3 签名头、商户号与 AppID 正确
    method, url, body, headers_sent = (calls[0]["method"], calls[0]["url"],
                                       json.loads(calls[0]["data"].decode()), calls[0]["headers"])
    assert method == "POST" and url == wxpay.API_BASE + wxpay.NATIVE_PATH
    assert body["mchid"] == MCH and body["appid"] == APP and body["amount"]["total"] == 9900
    assert body["out_trade_no"] == order["order_no"]
    assert body["notify_url"].endswith("/api/billing/wechat/notify")
    assert headers_sent["Authorization"].startswith(
        f'WECHATPAY2-SHA256-RSA2048 mchid="{MCH}"')
    assert f'serial_no="{SERIAL}"' in headers_sent["Authorization"]

    # 未支付前：轮询显示 pending
    pending = client.get(f"/api/billing/purchase-orders/{order['order_no']}", headers=headers)
    assert pending.json()["order"]["status"] == "pending"
    assert membership.balance(user["id"])["vip_ai"] is False

    # 微信回调：验签解密后自动开卡
    notified = _notify(client, order["order_no"], 9900)
    assert notified.status_code == 200 and notified.json()["code"] == "SUCCESS"
    bal = membership.balance(user["id"])
    assert bal["vip_ai"] is True and bal["plan"] == "member" and bal["card_days_left"] >= 30
    assert rewards.entitlements(user["id"])["gpu_hours"] == membership.CARDS["month"]["per_period"]["gpu"]
    with accounts._conn() as conn:
        row = conn.execute("SELECT status,channel FROM orders WHERE order_no=?",
                           (order["order_no"],)).fetchone()
    assert row["status"] == "paid" and row["channel"] == "wechat"

    # 回调重试：幂等，不重复发放
    before = len(rewards.list_grants(user["id"]))
    again = _notify(client, order["order_no"], 9900, transaction_id="wx-tx-1")
    assert again.status_code == 200
    assert len(rewards.list_grants(user["id"])) == before
    paid = client.get(f"/api/billing/purchase-orders/{order['order_no']}", headers=headers).json()
    assert paid["order"]["status"] == "paid" and paid["order"]["balance"]["vip_ai"] is True


def test_points_purchase_and_poll_query_fallback(enabled, monkeypatch):
    client = enabled
    calls = []
    _mock_wechat(monkeypatch, calls)
    user, headers = _user("13800002000")
    created = client.post("/api/billing/purchase-orders",
                          json={"item": "points", "yuan": 10}, headers=headers)
    assert created.status_code == 200, created.text
    order = created.json()["order"]
    assert order["amount"] == 10 and json.loads(calls[0]["data"].decode())["amount"]["total"] == 1000

    # 回调丢失：轮询时主动向微信查单，交易成功则补发积分
    _mock_wechat(monkeypatch, calls, query={
        "trade_state": "SUCCESS", "transaction_id": "wx-tx-points",
        "amount": {"total": 1000, "payer_total": 1000}})
    polled = client.get(f"/api/billing/purchase-orders/{order['order_no']}", headers=headers).json()
    assert polled["order"]["status"] == "paid"
    quote = membership.points_quote(10)
    assert polled["order"]["item"] == "points" and polled["order"]["points"] == quote["points"]
    assert accounts.get_user(user["id"])["compute"] == 300 + quote["points"]
    query_call = calls[-1]
    assert query_call["method"] == "GET" and order["order_no"] in query_call["url"]
    assert "mchid=" + MCH in query_call["url"]


def test_notify_rejects_tampering_wrong_amount_and_bad_key(enabled, monkeypatch):
    client = enabled
    calls = []
    _mock_wechat(monkeypatch, calls)
    user, headers = _user("13800003000")
    order = client.post("/api/billing/purchase-orders", json={"item": "card:quarter"},
                        headers=headers).json()["order"]
    total = round(membership.CARDS["quarter"]["price"] * 100)
    # 签名被篡改
    assert _notify(client, order["order_no"], total, tamper=True).status_code == 400
    # 解密密钥不对（标签校验失败）
    assert _notify(client, order["order_no"], total, key="f" * 32).status_code == 400
    # 金额与订单不一致
    assert _notify(client, order["order_no"], total - 100).status_code == 400
    assert membership.balance(user["id"])["vip_ai"] is False
    with accounts._conn() as conn:
        assert conn.execute("SELECT status FROM orders WHERE order_no=?",
                            (order["order_no"],)).fetchone()["status"] == "pending"
    # 别的用户不能查看该订单
    _, other = _user("13800003001")
    assert client.get(f"/api/billing/purchase-orders/{order['order_no']}",
                      headers=other).status_code == 404


def test_non_vip_llm_limit_marks_purchase(client, monkeypatch):
    user, _ = _user("13800004000")
    with accounts._conn() as conn:
        conn.execute("UPDATE users SET compute=0 WHERE id=?", (user["id"],))
    monkeypatch.setenv("KUNAI_LLM_MONTHLY_BUDGET_YUAN", "100")
    monkeypatch.setenv("KUNAI_LLM_MAX_CALL_YUAN", "1")
    monkeypatch.setenv("KUNAI_LLM_PRICES_JSON",
                       '{"demo":{"input_yuan_per_million":100,"output_yuan_per_million":100}}')
    with pytest.raises(llm_costing.LLMUsageLimit) as exc:
        llm_costing.reserve_call(user["id"], "demo", "https://example.invalid", own_key=False,
                                 input_bytes=200, max_output_tokens=100)
    assert exc.value.purchase is True
    # 未登录不是购买场景
    with pytest.raises(llm_costing.LLMUsageLimit) as anon:
        llm_costing.reserve_call(0, "demo", "https://example.invalid", own_key=False,
                                 input_bytes=200, max_output_tokens=100)
    assert anon.value.purchase is False


def test_verify_falls_back_to_platform_certificate_by_serial(enabled, monkeypatch):
    """应答头是平台证书序列号时，按序列号从 /v3/certificates 取证书验签。"""
    client = enabled
    cfg = wxpay.config()
    assert cfg is not None
    serial = "7585B342BC17B66762EB8DF377329703DD4E61D9"
    cert_pem = _fake_cert_from_private(TEST_PRIVATE, serial)
    nonce = secrets.token_hex(6)
    cipher = _gcm_encrypt(API_V3_KEY.encode(), nonce.encode(), cert_pem.encode(), b"certificate")
    monkeypatch.setattr(wxpay, "_platform_certificates", lambda _cfg: {serial: cert_pem})
    body = b'{"code":"NO_AUTH","message":"test"}'
    timestamp = str(int(time.time()))
    header_nonce = secrets.token_hex(8)
    signature = wxpay_crypto.rsa_sign_sha256(
        TEST_PRIVATE, f"{timestamp}\n{header_nonce}\n".encode() + body + b"\n")
    headers = {"Wechatpay-Timestamp": timestamp, "Wechatpay-Nonce": header_nonce,
               "Wechatpay-Signature": signature, "Wechatpay-Serial": serial}
    assert wxpay._verify(cfg, headers, body)
    assert not wxpay._verify(cfg, headers, body + b"x")
    bad = dict(headers, **{"Wechatpay-Serial": "0" * 40})
    assert not wxpay._verify(cfg, bad, body)
    # 解密平台证书的同一套 AEAD 也能解开证书密文
    assert wxpay_crypto.aes_gcm_decrypt(API_V3_KEY.encode(), nonce.encode(), cipher, b"certificate") == cert_pem.encode()


def _mock_refund(monkeypatch, calls, result):
    def fake_request(method, url, data=None, headers=None, timeout=None):
        calls.append({"method": method, "url": url, "data": data, "headers": headers or {}})
        status = 200
        payload = result
        if isinstance(payload, dict) and payload.get("_status"):
            status = payload["_status"]
        return SimpleNamespace(status_code=status, content=json.dumps(payload).encode(),
                               headers={}, json=lambda: payload)

    monkeypatch.setattr(wxpay.requests, "request", fake_request)


def test_wechat_refund_goes_back_to_original_payment(enabled, monkeypatch):
    """后台退款：微信支付的订单调用微信退款接口原路退回，成功后订单才置退款并回收权益。"""
    client = enabled
    calls = []
    _mock_wechat(monkeypatch, calls)
    user, headers = _user("13800005000")
    created = client.post("/api/billing/purchase-orders", json={"item": "card:month"}, headers=headers)
    order = created.json()["order"]
    assert _notify(client, order["order_no"], 9900).status_code == 200
    uid = user["id"]
    assert membership.balance(uid)["vip_ai"] is True
    with accounts._conn() as conn:
        oid = conn.execute("SELECT id FROM orders WHERE order_no=?", (order["order_no"],)).fetchone()["id"]

    # 微信退款失败：订单保持已支付，权益不回收，不写退款记录
    refund_calls = []
    _mock_refund(monkeypatch, refund_calls, {"code": "NOTENOUGH", "message": "基本账户余额不足", "_status": 403})
    with pytest.raises(ValueError, match="微信退款失败"):
        payments.refund_order(oid, 1, "用户申请")
    assert membership.balance(uid)["vip_ai"] is True
    with accounts._conn() as conn:
        assert conn.execute("SELECT status FROM orders WHERE id=?", (oid,)).fetchone()["status"] == "paid"

    # 微信退款成功
    refund_calls.clear()
    _mock_refund(monkeypatch, refund_calls, {"status": "SUCCESS", "refund_id": "50300000001",
                                             "out_refund_no": "R" + order["order_no"]})
    result = payments.refund_order(oid, 1, "用户申请")
    assert result["ok"] and result["wechat_refund"]["status"] == "SUCCESS"
    assert result["wechat_refund"]["refund_id"] == "50300000001"
    call = refund_calls[0]
    body = json.loads(call["data"].decode())
    assert call["method"] == "POST" and call["url"] == wxpay.API_BASE + wxpay.REFUND_PATH
    assert body["out_trade_no"] == order["order_no"]
    assert body["out_refund_no"] == "R" + order["order_no"]
    assert body["amount"] == {"refund": 9900, "total": 9900, "currency": "CNY"}
    assert body["reason"] == "用户申请"
    assert membership.balance(uid)["vip_ai"] is False
    with accounts._conn() as conn:
        assert conn.execute("SELECT status FROM orders WHERE id=?", (oid,)).fetchone()["status"] == "refunded"
        rec = conn.execute("SELECT * FROM wechat_refunds WHERE order_no=?", (order["order_no"],)).fetchone()
        assert rec["refund_id"] == "50300000001" and rec["status"] == "SUCCESS" and rec["amount"] == 99
    # 重复退款被拒绝，不会再调微信
    with pytest.raises(ValueError, match="已退款"):
        payments.refund_order(oid, 1, "")


def test_offline_order_refund_does_not_call_wechat(enabled, monkeypatch):
    client = enabled
    user, _ = _user("13800006000")
    membership.open_card(user["id"], "month", admin_id=1)
    order = billing.list_orders(user["id"])[0]
    calls = []
    _mock_refund(monkeypatch, calls, {"status": "SUCCESS"})
    result = payments.refund_order(order["id"], 1, "线下退款")
    assert result["ok"] and "wechat_refund" not in result
    assert calls == [] and membership.balance(user["id"])["vip_ai"] is False


JSAPI_APP = "wx_official_account"
JSAPI_SECRET = "jsapi_secret_for_test"


def _enable_jsapi(monkeypatch):
    monkeypatch.setenv("KUNAI_WXPAY_JSAPI_APP_ID", JSAPI_APP)
    monkeypatch.setenv("KUNAI_WXPAY_JSAPI_APP_SECRET", JSAPI_SECRET)
    monkeypatch.setenv("KUNAI_PUBLIC_BASE_URL", "https://research.example.com")


def test_jsapi_oauth_flow_and_state_is_one_time(enabled, monkeypatch):
    """微信内首次支付：无 openid 返回 409 → snsapi_base 静默授权 → 保存 openid → 重放失效。"""
    client = enabled
    _enable_jsapi(monkeypatch)
    opts = client.get("/api/billing/purchase-options").json()
    assert opts["jsapi"] is True and opts["wechat_pay"] is True

    user, headers = _user("13800007000")
    need = client.post("/api/billing/purchase-orders",
                       json={"item": "card:month", "channel": "jsapi"}, headers=headers)
    assert need.status_code == 409
    detail = need.json()["detail"]
    assert detail["code"] == "wechat_oauth_required"
    assert detail["oauth_url"].startswith("/api/billing/wechat/oauth/start")
    # 没拿到 openid 前不建单、不调微信
    with accounts._conn() as conn:
        assert conn.execute("SELECT COUNT(*) c FROM orders").fetchone()["c"] == 0

    started = client.get("/api/billing/wechat/oauth/start", params={"next": "/"},
                         headers=headers, follow_redirects=False)
    assert started.status_code == 302
    loc = started.headers["location"]
    assert loc.startswith("https://open.weixin.qq.com/connect/oauth2/authorize?")
    q = parse_qs(urlparse(loc).query)
    assert q["appid"] == [JSAPI_APP] and q["scope"] == ["snsapi_base"]
    assert q["redirect_uri"] == ["https://research.example.com/api/billing/wechat/oauth/callback"]
    state = q["state"][0]

    oauth_calls = []

    def fake_get(url, params=None, timeout=None, allow_redirects=None):
        oauth_calls.append({"url": url, "params": params or {}})
        return SimpleNamespace(status_code=200, json=lambda: {
            "access_token": "tok", "openid": "oBuyerOpenid_1"})

    monkeypatch.setattr(wxpay.requests, "get", fake_get)
    done = client.get("/api/billing/wechat/oauth/callback",
                      params={"state": state, "code": "code123"}, follow_redirects=False)
    assert done.status_code == 302 and done.headers["location"] == "/?wxpay_oauth=1"
    assert oauth_calls[0]["url"] == wxpay.OAUTH_TOKEN
    assert oauth_calls[0]["params"]["appid"] == JSAPI_APP
    assert oauth_calls[0]["params"]["secret"] == JSAPI_SECRET
    assert oauth_calls[0]["params"]["code"] == "code123"
    assert payments.saved_openid(user["id"]) == "oBuyerOpenid_1"

    # state 一次性：重放直接失败并带错误标记跳回站内
    replay = client.get("/api/billing/wechat/oauth/callback",
                        params={"state": state, "code": "code123"}, follow_redirects=False)
    assert replay.status_code == 302 and "wxpay_oauth=error" in replay.headers["location"]
    # 伪造 state 也不能通过
    forged = client.get("/api/billing/wechat/oauth/callback",
                        params={"state": "0" * 32, "code": "code123"}, follow_redirects=False)
    assert forged.status_code == 302 and "wxpay_oauth=error" in forged.headers["location"]


def test_jsapi_order_pay_params_and_notify(enabled, monkeypatch):
    """有 openid 后下 JSAPI 单：appid 用公众号、带 payer.openid、返回签名支付参数；回调按公众号 appid 核销。"""
    client = enabled
    _enable_jsapi(monkeypatch)
    user, headers = _user("13800008000")
    with accounts._conn() as conn:
        conn.execute("INSERT INTO wechat_jsapi_openids(user_id,app_id,openid,created_at,updated_at)"
                     " VALUES(?,?,?,?,?)",
                     (user["id"], JSAPI_APP, "oBuyerOpenid_2", time.time(), time.time()))
        conn.commit()
    calls = []
    _mock_wechat(monkeypatch, calls, native={"prepay_id": "wx_prepay_2026"})
    created = client.post("/api/billing/purchase-orders",
                          json={"item": "card:month", "channel": "jsapi"}, headers=headers)
    assert created.status_code == 200, created.text
    order = created.json()["order"]
    assert order["mode"] == "jsapi" and order["status"] == "pending" and order["amount"] == 99
    assert "qr" not in order and "code_url" not in order

    method, url = calls[0]["method"], calls[0]["url"]
    body = json.loads(calls[0]["data"].decode())
    assert method == "POST" and url == wxpay.API_BASE + wxpay.JSAPI_PATH
    assert body["appid"] == JSAPI_APP and body["mchid"] == MCH
    assert body["payer"] == {"openid": "oBuyerOpenid_2"}
    assert body["amount"]["total"] == 9900 and body["out_trade_no"] == order["order_no"]
    assert body["notify_url"].endswith("/api/billing/wechat/notify")

    pp = order["pay_params"]
    assert pp["appId"] == JSAPI_APP and pp["package"] == "prepay_id=wx_prepay_2026"
    assert pp["signType"] == "RSA" and pp["nonceStr"] and pp["timeStamp"]
    message = f'{pp["appId"]}\n{pp["timeStamp"]}\n{pp["nonceStr"]}\n{pp["package"]}\n'.encode()
    assert wxpay_crypto.rsa_verify_sha256(_public_pem_from_private(TEST_PRIVATE), message, pp["paySign"])

    # 回调 appid 不是本商户关联的 AppID：拒绝
    assert _notify(client, order["order_no"], 9900, appid="wx_someone_else").status_code == 400
    # 公众号 AppID 的支付回调：验签解密后正常开卡
    notified = _notify(client, order["order_no"], 9900, transaction_id="wx-jsapi-tx", appid=JSAPI_APP)
    assert notified.status_code == 200 and notified.json()["code"] == "SUCCESS"
    assert membership.balance(user["id"])["vip_ai"] is True
    with accounts._conn() as conn:
        row = conn.execute("SELECT status FROM orders WHERE order_no=?",
                           (order["order_no"],)).fetchone()
    assert row["status"] == "paid"


def test_notify_for_another_instance_order_is_acknowledged(enabled, monkeypatch):
    """本机版与服务器共用回调地址：服务器收到不属于本库的订单回调只确认收到，不发放权益。"""
    client = enabled
    user, _ = _user("13800009000")
    before = len(rewards.list_grants(user["id"]))
    other = _notify(client, "K99999999999999999LOCAL", 9900)
    assert other.status_code == 200 and other.json()["code"] == "SUCCESS"
    assert other.json()["order_no"] == "K99999999999999999LOCAL"
    assert len(rewards.list_grants(user["id"])) == before


def test_crypto_and_qr_primitives():
    assert wxpay_crypto.aes_gcm_decrypt(
        bytes(32), bytes(12),
        bytes.fromhex("cea7403d4d606b6e074ec5d3baf39d18d0d1c8a799996bf0265b98b5d48ab919")) == bytes(16)
    message = b"GET\n/v3/pay/transactions/out-trade-no/K1?mchid=1\n1700000000\nnonce\n\n"
    signature = wxpay_crypto.rsa_sign_sha256(TEST_PRIVATE, message)
    assert wxpay_crypto.rsa_verify_sha256(_public_pem_from_private(TEST_PRIVATE), message, signature)
    assert not wxpay_crypto.rsa_verify_sha256(
        _public_pem_from_private(TEST_PRIVATE), message + b"x", signature)
    # 平台证书（Wechatpay-Serial 为 40 位十六进制序列号）验签
    cert = _fake_cert_from_private(TEST_PRIVATE)
    assert wxpay_crypto.rsa_public_numbers_from_certificate(cert) == wxpay_crypto.rsa_public_numbers(
        _public_pem_from_private(TEST_PRIVATE))
    assert wxpay_crypto.rsa_verify_sha256_certificate(cert, message, signature)
    assert not wxpay_crypto.rsa_verify_sha256_certificate(cert, message + b"x", signature)
    cv2 = pytest.importorskip("cv2")
    numpy = pytest.importorskip("numpy")
    from app import qr_png

    for text in ("weixin://wxpay/bizpayurl?pr=abcDEF123", "https://example.com/pay?o=" + "x" * 120):
        url = qr_png.png_data_url(text, scale=6)
        img = cv2.imdecode(numpy.frombuffer(base64.b64decode(url.split(",", 1)[1]), numpy.uint8),
                           cv2.IMREAD_GRAYSCALE)
        decoded, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
        assert decoded == text
