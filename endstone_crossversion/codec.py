"""协议版本表与跨版本转码引擎。

设计要点
--------
1. 每个协议号对应一个 bedrock_protocol 版本模块，模块里有 packets(id -> 类)、
   encode(obj)、decode(cls, data)。
2. 服务端协议固定为最高版本（1.26.70 / 2259），其类型定义在 bedrock_protocol 根模块。
3. 包 ID 在所有版本间保持一致（只追加、不改号），所以插件只需翻译 payload，不动 ID。
4. 对象转换走「按字段名深拷贝 + 联合体自动构造 + 显式规则」，失败返回 MISS 由调用方决定丢弃还是放行。
"""

from __future__ import annotations

import enum
import importlib
import uuid
from typing import Any

import bedrock_protocol as bp

MISS = object()

_JAVAISH = (int, float, str, bool, bytes, bytearray, uuid.UUID)


_PLAIN = (int, float, str, bool, bytes, bytearray, list, dict, tuple, type(None))


def _is_plain(t: type) -> bool:
    return t in _PLAIN


def _is_bp_object(value: object) -> bool:
    mod = type(value).__module__
    if mod == "bedrock_protocol":
        return True
    last = mod.rsplit(".", 1)[-1]
    return mod.startswith("bedrock_protocol.v") and last[1:].isdigit()


def _props(cls: type) -> list[str]:
    return [
        name
        for name in dir(cls)
        if not name.startswith("_") and isinstance(getattr(cls, name, None), property)
    ]


class Codec:
    """协议号 <-> 模块 <-> 类型 的索引，以及对象级转码。"""

    def __init__(self) -> None:
        self.versions = [v.protocol for v in bp.ProtocolVersion.SUPPORTED_VERSIONS]
        self.min_protocol = bp.ProtocolVersion.MINIMUM_VERSION.protocol
        self.max_protocol = bp.ProtocolVersion.MAXIMUM_VERSION.protocol
        self._mods: dict[int, Any] = {}
        self._server_protocol = self.max_protocol
        self._cls_cache: dict[tuple[int, str], type | None] = {}
        self._name_tables: dict[int, dict[str, type]] = {}
        self._props_cache: dict[type, list[str]] = {}
        self.configure(self.max_protocol)

    # ------------------------------------------------------------------ 服务端协议
    @property
    def server_protocol(self) -> int:
        return self._server_protocol

    def configure(self, server_protocol: int) -> None:
        """把翻译目标切到真实服务端协议（例如 1.26.60 = 2225）。"""
        if server_protocol not in self.versions:
            nearest = [v for v in self.versions if v <= server_protocol]
            server_protocol = max(nearest) if nearest else self.min_protocol
        self._server_protocol = server_protocol
        self._server_cls: dict[int, type] = dict(self.mod(server_protocol).packets)
        self._name_to_id: dict[str, int] = {
            cls.__name__: pid for pid, cls in self._server_cls.items()
        }
        self._cls_cache.clear()
        self._name_tables.clear()

    # ------------------------------------------------------------------ 基础
    def mod(self, protocol: int):
        mod = self._mods.get(protocol)
        if mod is not None:
            return mod
        target = protocol
        mod = None
        seen = set()
        while target is not None and target not in seen:
            seen.add(target)
            try:
                mod = importlib.import_module(f"bedrock_protocol.v{target}")
                break
            except ModuleNotFoundError:
                # 1.21.124 / 1.26.45 这类补丁号与上一个模块共用编解码
                lower = [v for v in self.versions if v < target]
                target = max(lower) if lower else None
        if mod is None:
            raise ModuleNotFoundError(f"bedrock_protocol 缺少协议 {protocol} 的编解码模块")
        self._mods[protocol] = mod
        return mod

    def class_for(self, protocol: int, packet_id: int) -> type | None:
        return self.mod(protocol).packets.get(packet_id)

    def server_class(self, packet_id: int) -> type | None:
        return self._server_cls.get(packet_id)

    def id_for_name(self, name: str) -> int | None:
        return self._name_to_id.get(name)

    def encode(self, protocol: int, obj: object) -> bytes:
        return self.mod(protocol).encode(obj)

    def decode(self, protocol: int, cls: type, data: bytes):
        return self.mod(protocol).decode(cls, data)

    # ------------------------------------------------------------------ 类型查找
    def lookup(self, protocol: int, name: str) -> type | None:
        key = (protocol, name)
        if key in self._cls_cache:
            return self._cls_cache[key]
        table = self._name_tables.get(protocol)
        if table is None:
            table = {}
            for cls in self.mod(protocol).packets.values():
                table.setdefault(cls.__name__, cls)
            self._name_tables[protocol] = table
        found = table.get(name)
        if found is None:
            found = getattr(self.mod(protocol), name, None)
        if found is None:
            found = getattr(bp, name, None)
        if not isinstance(found, type):
            found = None
        self._cls_cache[key] = found
        return found

    def props(self, cls: type) -> list[str]:
        cached = self._props_cache.get(cls)
        if cached is None:
            cached = _props(cls)
            self._props_cache[cls] = cached
        return cached

    # ------------------------------------------------------------------ 对象转换
    def convert(self, value: Any, dst_protocol: int, depth: int = 0) -> Any:
        """把一个对象/容器转换成 dst_protocol 版本的等价物；做不到就返回 MISS。"""
        if depth > 16:
            return value
        if value is None or isinstance(value, _JAVAISH):
            return value
        if isinstance(value, enum.Enum):
            return int(value)
        if isinstance(value, (list, tuple)):
            out = []
            for item in value:
                conv = self.convert(item, dst_protocol, depth + 1)
                if conv is MISS:
                    return MISS
                out.append(conv)
            return out
        if isinstance(value, dict):
            out = {}
            for key, item in value.items():
                conv = self.convert(item, dst_protocol, depth + 1)
                if conv is MISS:
                    return MISS
                out[key] = conv
            return out
        if not _is_bp_object(value):
            return value

        src_cls = type(value)
        name = src_cls.__name__
        dst_cls = self.lookup(dst_protocol, name)
        if dst_cls is None:
            return MISS
        if dst_cls is src_cls:
            return value

        obj = self._instantiate(dst_cls)
        if obj is None:
            return MISS

        rule = self._rule_for(name, dst_protocol)
        if rule is not None:
            try:
                if rule(self, value, obj):
                    return obj
            except Exception:
                pass

        ok = False
        for prop in self.props(src_cls):
            try:
                raw = getattr(value, prop)
            except Exception:
                continue
            if not hasattr(dst_cls, prop):
                continue
            converted = self.convert(raw, dst_protocol, depth + 1)
            if converted is MISS:
                continue
            if self._assign(obj, prop, converted):
                ok = True
        if not ok and self.props(src_cls):
            return MISS
        return obj

    def _rule_for(self, name: str, dst_protocol: int):
        from . import rules

        if dst_protocol >= self.server_protocol:
            return rules.UP_RULES.get(name)
        return rules.DOWN_RULES.get(name)

    @staticmethod
    def _instantiate(cls: type):
        try:
            return cls()
        except Exception:
            return None

    def _assign(self, obj: object, prop: str, value: Any) -> bool:
        # 先看目标字段当前是什么类型：原生绑定不做类型校验，塞错类型会直接段错误
        try:
            current = getattr(obj, prop)
        except Exception:
            current = None
        cur_type = type(current)
        val_type = type(value)
        if current is not None and cur_type is not val_type:
            if isinstance(current, enum.Enum) and isinstance(value, int):
                try:
                    setattr(obj, prop, cur_type(value))
                    return True
                except Exception:
                    return False
            if not (_is_plain(cur_type) and _is_plain(val_type)):
                return False
        try:
            setattr(obj, prop, value)
            return True
        except Exception:
            pass
        if isinstance(current, enum.Enum) and isinstance(value, int):
            try:
                setattr(obj, prop, type(current)(value))
                return True
            except Exception:
                pass
        return self._assign_union(obj, prop, value)

    def _assign_union(self, obj: object, prop: str, value: Any) -> bool:
        if not _is_bp_object(value):
            return False
        variants = [
            member
            for member in vars(type(obj)).values()
            if isinstance(member, type) and _is_bp_object_type(member)
        ]
        for variant in variants:
            candidate = self._instantiate(variant)
            if candidate is None:
                continue
            copied = False
            for sub in self.props(type(value)):
                if not hasattr(variant, sub):
                    continue
                try:
                    raw = getattr(value, sub)
                except Exception:
                    continue
                if self._assign(candidate, sub, raw):
                    copied = True
            if not copied:
                continue
            try:
                setattr(obj, prop, candidate)
                return True
            except Exception:
                continue
        return False

    # ------------------------------------------------------------------ 包级翻译
    def to_server(self, client_protocol: int, packet_id: int, payload: bytes):
        """客户端 -> 服务端。返回新 payload；无法翻译返回 None。"""
        if client_protocol == self.server_protocol:
            return payload
        src_cls = self.class_for(client_protocol, packet_id)
        dst_cls = self.server_class(packet_id)
        if src_cls is None or dst_cls is None:
            return None
        if src_cls is dst_cls:
            return payload
        try:
            obj = self.decode(client_protocol, src_cls, payload)
        except Exception:
            return None
        converted = self.convert(obj, self.server_protocol)
        if converted is MISS:
            return None
        try:
            return self.encode(self.server_protocol, converted)
        except Exception:
            return None

    def to_client(self, client_protocol: int, packet_id: int, payload: bytes):
        """服务端 -> 客户端。返回新 payload；该版本没有此包返回 MISS；翻译失败返回 None。"""
        if client_protocol == self.server_protocol:
            return payload
        src_cls = self.server_class(packet_id)
        dst_cls = self.class_for(client_protocol, packet_id)
        if src_cls is None:
            return payload
        if dst_cls is None:
            return MISS
        if src_cls is dst_cls:
            return payload
        try:
            obj = self.decode(self.server_protocol, src_cls, payload)
        except Exception:
            return None
        converted = self.convert(obj, client_protocol)
        if converted is MISS:
            return None
        try:
            return self.encode(client_protocol, converted)
        except Exception:
            return None


def _is_bp_object_type(cls: type) -> bool:
    mod = getattr(cls, "__module__", "")
    if mod == "bedrock_protocol":
        return True
    last = mod.rsplit(".", 1)[-1]
    return mod.startswith("bedrock_protocol.v") and last[1:].isdigit()


CODEC = Codec()
