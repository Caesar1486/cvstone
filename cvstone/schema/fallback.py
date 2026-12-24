"""新方块 → 旧版方块的降级映射：按 material/固体/透明/亮度 归到最相近的旧方块。"""
import json, os

_DATA = os.path.join(os.path.dirname(__file__), "..", "..", "..", "gen", "blocks", "bedrock-1.16.201.json")

# 手工兜底的相似族：新方块名 -> 旧方块名
ALIAS = {
    "crying_obsidian": "obsidian",
    "ancient_debris": "obsidian",
    "netherite_block": "iron_block",
    "blackstone": "stone",
    "basalt": "stone",
    "calcite": "diorite",
    "tuff": "stone",
    "deepslate": "stone",
    "amethyst_block": "glass",
    "copper_block": "iron_block",
    "mud": "dirt",
    "mud_bricks": "stonebrick",
    "mangrove_planks": "planks",
    "sculk": "obsidian",
}


def _load():
    try:
        return json.load(open(_DATA, encoding="utf-8"))
    except Exception:
        return []


def build():
    table = _load()
    by_name = {e["name"].split(":")[-1]: e for e in table}
    solid = [e for e in table if e.get("diggable") or e.get("material") not in (None, "default")]
    return by_name, solid


def resolve(name, by_name, solid):
    key = name.split(":")[-1]
    if key in by_name:
        return by_name[key]["id"]
    if key in ALIAS and ALIAS[key] in by_name:
        return by_name[ALIAS[key]]["id"]
    # 关键词近似
    for token in ("planks", "wool", "concrete", "terracotta", "glass", "stone", "dirt", "sand"):
        if token in key:
            for cand in by_name:
                if token in cand:
                    return by_name[cand]["id"]
    return 1  # stone


if __name__ == "__main__":
    by_name, solid = build()
    total = len(by_name)
    hit = sum(1 for k in by_name if resolve(k, by_name, solid) == by_name[k]["id"])
    print("方块", total, "直接命中", hit, "需降级", total - hit)
