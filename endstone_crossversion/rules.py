"""逐包转换规则。

通用字段名拷贝覆盖不到的包，在这里给出显式规则。
每个函数签名：fn(codec, src_obj, dst_obj) -> bool（True 表示已成功填好目标对象）
"""

from __future__ import annotations

from typing import Any


def _variants(cls: type) -> list[type]:
    return [v for k, v in vars(cls).items() if isinstance(v, type) and not k.startswith("_")]


def _set_variant_by_ordinal(codec, obj, prop: str, ordinal: int, variants: list[type] | None = None) -> bool:
    cls = type(obj)
    pool = variants or _variants(cls)
    pool = [v for v in pool if hasattr(v, "__init__")]
    if not pool or ordinal < 0 or ordinal >= len(pool):
        return False
    candidate = pool[ordinal]()
    try:
        setattr(obj, prop, candidate)
        return True
    except Exception:
        return False


def _resource_pack_client_response(codec, src, dst) -> bool:
    """1.21.20 的 response 是 int(0..3)，1.26 拆成了联合体变体。"""
    try:
        ordinal = int(src.response)
    except Exception:
        return False
    return _set_variant_by_ordinal(codec, dst, "response", ordinal)


def _anvil_damage(codec, src, dst) -> bool:
    """1.21.20 带 position + damage；新版只剩 position。"""
    ok = False
    try:
        dst.position = src.position
        ok = True
    except Exception:
        pass
    return ok


def _player_armor_damage(codec, src, dst) -> bool:
    ok = False
    for prop in ("armor_slots", "armor_slot", "slots"):
        if hasattr(src, prop) and hasattr(dst, prop):
            try:
                setattr(dst, prop, codec.convert(getattr(src, prop), codec.server_protocol))
                ok = True
            except Exception:
                pass
    return ok


def _item_component(codec, src, dst) -> bool:
    ok = False
    if hasattr(src, "entries") and hasattr(dst, "entries"):
        try:
            dst.entries = codec.convert(src.entries, codec.server_protocol)
            ok = True
        except Exception:
            pass
    return ok


# 客户端 -> 服务端（升级）
UP_RULES = {
    "ResourcePackClientResponsePacket": _resource_pack_client_response,
    "AnvilDamagePacket": _anvil_damage,
    "PlayerArmorDamagePacket": _player_armor_damage,
    "ItemComponentPacket": _item_component,
}

# 服务端 -> 客户端（降级）；默认复用同一批规则
DOWN_RULES = dict(UP_RULES)


def _text_downgrade(codec, src, dst) -> bool:
    """新版 TextPacket.body 是联合体，旧版是 type + message(+author/params) 平铺。"""
    body = getattr(src, "body", None)
    if body is None:
        return False
    ok = False
    kind = type(body).__name__
    message = getattr(body, "message", "") or ""
    try:
        dst.message = message
        ok = True
    except Exception:
        pass
    try:
        dst.type = int(getattr(body, "type", 0))
        ok = True
    except Exception:
        pass
    if hasattr(dst, "author") and hasattr(body, "author"):
        try:
            dst.author = body.author
            ok = True
        except Exception:
            pass
    if hasattr(dst, "params") and hasattr(body, "params"):
        try:
            dst.params = list(body.params)
            ok = True
        except Exception:
            pass
    for prop in ("localize", "xuid", "platform_id", "filtered_message"):
        if hasattr(src, prop) and hasattr(dst, prop):
            try:
                setattr(dst, prop, getattr(src, prop))
                ok = True
            except Exception:
                pass
    return ok


def _text_upgrade(codec, src, dst) -> bool:
    """旧版平铺字段装进新版联合体。"""
    kind = getattr(src, "type", 0)
    try:
        kind = int(kind)
    except Exception:
        kind = 0
    message = getattr(src, "message", "") or ""
    author = getattr(src, "author", "") or ""
    params = list(getattr(src, "params", []) or [])
    variants = _variants(type(dst))
    picked = None
    for variant in variants:
        fields = {k for k in vars(variant) if isinstance(vars(variant)[k], property)}
        if params and {"message", "params"} <= fields:
            picked = variant
            break
    if picked is None:
        for variant in variants:
            fields = {k for k in vars(variant) if isinstance(vars(variant)[k], property)}
            if author and {"message", "author"} <= fields:
                picked = variant
                break
    if picked is None:
        for variant in variants:
            fields = {k for k in vars(variant) if isinstance(vars(variant)[k], property)}
            if "message" in fields and "author" not in fields and "params" not in fields:
                picked = variant
                break
    if picked is None:
        return False
    body = picked()
    ok = False
    for prop, value in (("type", kind), ("message", message), ("author", author), ("params", params)):
        if hasattr(picked, prop):
            try:
                setattr(body, prop, value)
                ok = True
            except Exception:
                pass
    try:
        dst.body = body
        ok = True
    except Exception:
        return False
    for prop in ("localize", "xuid", "platform_id", "filtered_message"):
        if hasattr(src, prop) and hasattr(dst, prop):
            try:
                setattr(dst, prop, getattr(src, prop))
            except Exception:
                pass
    return ok


def _network_settings_downgrade(codec, src, dst) -> bool:
    ok = False
    for prop in ("compression_threshold", "compression_algorithm"):
        if hasattr(src, prop) and hasattr(dst, prop):
            try:
                setattr(dst, prop, getattr(src, prop))
                ok = True
            except Exception:
                try:
                    setattr(dst, prop, int(getattr(src, prop)))
                    ok = True
                except Exception:
                    pass
    return ok


DOWN_RULES.update(
    {
        "TextPacket": _text_downgrade,
        "NetworkSettingsPacket": _network_settings_downgrade,
    }
)

UP_RULES.update({"TextPacket": _text_upgrade})
