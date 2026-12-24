"""Endstone 跨版本协议插件。

把 1.21.20 – 1.26.70 的 Bedrock 客户端统一翻译到当前服务端协议。
"""

from __future__ import annotations

from .plugin import Bootstrap

__all__ = ["Bootstrap"]
