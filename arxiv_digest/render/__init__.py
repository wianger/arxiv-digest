"""渲染：Markdown 存档（digest_md）、Telegram 消息（telegram）、邮件 HTML（email_html）。

包外统一从 arxiv_digest.render 引用，下面是对外提供的名字。
"""
from .common import (
    _WEEKDAYS,
    SECTION_INFO,
    _date_label,
    _section_emoji,
    _section_groups,
    _section_name,
    authors_str,
)
from .digest_md import (
    LINK_ALLOWED_HOSTS,
    _inline_html,
    _safe_link_url,
    md_to_html,
    md_to_plain,
    render_digest,
)
from .email_html import (
    _EMAIL_DARK_CSS,
    _EMAIL_FONT,
    _EMAIL_MONO,
    EMAIL_THEME,
    render_email_html,
)
from .telegram import _CIRCLED, _tg_cap, _tg_hashtags, join_with_limit, render_telegram

__all__ = [
    "EMAIL_THEME", "LINK_ALLOWED_HOSTS", "SECTION_INFO", "_CIRCLED", "_EMAIL_DARK_CSS",
    "_EMAIL_FONT", "_EMAIL_MONO", "_WEEKDAYS", "_date_label", "_inline_html",
    "_safe_link_url", "_section_emoji", "_section_groups", "_section_name", "_tg_cap",
    "_tg_hashtags", "authors_str", "join_with_limit", "md_to_html", "md_to_plain",
    "render_digest", "render_email_html", "render_telegram",
]
