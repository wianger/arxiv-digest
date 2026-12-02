"""推送渠道：Telegram / 邮件 / 飞书 / 企业微信 / 钉钉等"""
from __future__ import annotations

import json
import os
import smtplib
import time
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr

from .core import DELIVERY_RETRIES, fatal, http_get, http_post_json, local_date, log
from .feedback import save_tg_messages
from .render import join_with_limit, md_to_html, md_to_plain


def notify_telegram(cfg: dict, text: str) -> None:
    """给用户发一条运维告警（抓取失败等），失败不影响主流程。"""
    tg = (cfg.get("delivery") or {}).get("telegram") or {}
    token, chat_id = tg.get("bot_token"), tg.get("chat_id")
    if not (token and chat_id):
        return
    try:
        http_post_json(f"https://api.telegram.org/bot{token}/sendMessage",
                       {"chat_id": chat_id, "text": text}, timeout=20)
    except Exception:  # noqa: BLE001
        return
    # 告诉 workflow 的兜底告警步骤：脚本已经发过具体告警，不必再发一条笼统的
    env_file = os.environ.get("GITHUB_ENV")
    if env_file:
        try:
            with open(env_file, "a", encoding="utf-8") as f:
                f.write("ALERT_SENT=1\n")
        except OSError:
            pass


def _need(conf: dict, *keys: str) -> None:
    missing = [k for k in keys if not conf.get(k)]
    if missing:
        raise ValueError(f"缺少配置项：{', '.join(missing)}")


def truncate_bytes(text: str, limit: int) -> str:
    raw = text.encode("utf-8")
    if len(raw) <= limit:
        return text
    return raw[: limit - 30].decode("utf-8", errors="ignore") + "\n…（内容过长已截断）"


def send_feishu(conf: dict, subject: str, md: str) -> tuple[bool, str]:
    _need(conf, "webhook")
    body = f"**{subject}**\n\n{md_to_plain(md)}"
    http_post_json(conf["webhook"], {"msg_type": "text", "content": {"text": truncate_bytes(body, 28000)}})
    return True, "ok"


def send_wecom(conf: dict, subject: str, md: str) -> tuple[bool, str]:
    _need(conf, "webhook")
    content = truncate_bytes(f"## {subject}\n\n{md}", 3900)
    resp = json.loads(http_post_json(conf["webhook"], {"msgtype": "markdown", "markdown": {"content": content}}))
    if resp.get("errcode", 0) != 0:
        raise RuntimeError(f"企业微信返回错误：{resp}")
    return True, "ok"


def send_dingtalk(conf: dict, subject: str, md: str) -> tuple[bool, str]:
    _need(conf, "webhook")
    url = conf["webhook"]
    content = truncate_bytes(f"### {subject}\n\n{md}", 18000)
    resp = json.loads(http_post_json(url, {"msgtype": "markdown",
                                           "markdown": {"title": subject, "text": content}}))
    if resp.get("errcode", 0) != 0:
        raise RuntimeError(f"钉钉返回错误：{resp}")
    return True, "ok"


def send_telegram(conf: dict, subject: str, text: str | list,
                  paper_meta: list[dict | None] | None = None) -> tuple[bool, str, list[dict]]:
    _need(conf, "bot_token", "chat_id")
    api = f"https://api.telegram.org/bot{conf['bot_token']}"
    messages = text if isinstance(text, list) else [text]
    paper_meta = paper_meta or []
    today = local_date().isoformat()
    sent: list[dict] = []
    for idx, item in enumerate(messages):
        if isinstance(item, dict):
            body_text = str(item.get("text") or "")
            photo = item.get("photo")
        else:
            body_text, photo = str(item), None
        body = join_with_limit(body_text.splitlines(), 3900)
        mid = None
        if photo:
            try:
                resp = json.loads(http_post_json(
                    f"{api}/sendPhoto",
                    {"chat_id": conf["chat_id"], "photo": str(photo),
                     "caption": body[:1000], "parse_mode": "HTML"}, timeout=60))
                if resp.get("ok"):
                    mid = (resp.get("result") or {}).get("message_id")
                else:
                    log(f"    ! sendPhoto 返回错误，回退纯文本：{resp.get('description')}")
            except Exception as e:  # noqa: BLE001
                log(f"    ! sendPhoto 失败（回退纯文本）：{e}")
                mid = None  # 图片发送失败则退回纯文本
        if mid is None:
            resp = json.loads(http_post_json(
                f"{api}/sendMessage",
                {"chat_id": conf["chat_id"], "text": body, "parse_mode": "HTML",
                 "disable_web_page_preview": True}, timeout=30))
            if not resp.get("ok"):
                raise RuntimeError(f"Telegram 返回错误：{resp}")
            mid = (resp.get("result") or {}).get("message_id")
        meta = paper_meta[idx] if idx < len(paper_meta) else None
        if mid is not None:
            sent.append({"message_id": mid, "date": today,
                         "paper_id": (meta or {}).get("id"),
                         "title": (meta or {}).get("title"),
                         "topic": (meta or {}).get("topic"),
                         "tags": (meta or {}).get("tags") or []})
        time.sleep(1.0)
    return True, f"{len(messages)} 条消息", sent


def send_smtp(conf: dict, subject: str, md: str,
              html_body: str | None = None,
              inline_images: list[dict] | None = None) -> tuple[bool, str]:
    _need(conf, "host", "username", "password")
    host = conf["host"]
    port = int(conf.get("port", 465))
    user = conf["username"]
    sender = conf.get("from") or user
    recipients = conf.get("to") or [user]
    if isinstance(recipients, str):
        recipients = [recipients]

    inline_images = inline_images or []
    if inline_images:
        msg: MIMEMultipart = MIMEMultipart("related")
        alternative = MIMEMultipart("alternative")
        alternative.attach(MIMEText(md_to_plain(md), "plain", "utf-8"))
        alternative.attach(MIMEText(html_body or md_to_html(md), "html", "utf-8"))
        msg.attach(alternative)
        for image in inline_images:
            subtype = image["ctype"].split("/")[-1]
            part = MIMEImage(image["data"], _subtype=subtype)
            part.add_header("Content-ID", f"<{image['cid']}>")
            part.add_header("Content-Disposition", "inline",
                            filename=f"{str(image['cid']).split('@')[0]}.png")
            msg.attach(part)
    else:
        msg = MIMEMultipart("alternative")
        msg.attach(MIMEText(md_to_plain(md), "plain", "utf-8"))
        msg.attach(MIMEText(html_body or md_to_html(md), "html", "utf-8"))
    msg["Subject"] = f"{conf.get('subject_prefix', '')}{subject}"
    msg["From"] = formataddr(("arXiv digest", sender))
    msg["To"] = ", ".join(recipients)

    if conf.get("ssl", True):
        with smtplib.SMTP_SSL(host, port, timeout=30) as srv:
            srv.login(user, conf["password"])
            srv.sendmail(sender, recipients, msg.as_string())
    else:
        with smtplib.SMTP(host, port, timeout=30) as srv:
            srv.starttls()
            srv.login(user, conf["password"])
            srv.sendmail(sender, recipients, msg.as_string())
    return True, "ok"


def send_pushplus(conf: dict, subject: str, md: str) -> tuple[bool, str]:
    _need(conf, "token")
    resp = json.loads(http_post_json("https://www.pushplus.plus/send", {
        "token": conf["token"], "title": subject, "content": md, "template": "markdown"}))
    if resp.get("code") != 200:
        raise RuntimeError(f"PushPlus 返回错误：{resp}")
    return True, "ok"


def send_serverchan(conf: dict, subject: str, md: str) -> tuple[bool, str]:
    _need(conf, "sendkey")
    resp = json.loads(http_post_json(f"https://sctapi.ftqq.com/{conf['sendkey']}.send",
                                     {"title": subject, "desp": md}))
    if resp.get("code") != 0:
        raise RuntimeError(f"Server 酱返回错误：{resp}")
    return True, "ok"


CHANNELS = {
    "feishu": send_feishu,
    "wecom": send_wecom,
    "dingtalk": send_dingtalk,
    "telegram": send_telegram,
    "smtp": send_smtp,
    "pushplus": send_pushplus,
    "serverchan": send_serverchan,
}


def print_chat_ids(cfg: dict) -> None:
    """从 getUpdates 里找出给 bot 发过消息的 chat_id，方便首次配置。"""
    conf = (cfg.get("delivery") or {}).get("telegram") or {}
    token = conf.get("bot_token")
    if not token:
        fatal("未配置 TELEGRAM_BOT_TOKEN（.env 或环境变量）")
    try:
        raw = http_get(f"https://api.telegram.org/bot{token}/getUpdates", retries=2)
        data = json.loads(raw.decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        fatal(f"调用 Telegram getUpdates 失败：{e}")
    if not data.get("ok"):
        fatal(f"Telegram 返回错误：{data}")
    chats: dict[int, str] = {}
    for upd in data.get("result") or []:
        msg = upd.get("message") or upd.get("channel_post") or upd.get("edited_message") or {}
        chat = msg.get("chat") or {}
        if chat.get("id"):
            desc = (chat.get("username") or chat.get("title")
                    or chat.get("first_name") or chat.get("type") or "")
            chats[chat["id"]] = f"{chat.get('type')} · {desc}"
    if not chats:
        log("没有收到任何消息。请先在 Telegram 里给 bot 发一条消息（点「开始 / Start」），然后再运行一次：")
        log("  python daily.py --get-chat-id")
        return
    for cid, desc in chats.items():
        log(f"chat_id = {cid}   （{desc}）")
        log(f"  → 写进 .env：TELEGRAM_CHAT_ID={cid}")


def _with_retry(fn, label: str, attempts: int = DELIVERY_RETRIES, backoff: float = 10.0):
    """对幂等的发送动作（整封邮件）做有限次重试；最后一次的异常原样抛出。"""
    for i in range(attempts):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            if i + 1 >= attempts:
                raise
            log(f"  ! {label} 发送失败（{i + 1}/{attempts}）：{e}，{backoff * (i + 1):.0f}s 后重试")
            time.sleep(backoff * (i + 1))


def deliver(cfg: dict, subject: str, md: str, md_tg: str | list[str] | None = None,
            html_body: str | None = None,
            tg_paper_meta: list[dict | None] | None = None,
            inline_images: list[dict] | None = None) -> bool:
    delivery = cfg.get("delivery") or {}
    channels = delivery.get("channels") or []
    if not channels:
        log("  ! delivery.channels 为空，未推送")
        return False
    ok_any = False
    for name in channels:
        fn = CHANNELS.get(name)
        if fn is None:
            log(f"  ! 未知渠道 {name}（可选：{', '.join(CHANNELS)}）")
            continue
        try:
            if name == "smtp":
                ok, detail = _with_retry(
                    lambda: send_smtp(delivery.get("smtp") or {}, subject, md,
                                      html_body=html_body,
                                      inline_images=inline_images),
                    label="smtp")
            elif name == "telegram":
                ok, detail, sent = send_telegram(delivery.get("telegram") or {}, subject,
                                                 md_tg if md_tg else md,
                                                 paper_meta=tg_paper_meta)
                if sent:
                    save_tg_messages(cfg, sent)
            else:
                # 其他渠道发完整日报
                ok, detail = fn(delivery.get(name) or {}, subject, md)
            log(f"  ✓ 已推送到 {name}（{detail}）")
            ok_any = ok_any or ok
        except Exception as e:  # noqa: BLE001
            log(f"  ✗ 推送到 {name} 失败：{e}")
    if not ok_any:
        log("  ! 所有推送渠道均失败")
    return ok_any
