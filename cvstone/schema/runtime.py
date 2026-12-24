"""运行时 ID → 方块名 的映射，来自 StartGame 下发的方块调色板。"""


def build(palette):
    """palette: [(runtime_id, name, states), ...] -> {rid: name}"""
    return {int(rid): name for rid, name, _states in palette}


def to_legacy(palette, rid_to_id):
    """运行时调色板 + 名称→旧ID表，得到 {rid: 旧ID}。"""
    out = {}
    for rid, name, _ in palette:
        key = name.split(":")[-1]
        out[int(rid)] = rid_to_id.get(key, 1)
    return out
