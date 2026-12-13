"""富文本清洗：description 入库前按白名单裁剪，只保留排版标签与安全链接。"""

from __future__ import annotations

import html
from html.parser import HTMLParser

ALLOWED_TAGS = frozenset(
    {"p", "br", "strong", "em", "u", "s", "ul", "ol", "li", "h3", "h4", "blockquote", "a"}
)
VOID_TAGS = frozenset({"br"})
DROP_CONTENT_TAGS = frozenset({"script", "style", "iframe", "object", "embed", "form"})
ALLOWED_ATTRS = {"a": ("href", "title")}
ALLOWED_SCHEMES = ("http://", "https://", "mailto:")
MAX_HTML_CHARS = 20000


class _Sanitizer(HTMLParser):
    """单遍解析：保留白名单标签与属性，丢弃脚本类标签及其内容。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._open: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in DROP_CONTENT_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth or tag not in ALLOWED_TAGS:
            return
        self._parts.append(f"<{tag}{self._render_attrs(tag, attrs)}>")
        if tag not in VOID_TAGS:
            self._open.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in DROP_CONTENT_TAGS or self._skip_depth or tag not in ALLOWED_TAGS:
            return
        if tag in VOID_TAGS:
            self._parts.append(f"<{tag}{self._render_attrs(tag, attrs)}>")

    def handle_endtag(self, tag: str) -> None:
        if tag in DROP_CONTENT_TAGS:
            if self._skip_depth:
                self._skip_depth -= 1
            return
        if self._skip_depth or tag not in self._open:
            return
        while self._open:
            current = self._open.pop()
            self._parts.append(f"</{current}>")
            if current == tag:
                break

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        self._parts.append(html.escape(data, quote=False))

    def result(self) -> str:
        while self._open:
            self._parts.append(f"</{self._open.pop()}>")
        return "".join(self._parts)

    @staticmethod
    def _render_attrs(tag: str, attrs: list[tuple[str, str | None]]) -> str:
        allowed = ALLOWED_ATTRS.get(tag, ())
        rendered: list[str] = []
        for name, value in attrs:
            if name not in allowed or value is None:
                continue
            if name == "href" and not _safe_href(value):
                continue
            rendered.append(f' {name}="{html.escape(value, quote=True)}"')
        return "".join(rendered)


def _safe_href(value: str) -> bool:
    """只放行 http、https、mailto 三种协议，其余（含脚本协议与 data 协议）一律丢弃。"""
    probe = value.strip().lower()
    return probe.startswith(ALLOWED_SCHEMES)


def sanitize_rich_text(raw: str | None) -> str:
    """清洗 description 富文本；超长直接拒绝，避免把整篇文档塞进一个字段。"""
    text = (raw or "").strip()
    if not text:
        return ""
    if len(text) > MAX_HTML_CHARS:
        raise ValueError(
            f"description 最多 {MAX_HTML_CHARS} 字符，收到 {len(text)} 字符"
        )
    parser = _Sanitizer()
    parser.feed(text)
    parser.close()
    return parser.result()
