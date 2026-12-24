"""区块包体转换：解码后的 LevelChunk 字典 -> 目标版本可用的字典。"""
from .subchunk import v8_to_v1, v8_to_v8_116, decode_v8
from ..primitives import Reader


def valid_v8_116(data: bytes, valid_states: set[int]) -> bool:
    """调色板里每个 state 都必须是 1.16 已知值；空/边缘区块常带 1.26 的裸 state。"""
    try:
        r = Reader(data)
        count = r.u8()
        for _ in range(count):
            layers, _ = decode_v8(r)
            for layer in layers:
                for value in layer["palette"]:
                    if int(value) not in valid_states:
                        return False
        return True
    except Exception:
        return False


def convert(chunk: dict, src_ver: int, dst_ver: int, rid_to_legacy, lookup=None, valid_states=None):
    """v8(1.16+) 区块转 v1(1.12) 区块；不相干版本原样返回。

    rid_to_legacy: {runtime_id: 旧ID} 或 {runtime_id: (旧ID, meta)}
    lookup: 可选回调 lookup(rid, section, lx, ly, lz) -> (id, meta)，用于按需采样。
    """
    if not chunk:
        return chunk
    if dst_ver >= 431 or src_ver < 419:
        return chunk
    data = chunk.get("data") or b""
    if not data:
        return chunk
    if dst_ver >= 419:
        out = dict(chunk)
        out["data"] = v8_to_v8_116(data, rid_to_legacy)
        if valid_states is not None and not valid_v8_116(out["data"], valid_states):
            out["data"] = b""
        return out
    out = dict(chunk)
    new_data = v8_to_v1(
        data,
        lookup=lookup,
        dim_id=chunk.get("dimension_id", 0),
        chunk_x=chunk.get("x", 0),
        chunk_z=chunk.get("z", 0),
        rid_to_legacy=rid_to_legacy,
        section_offset=4,
        section_limit=16,
    )
    out["data"] = new_data
    out["subchunks"] = new_data[0] if new_data else 0
    return out
