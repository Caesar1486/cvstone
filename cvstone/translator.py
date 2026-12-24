"""跨版本翻译调度：按客户端协议查 schema，没有 schema 的包原样放行。"""
from .primitives import Reader, Writer
from .schema import levelchunk
from .terrain import build_real_chunk_116
from .schema.legacy_ids import NAME_TO_ID
from .schema.packets import (
    REGISTRY,
    resource_pack_stack_361,
    resource_pack_stack_419,
    resource_packs_info_361,
    resource_packs_info_422,
    flat_chunk_116,
    start_game_361,
    start_game_419,
)


def has_schema(name: str) -> bool:
    return name in REGISTRY


def translate(payload: bytes, src_ver: int, dst_ver: int, name: str, ctx=None):
    """返回翻译后的字节；没有该包 schema 时返回 None 表示直通。"""
    ent = REGISTRY.get(name)
    if ent is None:
        return None
    if dst_ver < 388:
        if name == "StartGamePacket":
            return start_game_361(payload, (ctx or {}).get("info"))
        if name == "ResourcePacksInfoPacket":
            return resource_packs_info_361()
        if name == "ResourcePackStackPacket":
            return resource_pack_stack_361()
    elif 419 <= dst_ver < 431:
        if name == "StartGamePacket":
            return start_game_419(payload, (ctx or {}).get("info"))
        if name == "ResourcePacksInfoPacket":
            return resource_packs_info_422()
        if name == "ResourcePackStackPacket":
            return resource_pack_stack_419((ctx or {}).get("info", {}).get("version", "1.16.201"))
    try:
        rd = Reader(payload)
        rd.blockpos_version = src_ver
        obj = ent["decode"](rd, src_ver)
        if name == "LevelChunkPacket" and ctx and ctx.get("blocks") is not None and src_ver >= 419 and dst_ver < 431:
            blocks = ctx["blocks"]
            dim_id = obj.get("dimension_id", 0)
            cx, cz = obj.get("x", 0), obj.get("z", 0)

            def lookup(rid, section, lx, ly, lz):
                if blocks.resolve(dim_id, cx, cz, rid, lx, section, ly, lz):
                    return blocks.legacy(rid)
                return None

            try:
                obj = levelchunk.convert(obj, src_ver, dst_ver, blocks.rid_to_state116(), lookup,
                                         valid_states=blocks.state116_set())
            except Exception:
                obj = dict(obj)
                obj["data"] = b""
            if dst_ver >= 419 and (not obj.get("data") or len(obj.get("data") or b"") < 4):
                try:
                    real, stat = build_real_chunk_116(blocks, dim_id, cx, cz)
                    obj["data"] = real
                    obj["subchunks"] = 16
                    ctx["last_chunk_stat"] = stat
                except Exception:
                    obj["data"] = flat_chunk_116(obj.get("x", 0), obj.get("z", 0))
                    obj["subchunks"] = 16
        elif name == "AddItemEntityPacket" and ctx and ctx.get("blocks") is not None and dst_ver < 431:
            # 1.26 的物品是 ItemV4（网络ID 是哈希），1.16 只认数字ID，必须按方块名换算，
            # 否则掉落物整包降级失败，客户端什么也看不到。
            try:
                item = dict(obj.get("item") or {})
                blocks = ctx["blocks"]
                name_ = None
                for key in ("id", "block_runtime"):
                    rid = int(item.get(key, 0) or 0) & 0xFFFFFFFF
                    info = blocks.by_rid.get(rid) if rid else None
                    if info:
                        name_ = str(info[0]).split(":")[-1]
                        break
                nid = int(NAME_TO_ID[name_]) if name_ and name_ in NAME_TO_ID else None
                if nid is None:
                    # 查不到方块名时保留原始数字ID：1.26 的 ItemV4 网络ID 对多数方块
                    # 仍沿用旧数字ID（如 1=石头 2=草方块 3=泥土），直接透传比清零可靠。
                    nid = int(item.get("id", 0) or 0)
                item["id"] = nid
                item["nbt"] = b""
                item["can_place"] = []
                item["can_destroy"] = []
                obj["item"] = item
                ctx["last_item_stat"] = (name_, nid)
            except Exception:
                obj["item"] = {"id": 0, "count": 0, "damage": 0, "nbt": b"", "can_place": [], "can_destroy": []}
        elif name == "UpdateBlockPacket" and ctx and ctx.get("blocks") is not None:
            if dst_ver < 388:
                try:
                    legacy_id, _ = ctx["blocks"].legacy(int(obj.get("block", 0)) & 0xFFFFFFFF)
                    obj["block"] = legacy_id
                except Exception:
                    obj["block"] = 1
            elif dst_ver < 431:
                try:
                    obj["block"] = ctx["blocks"].state116(int(obj.get("block", 0)) & 0xFFFFFFFF)
                except Exception:
                    obj["block"] = 5899
        w = Writer()
        w.blockpos_version = dst_ver
        ent["encode"](w, obj, dst_ver)
        return w.getvalue()
    except Exception:
        # 解不动或该版本未实现：交给上层按直通/丢弃策略处理，绝不让异常打死服务端
        return None


def packet_name(packet_id: int, ver: int) -> str | None:
    for name, ent in REGISTRY.items():
        if ent["id"] == packet_id:
            return name
    return None


def can_translate(packet_id: int) -> bool:
    return any(ent["id"] == packet_id for ent in REGISTRY.values())
