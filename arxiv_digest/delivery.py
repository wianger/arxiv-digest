"""推送渠道：Telegram / 邮件"""
from __future__ import annotations

import html
import json
import os
import re
import smtplib
import time
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr

from .core import DELIVERY_RETRIES, fatal, http_get, http_post_json, log
from .render import join_with_limit, md_to_html, md_to_plain


def notify_telegram(cfg: dict, text: str, is_failure: bool = True) -> None:
    """给用户发一条运维告警（抓取失败等），失败不影响主流程。is_failure=False：只是提醒，运行没有失败。"""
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
    if env_file and is_failure:
        try:
            with open(env_file, "a", encoding="utf-8") as f:
                f.write("ALERT_SENT=1\n")
        except OSError:
            pass


def _need(conf: dict, *keys: str) -> None:
    missing = [k for k in keys if not conf.get(k)]
    if missing:
        raise ValueError(f"缺少配置项：{', '.join(missing)}")


def _telegram_post(conf: dict, method: str, payload: dict) -> None:
    resp = json.loads(http_post_json(f"https://api.telegram.org/bot{conf['bot_token']}/{method}",
                                     {"chat_id": conf["chat_id"], **payload}, timeout=30))
    if not resp.get("ok"):
        raise RuntimeError(str(resp.get("description") or resp))


def send_telegram(conf: dict, text: str | list) -> tuple[bool, str]:
    """逐条发送；一条发不出去就跳过，继续发后面的。返回 (是否全部发出, 说明)，一条都没发出时抛异常。"""
    _need(conf, "bot_token", "chat_id")
    messages = text if isinstance(text, list) else [text]
    failed = streak = 0
    for i, item in enumerate(messages):
        item = item if isinstance(item, dict) else {"text": str(item)}
        body = join_with_limit(str(item.get("text") or "").splitlines(), 3900)
        quiet = {"disable_notification": i > 0}  # 只让第一条（概览）响铃
        # 依次尝试：带图 → 文字 → 去掉格式的文字（HTML 格式有误时 Telegram 会拒收）
        plain = html.unescape(re.sub(r"<[^>]+>", "", body))
        ways = [("sendMessage", {"text": body, "parse_mode": "HTML", "disable_web_page_preview": True}),
                ("sendMessage", {"text": plain, "disable_web_page_preview": True})]
        if item.get("photo"):
            ways.insert(0, ("sendPhoto", {"photo": str(item["photo"]), "caption": body, "parse_mode": "HTML"}))
        for method, payload in ways:
            try:
                _telegram_post(conf, method, {**payload, **quiet})
                streak = 0
                break
            except Exception as e:  # noqa: BLE001
                log(f"    ! 第 {i + 1} 条 {method} 失败：{e}")
                time.sleep(3.0)
        else:
            failed += 1
            streak += 1
            if streak >= 2:  # 连续两条都发不出去：多半是 Telegram 连不上，不再逐条等超时
                failed += len(messages) - i - 1
                break
        time.sleep(1.0)
    if failed == len(messages):
        raise RuntimeError("所有消息都没发出去")
    return not failed, f"{len(messages) - failed}/{len(messages)} 条消息"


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


CHANNELS = ("telegram", "smtp")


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
            inline_images: list[dict] | None = None) -> bool:
    delivery = cfg.get("delivery") or {}
    channels = delivery.get("channels") or []
    if not channels:
        log("  ! delivery.channels 为空，未推送")
        return False
    sent: list[str] = []
    problems: list[str] = []
    for name in channels:
        try:
            if name == "smtp":
                ok, detail = _with_retry(
                    lambda: send_smtp(delivery.get("smtp") or {}, subject, md,
                                      html_body=html_body, inline_images=inline_images),
                    label="smtp")
            else:
                ok, detail = send_telegram(delivery.get("telegram") or {}, md_tg if md_tg else md)
            log(f"  {'✓' if ok else '!'} 已推送到 {name}（{detail}）")
            sent.append(name)
            if not ok:
                problems.append(f"{name} 只发出 {detail}")
        except Exception as e:  # noqa: BLE001
            log(f"  ✗ 推送到 {name} 失败：{e}")
            problems.append(f"{name} 推送失败：{e}")
    if not sent:
        log("  ! 所有推送渠道均失败")
    elif problems:
        _report_problems(cfg, subject, problems, sent)
    return bool(sent)


def _report_problems(cfg: dict, subject: str, problems: list[str], sent: list[str]) -> None:
    """部分渠道失败：用发得出去的渠道告诉用户。"""
    text = f"⚠️ arXiv digest：「{subject}」有内容没送达\n" + "\n".join(problems)
    if "telegram" in sent:
        notify_telegram(cfg, text, is_failure=False)
        return
    try:
        send_smtp((cfg.get("delivery") or {}).get("smtp") or {}, "arXiv digest 推送异常", text)
    except Exception as e:  # noqa: BLE001
        log(f"  ! 告警邮件也没发出去：{e}")
