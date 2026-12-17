"""渲染：Markdown（digest_md）、邮件 HTML（email_html）。

包外统一从 arxiv_digest.render 引用，下面是对外提供的名字。
"""
from .common import SECTION_INFO
from .digest_md import _inline_html, md_to_plain, render_digest
from .email_html import (
    _EMAIL_DARK_CSS,
    _EMAIL_FONT,
    _EMAIL_MONO,
    EMAIL_THEME,
    render_email_html,
)

__all__ = [
    "EMAIL_THEME", "SECTION_INFO", "_EMAIL_DARK_CSS", "_EMAIL_FONT", "_EMAIL_MONO",
    "_inline_html", "md_to_plain", "render_digest", "render_email_html",
]
