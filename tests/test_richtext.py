"""富文本清洗用例：白名单保留、脚本剥离、链接协议过滤。"""

from __future__ import annotations

import pytest

from app.richtext import MAX_HTML_CHARS, sanitize_rich_text


def test_allowed_tags_preserved() -> None:
    """段落、强调、列表等排版标签保留。"""
    html = "<p>工位区<strong>临窗</strong></p><ul><li>储物柜</li></ul>"
    assert sanitize_rich_text(html) == html


def test_script_removed_with_content() -> None:
    """脚本标签连同内容一起丢弃，不留可执行片段。"""
    html = "<p>正文</p><script>alert(1)</script>"
    assert sanitize_rich_text(html) == "<p>正文</p>"


def test_inline_event_handler_removed() -> None:
    """事件属性不属于白名单，直接丢弃。"""
    html = '<p onclick="steal()">正文</p>'
    assert sanitize_rich_text(html) == "<p>正文</p>"


def test_unsafe_href_removed() -> None:
    """脚本协议链接被剥离，https 链接保留。"""
    unsafe = '<a href="javascript:void(0)">点我</a>'
    safe = '<a href="https://example.com/space">场地说明</a>'
    assert sanitize_rich_text(unsafe) == "<a>点我</a>"
    assert sanitize_rich_text(safe) == safe


def test_unbalanced_tags_closed() -> None:
    """未闭合标签在末尾自动补齐，输出始终是完整片段。"""
    assert sanitize_rich_text("<p><em>半截") == "<p><em>半截</em></p>"


def test_plain_text_escaped() -> None:
    """裸文本中的尖括号被转义，不会变成标签。"""
    assert sanitize_rich_text("3 < 5 且 7 > 2") == "3 &lt; 5 且 7 &gt; 2"


def test_empty_input_returns_empty_string() -> None:
    """空值与空串都归一为空串。"""
    assert sanitize_rich_text(None) == ""
    assert sanitize_rich_text("   ") == ""


def test_overlong_html_rejected() -> None:
    """超长正文被拒绝，避免单字段无限膨胀。"""
    with pytest.raises(ValueError) as error:
        sanitize_rich_text("<p>" + "摘" * MAX_HTML_CHARS + "</p>")
    assert str(MAX_HTML_CHARS) in str(error.value)
