"""微信支付 API v3 · Native 扫码支付（直连商户，不需要第三方 SDK）。

配置全部来自环境变量（与微信网站登录同一套做法）；只要有一项没配好
``configured()`` 就返回 False，门户不会展示在线购买入口：

  KUNAI_WXPAY_MCH_ID                    商户号
  KUNAI_WXPAY_APP_ID                    与商户号绑定的 AppID（公众号 / 小程序 / 移动应用）
  KUNAI_WXPAY_SERIAL_NO                 商户 API 证书序列号
  KUNAI_WXPAY_PRIVATE_KEY_PATH          商户 API 私钥 apiclient_key.pem 路径
  KUNAI_WXPAY_API_V3_KEY                APIv3 密钥（32 字节）
  KUNAI_WXPAY_PLATFORM_PUBLIC_KEY_PATH  微信支付公钥（或平台证书）PEM 路径，用于验签
  KUNAI_WXPAY_PLATFORM_SERIAL           微信支付公钥 ID（PUB_KEY_ID_...）或平台证书序列号
  KUNAI_WXPAY_NOTIFY_URL                回调地址（https），默认 KUNAI_PUBLIC_BASE_URL + 回调路径

微信内浏览器（JSAPI 支付）额外需要公众号的 AppID 与 AppSecret（用于 snsapi_base 静默授权拿 openid）：

  KUNAI_WXPAY_JSAPI_APP_ID              公众号 AppID（与商户号关联的那个）
  KUNAI_WXPAY_JSAPI_APP_SECRET          公众号 AppSecret
  KUNAI_WXPAY_JSAPI_REDIRECT_URI        网页授权回调地址（https），默认 KUNAI_PUBLIC_BASE_URL + /api/billing/wechat/oauth/callback
  KUNAI_WXPAY_JSAPI_VERIFY_DIR          MP_verify_*.txt 所在目录（公众号域名验证文件），默认 KUNAI_VAR_DIR/wxpay_verify

公众号后台需要把「网页授权域名」设为站点域名，并把微信给的 MP_verify_*.txt 放到上面的目录里。

下单金额一律用「分」的整数，签名与验签依赖 :mod:`wxpay_crypto`（纯标准库）。
"""
from __future__ import annotations

import base64
import json
import os
import re
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlencode

import requests

from . import wxpay_crypto

API_BASE = "https://api.mch.weixin.qq.com"
NOTIFY_PATH = "/api/billing/wechat/notify"
NATIVE_PATH = "/v3/pay/transactions/native"
JSAPI_PATH = "/v3/pay/transactions/jsapi"
REFUND_PATH = "/v3/refund/domestic/refunds"
OAUTH_AUTHORIZE = "https://open.weixin.qq.com/connect/oauth2/authorize"
OAUTH_TOKEN = "https://api.weixin.qq.com/sns/oauth2/access_token"
OAUTH_CALLBACK_PATH = "/api/billing/wechat/oauth/callback"
MAX_CLOCK_SKEW = 300


@dataclass(frozen=True)
class Config:
    mch_id: str
    app_id: str
    serial_no: str
    private_key: str
    api_v3_key: str
    platform_key: str
    platform_serial: str
    notify_url: str


def config() -> Config | None:
    env = os.getenv
    mch_id = env("KUNAI_WXPAY_MCH_ID", "").strip()
    app_id = env("KUNAI_WXPAY_APP_ID", "").strip()
    serial_no = env("KUNAI_WXPAY_SERIAL_NO", "").strip()
    key_path = env("KUNAI_WXPAY_PRIVATE_KEY_PATH", "").strip()
    api_v3_key = env("KUNAI_WXPAY_API_V3_KEY", "").strip()
    pub_path = env("KUNAI_WXPAY_PLATFORM_PUBLIC_KEY_PATH", "").strip()
    pub_serial = env("KUNAI_WXPAY_PLATFORM_SERIAL", "").strip()
    base = env("KUNAI_PUBLIC_BASE_URL", "").strip().rstrip("/")
    notify_url = env("KUNAI_WXPAY_NOTIFY_URL", "").strip() or (
        base + NOTIFY_PATH if base.startswith("https://") else "")
    if not all((mch_id, app_id, serial_no, key_path, api_v3_key, pub_path, pub_serial,
                notify_url)):
        return None
    if not notify_url.startswith("https://") or len(api_v3_key.encode("utf-8")) != 32:
        return None
    try:
        private_key = Path(key_path).read_text(encoding="utf-8")
        platform_key = Path(pub_path).read_text(encoding="utf-8")
    except OSError:
        return None
    return Config(mch_id, app_id, serial_no, private_key, api_v3_key,
                  platform_key, pub_serial, notify_url)


def configured() -> bool:
    return config() is not None


@dataclass(frozen=True)
class JsapiConfig:
    app_id: str
    secret: str = field(repr=False)
    redirect_uri: str


def jsapi_config() -> JsapiConfig | None:
    """公众号 JSAPI 支付配置。商户参数没配齐、或公众号 AppID/Secret/回调地址缺失时返回 None。"""
    if config() is None:
        return None
    env = os.getenv
    app_id = env("KUNAI_WXPAY_JSAPI_APP_ID", "").strip()
    secret = env("KUNAI_WXPAY_JSAPI_APP_SECRET", "").strip()
    base = env("KUNAI_PUBLIC_BASE_URL", "").strip().rstrip("/")
    redirect_uri = env("KUNAI_WXPAY_JSAPI_REDIRECT_URI", "").strip() or (
        base + OAUTH_CALLBACK_PATH if base.startswith("https://") else "")
    if not all((app_id, secret, redirect_uri)):
        return None
    if not redirect_uri.startswith("https://"):
        return None
    return JsapiConfig(app_id, secret, redirect_uri)


def jsapi_configured() -> bool:
    return jsapi_config() is not None


def jsapi_oauth_url(state: str, cfg: JsapiConfig | None = None) -> str:
    """公众号网页授权（snsapi_base 静默授权）地址：微信内打开后带 code 跳回 redirect_uri。"""
    cfg = cfg or jsapi_config()
    if not cfg:
        raise ValueError("微信支付 JSAPI 尚未配置")
    params = urlencode({
        "appid": cfg.app_id, "redirect_uri": cfg.redirect_uri, "response_type": "code",
        "scope": "snsapi_base", "state": state,
    })
    return f"{OAUTH_AUTHORIZE}?{params}#wechat_redirect"


def jsapi_openid(code: str, cfg: JsapiConfig | None = None) -> str:
    """用网页授权 code 换公众号 openid（JSAPI 下单的 payer.openid）。"""
    cfg = cfg or jsapi_config()
    if not cfg:
        raise ValueError("微信支付 JSAPI 尚未配置")
    if not code:
        raise ValueError("微信授权已取消")
    if len(code) > 512:
        raise ValueError("微信授权失败，请重试")
    try:
        response = requests.get(
            OAUTH_TOKEN,
            params={"appid": cfg.app_id, "secret": cfg.secret, "code": code,
                    "grant_type": "authorization_code"},
            timeout=(4, 8), allow_redirects=False,
        )
        data = response.json() if response.status_code == 200 else None
    except (requests.RequestException, ValueError) as exc:
        raise ValueError("微信授权失败，请稍后再试") from exc
    if not isinstance(data, dict) or data.get("errcode") or not data.get("openid"):
        raise ValueError("微信授权失败，请稍后再试")
    openid = data.get("openid")
    if not isinstance(openid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", openid):
        raise ValueError("微信授权失败，请稍后再试")
    return openid


def create_jsapi(order_no: str, description: str, amount_fen: int, openid: str,
                 cfg: Config | None = None, jsapi: JsapiConfig | None = None) -> str:
    """统一下单（JSAPI），返回微信预支付单号 prepay_id。appid 用公众号 AppID。"""
    cfg = cfg or config()
    jsapi = jsapi or jsapi_config()
    if not cfg or not jsapi:
        raise ValueError("微信支付 JSAPI 尚未配置")
    if int(amount_fen) <= 0:
        raise ValueError("支付金额必须大于 0")
    if not openid:
        raise ValueError("缺少微信支付用户标识，请重新授权")
    data = _request(cfg, "POST", JSAPI_PATH, {
        "appid": jsapi.app_id, "mchid": cfg.mch_id, "description": description[:127],
        "out_trade_no": order_no, "notify_url": cfg.notify_url,
        "amount": {"total": int(amount_fen), "currency": "CNY"},
        "payer": {"openid": openid},
    })
    prepay_id = data.get("prepay_id")
    if not isinstance(prepay_id, str) or not prepay_id:
        raise ValueError("微信支付未返回预支付单号")
    return prepay_id


def jsapi_pay_params(prepay_id: str, cfg: Config | None = None,
                     jsapi: JsapiConfig | None = None) -> dict:
    """前端 WeixinJSBridge.invoke('getBrandWCPayRequest', ...) 所需的支付参数（含 RSA 签名）。"""
    cfg = cfg or config()
    jsapi = jsapi or jsapi_config()
    if not cfg or not jsapi:
        raise ValueError("微信支付 JSAPI 尚未配置")
    if not prepay_id:
        raise ValueError("缺少预支付单号")
    timestamp = str(int(time.time()))
    nonce = secrets.token_hex(16)
    package = f"prepay_id={prepay_id}"
    message = f"{jsapi.app_id}\n{timestamp}\n{nonce}\n{package}\n".encode("utf-8")
    signature = wxpay_crypto.rsa_sign_sha256(cfg.private_key, message)
    return {"appId": jsapi.app_id, "timeStamp": timestamp, "nonceStr": nonce,
            "package": package, "signType": "RSA", "paySign": signature}


def _header(headers, name: str) -> str:
    if headers is None:
        return ""
    value = headers.get(name)
    if value is not None:
        return str(value)
    low = name.lower()
    for key, val in dict(headers).items():
        if str(key).lower() == low:
            return str(val)
    return ""


def _authorization(cfg: Config, method: str, path: str, body_text: str) -> str:
    timestamp = str(int(time.time()))
    nonce = secrets.token_hex(16)
    message = f"{method}\n{path}\n{timestamp}\n{nonce}\n{body_text}\n".encode("utf-8")
    signature = wxpay_crypto.rsa_sign_sha256(cfg.private_key, message)
    return (f'WECHATPAY2-SHA256-RSA2048 mchid="{cfg.mch_id}",nonce_str="{nonce}",'
            f'signature="{signature}",timestamp="{timestamp}",serial_no="{cfg.serial_no}"')


def _platform_key_for(cfg: Config, serial: str) -> str | bytes | None:
    """按应答头 Wechatpay-Serial 选验签公钥：PUB_KEY_ID_* 用配置的微信支付公钥，
    40 位十六进制（平台证书序列号）用 /v3/certificates 拉取并解密的平台证书公钥。"""
    serial = (serial or "").strip().upper()
    if serial == cfg.platform_serial.upper():
        return cfg.platform_key
    cert = _platform_certificate(cfg, serial)
    return cert


_cert_cache: dict[str, tuple[float, dict[str, str]]] = {}
CERT_TTL = 12 * 3600


def _platform_certificates(cfg: Config) -> dict[str, str]:
    """下载平台证书（APIv3 密钥解密），返回 {序列号大写: 证书 PEM}，内存缓存。"""
    now = time.time()
    cached = _cert_cache.get(cfg.mch_id)
    if cached and cached[0] > now:
        return cached[1]
    path = "/v3/certificates"
    headers = {
        "Authorization": _authorization(cfg, "GET", path, ""),
        "Accept": "application/json",
        "User-Agent": "kunai-webapp/1.0",
    }
    try:
        response = requests.request("GET", API_BASE + path, headers=headers, timeout=(4, 8))
    except requests.RequestException:
        return {}
    if response.status_code != 200:
        return {}
    try:
        items = response.json().get("data") or []
    except ValueError:
        return {}
    out: dict[str, str] = {}
    for item in items:
        enc = (item or {}).get("encrypt_certificate") or {}
        try:
            plain = wxpay_crypto.aes_gcm_decrypt(
                cfg.api_v3_key.encode("utf-8"), str(enc["nonce"]).encode("utf-8"),
                base64.b64decode(enc["ciphertext"]),
                str(enc.get("associated_data") or "").encode("utf-8"))
            out[str(item["serial_no"]).upper()] = plain.decode("utf-8")
        except (KeyError, ValueError, UnicodeDecodeError):
            continue
    if out:
        _cert_cache[cfg.mch_id] = (now + CERT_TTL, out)
    return out


def _platform_certificate(cfg: Config, serial: str) -> str | None:
    certs = _platform_certificates(cfg)
    if serial not in certs:
        _cert_cache.pop(cfg.mch_id, None)
        certs = _platform_certificates(cfg)
    return certs.get(serial)


def _verify(cfg: Config, headers, body: bytes) -> bool:
    timestamp = _header(headers, "Wechatpay-Timestamp")
    nonce = _header(headers, "Wechatpay-Nonce")
    signature = _header(headers, "Wechatpay-Signature")
    serial = _header(headers, "Wechatpay-Serial")
    try:
        if abs(time.time() - int(timestamp)) > MAX_CLOCK_SKEW:
            return False
    except ValueError:
        return False
    if not nonce or not signature:
        return False
    message = f"{timestamp}\n{nonce}\n".encode("utf-8") + body + b"\n"
    key = _platform_key_for(cfg, serial)
    if not key:
        return False
    if "BEGIN CERTIFICATE" in key:
        return wxpay_crypto.rsa_verify_sha256_certificate(key, message, signature)
    return wxpay_crypto.rsa_verify_sha256(key, message, signature)


def _request(cfg: Config, method: str, path: str, payload: dict | None = None) -> dict:
    body_text = "" if payload is None else json.dumps(
        payload, ensure_ascii=False, separators=(",", ":"))
    headers = {
        "Authorization": _authorization(cfg, method, path, body_text),
        "Accept": "application/json",
        "User-Agent": "kunai-webapp/1.0",
    }
    if payload is not None:
        headers["Content-Type"] = "application/json"
    try:
        response = requests.request(
            method, API_BASE + path, data=body_text.encode("utf-8") if payload is not None else None,
            headers=headers, timeout=(4, 8))
    except requests.RequestException as exc:
        raise ValueError("微信支付服务连接失败，请稍后再试") from exc
    raw = response.content or b""
    signature = _header(response.headers, "Wechatpay-Signature")
    if signature and not _verify(cfg, response.headers, raw):
        raise ValueError("微信支付应答验签失败")
    try:
        data = json.loads(raw.decode("utf-8")) if raw else {}
    except (ValueError, UnicodeDecodeError):
        data = {}
    if response.status_code != 200:
        message = data.get("message") if isinstance(data, dict) else ""
        raise ValueError(f"微信支付请求失败：{message or response.status_code}")
    if not isinstance(data, dict):
        raise ValueError("微信支付返回格式异常")
    return data


def create_native(order_no: str, description: str, amount_fen: int,
                  cfg: Config | None = None) -> str:
    """统一下单（Native），返回微信生成的 code_url（形如 weixin://wxpay/bizpayurl?pr=...）。"""
    cfg = cfg or config()
    if not cfg:
        raise ValueError("微信支付尚未配置")
    if int(amount_fen) <= 0:
        raise ValueError("支付金额必须大于 0")
    data = _request(cfg, "POST", NATIVE_PATH, {
        "appid": cfg.app_id, "mchid": cfg.mch_id, "description": description[:127],
        "out_trade_no": order_no, "notify_url": cfg.notify_url,
        "amount": {"total": int(amount_fen), "currency": "CNY"},
    })
    code_url = data.get("code_url")
    if not isinstance(code_url, str) or not code_url.startswith("weixin://"):
        raise ValueError("微信支付未返回付款二维码")
    return code_url


def query_order(order_no: str, cfg: Config | None = None) -> dict:
    """按商户订单号查单。用于回调延迟时前端轮询兜底核销。"""
    cfg = cfg or config()
    if not cfg:
        raise ValueError("微信支付尚未配置")
    path = f"/v3/pay/transactions/out-trade-no/{order_no}?mchid={cfg.mch_id}"
    return _request(cfg, "GET", path)


def refund(order_no: str, refund_no: str, total_fen: int, refund_fen: int,
           reason: str = "", cfg: Config | None = None) -> dict:
    """申请退款（原路退回）。同一 out_refund_no 重复请求幂等，不会重复退钱。"""
    cfg = cfg or config()
    if not cfg:
        raise ValueError("微信支付尚未配置")
    if int(refund_fen) <= 0 or int(refund_fen) > int(total_fen):
        raise ValueError("退款金额必须大于 0 且不超过订单金额")
    payload = {
        "out_trade_no": order_no, "out_refund_no": refund_no,
        "amount": {"refund": int(refund_fen), "total": int(total_fen), "currency": "CNY"},
    }
    text = (reason or "").strip()
    if text:
        payload["reason"] = text[:80]
    return _request(cfg, "POST", REFUND_PATH, payload)


def query_refund(refund_no: str, cfg: Config | None = None) -> dict:
    """按商户退款单号查询退款进度。"""
    cfg = cfg or config()
    if not cfg:
        raise ValueError("微信支付尚未配置")
    return _request(cfg, "GET", f"{REFUND_PATH}/{refund_no}")


def parse_notify(headers, raw_body: bytes, cfg: Config | None = None) -> dict:
    """验签并解密支付结果回调，返回已校验的交易字段。"""
    cfg = cfg or config()
    if not cfg:
        raise ValueError("微信支付尚未配置")
    if not _verify(cfg, headers, raw_body):
        raise ValueError("回调验签失败")
    try:
        event = json.loads(raw_body.decode("utf-8"))
        resource = event["resource"]
    except (ValueError, KeyError, TypeError, UnicodeDecodeError) as exc:
        raise ValueError("回调报文格式异常") from exc
    if resource.get("algorithm") != "AEAD_AES_256_GCM":
        raise ValueError("回调加密算法不支持")
    try:
        plain = wxpay_crypto.aes_gcm_decrypt(
            cfg.api_v3_key.encode("utf-8"), str(resource["nonce"]).encode("utf-8"),
            base64.b64decode(resource["ciphertext"]),
            str(resource.get("associated_data") or "").encode("utf-8"))
        tx = json.loads(plain.decode("utf-8"))
    except (KeyError, ValueError, UnicodeDecodeError) as exc:
        raise ValueError("回调解密失败") from exc
    allowed_apps = {cfg.app_id}
    jsapi = jsapi_config()
    if jsapi:
        allowed_apps.add(jsapi.app_id)
    if tx.get("mchid") != cfg.mch_id or tx.get("appid") not in allowed_apps:
        raise ValueError("回调商户信息不匹配")
    if tx.get("trade_state") != "SUCCESS":
        raise ValueError("交易尚未成功")
    return {"out_trade_no": str(tx.get("out_trade_no") or ""),
            "transaction_id": str(tx.get("transaction_id") or ""),
            "total_fen": int((tx.get("amount") or {}).get("total") or 0),
            "trade_state": "SUCCESS"}
