"""物品栈编解码（旧版结构：运行时ID + aux + NBT 长度）。"""
from ..primitives import Reader, Writer


def item_decode(r: Reader, ver: int) -> dict:
    if ver >= 2225:
        # 1.26 的物品是 ItemV4：i16 网络ID + u16 数量 + varint 元数据 + 可选 stack id
        # + varint 方块运行时ID + 长度前缀的额外数据。按旧结构读会整体错位，实体直接丢。
        network_id = r.i16()
        count = r.u16()
        meta = r.varint()
        has_stack = r.bool()
        stack_id = r.varint() if has_stack else 0
        block_runtime = r.varint()
        extra_len = r.uvarint()
        extra = r.bytes(extra_len)
        return {"id": network_id, "count": count, "damage": meta, "nbt": extra,
                "block_runtime": block_runtime, "stack_id": stack_id,
                "can_place": [], "can_destroy": []}
    rid = r.varint()
    if rid == 0:
        return {"id": 0}
    aux = r.varint()
    damage = aux >> 8
    if damage == 32767:
        damage = -1
    count = aux & 0xFF
    nbt_len = r.i16()
    nbt = r.bytes(nbt_len) if nbt_len > 0 else b""
    can_place = r.array("string")
    can_destroy = r.array("string")
    return {"id": rid, "damage": damage, "count": count, "nbt": nbt,
            "can_place": can_place, "can_destroy": can_destroy}


def item_encode(w: Writer, o: dict, ver: int) -> None:
    rid = o.get("id", 0)
    w.varint(rid)
    if rid == 0:
        return
    damage = o.get("damage", 0)
    w.varint(((damage & 0xFFFF) << 8) | (o.get("count", 1) & 0xFF))
    nbt = o.get("nbt", b"")
    w.i16(len(nbt))
    if nbt:
        w.bytes(nbt)
    w.array(w.string, list(o.get("can_place", [])))
    w.array(w.string, list(o.get("can_destroy", [])))


def item_to_ir(o: dict):
    """现有物品字典 -> IR Item（容错取键）。"""
    from .ir import Item
    if not o:
        return None
    return Item(
        name=o.get("name") or str(o.get("id", 0)),
        count=o.get("count", 1),
        damage=o.get("damage", 0),
        nbt=o.get("nbt"),
    )


def item_from_ir(item, ver: int) -> dict:
    """IR Item -> 各版本物品字典。"""
    if item is None:
        return {"id": 0, "count": 0, "damage": 0, "nbt": None}
    return {"id": item.name, "count": item.count, "damage": item.damage, "nbt": item.nbt}
