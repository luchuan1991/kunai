"""在线购买：会员卡 / 积分充值 → 微信支付（桌面 Native 扫码 / 微信内 JSAPI）→ 回调或查单核销 → 自动发放权益。

订单记在 ``orders`` 表（plan_code = ``card_month`` / ``points`` 等，status 初始 pending），
``wechat_payments`` 表保存微信返回的 code_url 与交易号。金额永远以后端为准：
银行卡价来自 ``membership.CARDS``，积分按 ``membership.points_quote`` 计算。

JSAPI（微信内浏览器）：先走公众号 snsapi_base 静默授权拿 openid 并存到
``wechat_jsapi_openids``，下单时把 openid 作为 payer 传给微信，返回前端
``WeixinJSBridge`` 调起支付所需的签名参数。

核销是幂等的：微信回调会重试、前端轮询也会兜底查单，同一订单只会发放一次权益。
"""
from __future__ import annotations

import re
import secrets
import time
from urllib.parse import quote

from . import accounts, billing, membership, qr_png, rewards, wxpay

MAX_POINTS_YUAN = 30000
OAUTH_TTL = 600


class OAuthRequired(ValueError):
    """微信内首次支付需要先做网页授权（拿 openid）；``oauth_url`` 是授权入口。"""

    def __init__(self, message: str, oauth_url: str):
        super().__init__(message)
        self.oauth_url = oauth_url


class OAuthError(ValueError):
    """网页授权回调失败，带着应跳回的站内路径。"""

    def __init__(self, message: str, next_path: str = "/"):
        super().__init__(message)
        self.next_path = next_path


def _safe_next(next_path: str) -> str:
    """只允许站内相对路径，防止开放重定向。"""
    nxt = (next_path or "/").strip()
    if (not nxt.startswith("/") or nxt.startswith("//") or "\\" in nxt
            or any(c in nxt for c in "\r\n")):
        return "/"
    return nxt[:300]


def saved_openid(user_id: int) -> str:
    """该用户在当前公众号 AppID 下的 openid（没有则空串）。"""
    jcfg = wxpay.jsapi_config()
    if not jcfg:
        return ""
    with accounts._conn() as conn:  # noqa: SLF001
        row = conn.execute(
            "SELECT openid FROM wechat_jsapi_openids WHERE user_id=? AND app_id=?",
            (int(user_id), jcfg.app_id)).fetchone()
    return str(row["openid"]) if row else ""


def oauth_start(user_id: int, next_path: str = "/") -> str:
    """生成一次性 state 并返回公众号网页授权地址。"""
    jcfg = wxpay.jsapi_config()
    if not jcfg:
        raise ValueError("微信支付 JSAPI 尚未配置")
    state = secrets.token_hex(16)
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("DELETE FROM wechat_oauth_states WHERE expires_at <= ?", (now,))
        conn.execute(
            "INSERT INTO wechat_oauth_states(state,user_id,next_path,expires_at) VALUES(?,?,?,?)",
            (state, int(user_id), _safe_next(next_path), now + OAUTH_TTL))
        conn.commit()
    return wxpay.jsapi_oauth_url(state, jcfg)


def oauth_finish(state: str, code: str) -> str:
    """网页授权回调：原子消费 state → code 换 openid 并保存 → 返回跳回的站内路径。"""
    if not state or not re.fullmatch(r"[0-9a-f]{32}", state):
        raise OAuthError("授权已过期，请重试", "/")
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT user_id,next_path FROM wechat_oauth_states"
                           " WHERE state=? AND expires_at>?", (state, now)).fetchone()
        if row:
            conn.execute("DELETE FROM wechat_oauth_states WHERE state=?", (state,))
        conn.commit()
    if not row:
        raise OAuthError("授权已过期，请重试", "/")
    next_path = _safe_next(row["next_path"])
    jcfg = wxpay.jsapi_config()
    if not jcfg:
        raise OAuthError("微信支付 JSAPI 尚未配置", next_path)
    try:
        openid = wxpay.jsapi_openid(code, jcfg)
    except ValueError as exc:
        raise OAuthError(str(exc), next_path) from exc
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute(
            "INSERT INTO wechat_jsapi_openids(user_id,app_id,openid,created_at,updated_at)"
            " VALUES(?,?,?,?,?) ON CONFLICT(user_id,app_id) DO UPDATE SET"
            " openid=excluded.openid, updated_at=excluded.updated_at",
            (int(row["user_id"]), jcfg.app_id, openid, now, now))
        conn.commit()
    return next_path


def options() -> dict:
    """购买页价目与 GPU 说明。仅在调用平台资源被拦截（402）或用户主动点购买时展示。"""
    from . import compute_service, compute_jobs

    unit = float(compute_jobs.GPU_UNIT_YUAN)
    gpu_cards = [{
        "name": c["name"], "vram": c["vram"], "price": c["price"],
        "allowed": 0 < c["price"] <= unit,
        "hours_per_unit": round(unit / c["price"], 2) if c["price"] else 0,
    } for c in compute_service._CARDS]
    return {"cards": membership.cards_public(), "points": membership.points_pricing(),
            "admin_wechat": membership.ADMIN_WECHAT, "wechat_pay": wxpay.configured(),
            "jsapi": wxpay.jsapi_configured(),
            "gpu_unit_yuan": unit, "gpu_cards": gpu_cards}


def _new_order_no() -> str:
    return "K" + time.strftime("%Y%m%d%H%M%S") + secrets.token_hex(2).upper()


def _pending_order(user_id: int, plan_code: str, cycle: str, months: int,
                   unit_price: float, amount: float) -> str:
    order_no = _new_order_no()
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute(
            "INSERT INTO orders(order_no,user_id,plan_code,cycle,months,unit_price,list_total,"
            "amount,channel,status,created_at) VALUES(?,?,?,?,?,?,?,?,?,'pending',?)",
            (order_no, user_id, plan_code, cycle, months, unit_price, amount, amount,
             "wechat", time.time()))
        conn.commit()
    return order_no


def create_order(user_id: int, item: str, yuan: float | None = None,
                 channel: str = "native", next_path: str = "/") -> dict:
    """创建待支付订单并向微信下单。

    channel="native"：返回可扫描的二维码（code_url / qr）。
    channel="jsapi"：微信内浏览器用，返回 WeixinJSBridge 调起支付所需的 pay_params；
    还没有 openid 时抛 :class:`OAuthRequired`，由前端先跳公众号网页授权。
    """
    if not wxpay.configured():
        raise ValueError("微信支付尚未开通，请联系管理员")
    mode = "jsapi" if channel == "jsapi" else "native"
    openid = ""
    if mode == "jsapi":
        if not wxpay.jsapi_configured():
            raise ValueError("微信内支付尚未开通，请使用微信扫码支付")
        openid = saved_openid(user_id)
        if not openid:
            raise OAuthRequired(
                "首次在微信内支付需要先授权微信支付标识",
                "/api/billing/wechat/oauth/start?next=" + quote(_safe_next(next_path), safe=""))
    if item.startswith("card:"):
        card = item.split(":", 1)[1]
        if card not in membership.CARDS:
            raise ValueError("未知会员卡种")
        c = membership.CARDS[card]
        amount = float(c["price"])
        description = f"Kunai科研平台-{c['name']}"
        plan_code, cycle, months = f"card_{card}", card, c["periods"]
        unit_price = round(amount / c["periods"], 2)
    elif item == "points":
        try:
            amount = round(float(yuan), 2)
        except (TypeError, ValueError) as exc:
            raise ValueError("请填写积分充值金额") from exc
        if not 1 <= amount <= MAX_POINTS_YUAN:
            raise ValueError(f"积分充值金额需在 1 到 {MAX_POINTS_YUAN} 元之间")
        description = "Kunai科研平台-积分充值"
        plan_code, cycle, months, unit_price = "points", "points", 0, amount
    else:
        raise ValueError("未知购买项目")
    order_no = _pending_order(user_id, plan_code, cycle, months, unit_price, amount)
    try:
        if mode == "jsapi":
            prepay_id = wxpay.create_jsapi(order_no, description, round(amount * 100), openid)
            code_url = ""
        else:
            code_url = wxpay.create_native(order_no, description, round(amount * 100))
    except Exception:
        with accounts._conn() as conn:  # noqa: SLF001
            conn.execute("UPDATE orders SET status='cancelled' WHERE order_no=?", (order_no,))
            conn.commit()
        raise
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("INSERT OR REPLACE INTO wechat_payments(order_no,code_url,created_at)"
                     " VALUES(?,?,?)", (order_no, code_url, time.time()))
        conn.commit()
    out = {"order_no": order_no, "amount": amount, "status": "pending", "item": item,
           "mode": mode}
    if mode == "jsapi":
        out["pay_params"] = wxpay.jsapi_pay_params(prepay_id)
    else:
        out["code_url"] = code_url
        out["qr"] = qr_png.png_data_url(code_url)
    return out


def fulfill(order_no: str, transaction_id: str, total_fen: int) -> dict:
    """核销已支付订单并发放权益。重复调用（回调重试、轮询查单）不会重复发放。"""
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM orders WHERE order_no=?", (order_no,)).fetchone()
        if not row:
            raise ValueError("订单不存在")
        if row["status"] == "paid":
            return {"ok": True, "already": True, "order_no": order_no}
        if row["status"] != "pending":
            raise ValueError("订单状态不可支付")
        amount = float(row["amount"])
        if int(total_fen) != round(amount * 100):
            raise ValueError("支付金额与订单不一致")
        now = time.time()
        if not conn.execute(
                "UPDATE orders SET status='paid',paid_at=?,channel='wechat'"
                " WHERE id=? AND status='pending'", (now, row["id"])).rowcount:
            raise ValueError("订单状态已变更")
        conn.execute(
            "INSERT INTO wechat_payments(order_no,transaction_id,notified_at) VALUES(?,?,?)"
            " ON CONFLICT(order_no) DO UPDATE SET transaction_id=excluded.transaction_id,"
            " notified_at=excluded.notified_at", (order_no, transaction_id or "", now))
        uid, code = int(row["user_id"]), row["plan_code"]
        order_id = int(row["id"])
        if amount > 0:
            rewards.first_payment(conn, uid, order_no)
        if code.startswith("card_"):
            card = code[len("card_"):]
            if card not in membership.CARDS:
                raise ValueError("订单卡种无效")
            c = membership.CARDS[card]
            start = max(now, membership._card_until(conn, uid, now))  # noqa: SLF001
            membership.grant_card(conn, uid, card, amount, start, order_no, 0, "")
            conn.commit()
            membership.sync_plan(uid)
            membership._notify(  # noqa: SLF001
                uid, "会员已开通",
                f"{c['name']}已开通，有效期至 "
                f"{time.strftime('%Y-%m-%d', time.localtime(start + c['days'] * membership.DAY))}。")
            return {"ok": True, "order_no": order_no, "card": card, "plan": membership.sync_plan(uid)}
        if code == "points":
            quote = membership.points_quote(amount)
            bal = accounts.change_points(
                conn, uid, quote["points"], "recharge",
                f"微信支付充值 ¥{amount:g} 到账 {quote['points']} 积分（订单 {order_no}）",
                f"order:{order_no}")
            conn.commit()
            membership._notify(  # noqa: SLF001
                uid, "积分已到账",
                f"微信支付成功，已到账 {quote['points']} 积分，当前积分 {bal}。")
            return {"ok": True, "order_no": order_no, "points": quote["points"], "balance": bal}
        conn.commit()
    # 兼容旧的美元订阅套餐（accounts.PLANS 目前为空）
    return billing.pay(order_id, "wechat", 0)


def handle_notify(headers, raw_body: bytes) -> dict:
    tx = wxpay.parse_notify(headers, raw_body)
    # 本机版（localhost）与服务器共用同一个商户回调地址：本库没有这笔订单说明是其它实例的单，
    # 确认收到即可（200），本实例不发放任何权益；本机版靠轮询微信查单自行核销。
    with accounts._conn() as conn:  # noqa: SLF001
        known = conn.execute("SELECT 1 FROM orders WHERE order_no=?",
                             (tx["out_trade_no"],)).fetchone()
    if not known:
        return {"ok": True, "ignored": True, "order_no": tx["out_trade_no"]}
    return fulfill(tx["out_trade_no"], tx["transaction_id"], tx["total_fen"])


def _refund_no(order_no: str) -> str:
    """商户退款单号：同一订单固定一个，重复退款请求被微信按幂等处理。"""
    return ("R" + order_no)[:64]


def refund_order(order_id: int, admin_id: int = 0, reason: str = "", revoke: bool = True) -> dict:
    """后台退款：微信支付的订单先调微信原路退回，成功（或已受理）后再标记退款并回收权益。

    线下/管理员核销的订单没有微信交易记录，保持原来的离线退款行为。
    微信退款失败时订单保持已支付状态，不做任何权益回收，方便管理员排查后重试。
    """
    with accounts._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if not row:
            raise ValueError("订单不存在")
        if row["status"] == "refunded":
            raise ValueError("该订单已退款")
        if row["status"] != "paid":
            raise ValueError(f"只有已支付的订单能退款（当前状态：{row['status']}）")
        order_no, amount, channel = row["order_no"], float(row["amount"]), row["channel"]
        pay = conn.execute("SELECT transaction_id FROM wechat_payments WHERE order_no=?",
                           (order_no,)).fetchone()
    wechat_refund = None
    if channel == "wechat" and pay is not None and amount > 0:
        if not wxpay.configured():
            raise ValueError("微信支付未配置，无法原路退款")
        fen = round(amount * 100)
        try:
            result = wxpay.refund(order_no, _refund_no(order_no), fen, fen, reason)
        except ValueError as exc:
            raise ValueError(f"微信退款失败：{exc}") from exc
        status = str(result.get("status") or "").upper()
        if status not in ("SUCCESS", "PROCESSING"):
            raise ValueError(f"微信退款未成功（状态 {status or '未知'}），订单保持已支付")
        now = time.time()
        with accounts._conn() as conn:  # noqa: SLF001
            conn.execute(
                "INSERT INTO wechat_refunds(order_no,refund_no,refund_id,status,amount,reason,"
                "admin_id,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)"
                " ON CONFLICT(order_no) DO UPDATE SET refund_id=excluded.refund_id,"
                " status=excluded.status, updated_at=excluded.updated_at",
                (order_no, _refund_no(order_no), str(result.get("refund_id") or ""), status,
                 amount, (reason or "")[:200], int(admin_id), now, now))
            conn.commit()
        wechat_refund = {"refund_no": _refund_no(order_no),
                         "refund_id": str(result.get("refund_id") or ""), "status": status}
    result = billing.refund(order_id, admin_id, reason, revoke)
    if wechat_refund:
        result["wechat_refund"] = wechat_refund
    return result


def order_status(user_id: int, order_no: str) -> dict:
    """前端轮询用：本地仍待支付时向微信查单兜底（回调延迟或未送达也能核销）。"""
    with accounts._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT * FROM orders WHERE order_no=? AND user_id=?",
                           (order_no, int(user_id))).fetchone()
        if not row:
            raise ValueError("订单不存在")
        status, amount, plan_code = row["status"], float(row["amount"]), row["plan_code"]
    if status == "pending" and wxpay.configured():
        try:
            tx = wxpay.query_order(order_no)
        except ValueError:
            tx = None
        total = int((tx or {}).get("amount", {}).get("total") or 0) if isinstance(tx, dict) else 0
        if (tx and tx.get("trade_state") == "SUCCESS" and total == round(amount * 100)):
            fulfill(order_no, str(tx.get("transaction_id") or ""), total)
            status = "paid"
    out = {"order_no": order_no, "status": status, "amount": amount, "plan_code": plan_code,
           "item": ("points" if plan_code == "points"
                    else "card:" + plan_code[len("card_"):] if plan_code.startswith("card_") else plan_code)}
    if status == "paid":
        out["balance"] = membership.balance(int(user_id))
        if plan_code == "points":
            out["points"] = membership.points_quote(amount)["points"]
    return out
