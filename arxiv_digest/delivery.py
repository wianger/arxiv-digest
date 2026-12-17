"""邮件推送和告警"""
from __future__ import annotations

import smtplib
import time
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr

from .core import DELIVERY_RETRIES, log
from .render import md_to_plain


def _need(conf: dict, *keys: str) -> None:
    missing = [k for k in keys if not conf.get(k)]
    if missing:
        raise ValueError(f"缺少配置项：{', '.join(missing)}")


def send_smtp(conf: dict, subject: str, md: str,
              html_body: str | None = None,
              inline_images: list[dict] | None = None) -> None:
    _need(conf, "host", "username", "password")
    host = conf["host"]
    port = int(conf.get("port", 465))
    user = conf["username"]
    sender = conf.get("from") or user
    recipients = conf.get("to") or [user]
    if isinstance(recipients, str):
        recipients = [recipients]

    if html_body is None:  # 告警：纯文本
        msg = MIMEText(md_to_plain(md), "plain", "utf-8")
    else:
        msg = MIMEMultipart("alternative")
        msg.attach(MIMEText(md_to_plain(md), "plain", "utf-8"))
        msg.attach(MIMEText(html_body, "html", "utf-8"))
        if inline_images:  # 配图：外面再包一层 related
            related = MIMEMultipart("related")
            related.attach(msg)
            for image in inline_images:
                part = MIMEImage(image["data"], _subtype=image["ctype"].split("/")[-1])
                part.add_header("Content-ID", f"<{image['cid']}>")
                part.add_header("Content-Disposition", "inline",
                                filename=f"{str(image['cid']).split('@')[0]}.png")
                related.attach(part)
            msg = related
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


def deliver(cfg: dict, subject: str, md: str, html_body: str | None = None,
            inline_images: list[dict] | None = None) -> bool:
    """发送邮件，失败时重试几次。返回是否发出。"""
    conf = (cfg.get("delivery") or {}).get("smtp") or {}
    for i in range(1, DELIVERY_RETRIES + 1):
        try:
            send_smtp(conf, subject, md, html_body=html_body, inline_images=inline_images)
            log("  ✓ 邮件已发送")
            return True
        except Exception as e:  # noqa: BLE001
            log(f"  ! 邮件发送失败（{i}/{DELIVERY_RETRIES}）：{e}")
            if i < DELIVERY_RETRIES:
                time.sleep(10.0 * i)
    return False


def notify(cfg: dict, text: str) -> None:
    """给用户发一封告警邮件（抓取失败等），发不出去不影响主流程。"""
    try:
        send_smtp((cfg.get("delivery") or {}).get("smtp") or {}, "⚠️ arXiv digest 告警", text)
    except Exception as e:  # noqa: BLE001
        log(f"  ! 告警邮件没发出去：{e}")
