"""运行时方块表：runtime_id <-> (name, states) -> 1.12 旧版 (id, meta)。

数据来源优先级：
1. Endstone 的 BlockType 注册表（1480 个默认态，含 runtime_id / 名字 / 状态）。
2. 已加载区块按需采样：拿区块调色板里的 rid，去对应坐标读一个真实方块，
   由 BDS 自己给出 (runtime_id, name, states) 三元组，不猜哈希算法。
3. 采样结果落盘缓存，后续启动直接复用。
"""
import json
from pathlib import Path

from .schema import blockmap

_STATE116 = None
try:
    _STATE116 = json.loads((Path(__file__).parent / 'schema' / 'block_ids_116.json').read_text(encoding='utf-8'))
except Exception:
    _STATE116 = {}

COLORS = [
    "white", "orange", "magenta", "light_blue", "yellow", "lime", "pink", "gray",
    "light_gray", "cyan", "purple", "blue", "brown", "green", "red", "black",
]

WOODS = ["oak", "spruce", "birch", "jungle", "acacia", "dark_oak"]

# 现代名 -> 旧表名（blockmap 里的 1.12 扁平名）
ALIAS = {
    "grass_block": "grass",
    "coarse_dirt": "dirt",
    "podzol": "dirt",
    "stone_bricks": "stonebrick",
    "mossy_stone_bricks": "stonebrick_mossy",
    "cracked_stone_bricks": "stonebrick_cracked",
    "chiseled_stone_bricks": "stonebrick_carved",
    "smooth_stone": "stone",
    "smooth_stone_slab": "stone_slab",
    "dirt_with_roots": "dirt",
    "grass_path": "grass_path",
    "farmland": "farmland",
    "flowing_water": "water",
    "flowing_lava": "lava",
    "lit_furnace": "furnace",
    "red_nether_brick": "red_nether_brick",
    "nether_bricks": "nether_brick",
    "end_stone_bricks": "end_brick",
    "purpur_block": "purpur_block",
    "quartz_block": "quartz_block",
    "chiseled_quartz_block": "quartz_block",
    "quartz_pillar": "quartz_block",
    "hay_block": "hay_block",
    "bone_block": "bone_block",
    "iron_bars": "iron_bars",
    "glass_pane": "glass_pane",
    "brown_mushroom_block": "brown_mushroom_block",
    "red_mushroom_block": "red_mushroom_block",
    "mushroom_stem": "mushroom_stem",
}

# 额外补的旧 ID（minecraft-data 表里没有但 1.12 确实存在）
EXTRA_ID = {
    "wooden_slab": 126,
    "double_wooden_slab": 125,
    "concrete_powder": 237,
    "stained_glass": 241,
    "stained_glass_pane": 160,
    "carpet": 171,
    "wool": 35,
    "concrete": 236,
    "stained_hardened_clay": 159,
    "hardened_clay": 172,
    "grass_path": 198,
}

DIM_NAMES = {0: "Overworld", 1: "Nether", 2: "TheEnd"}

# 木种 -> (旧表基础名, meta)
_LOG_BASE = {
    "oak": ("log", 0), "spruce": ("log", 1), "birch": ("log", 2), "jungle": ("log", 3),
    "acacia": ("log2", 0), "dark_oak": ("log2", 1),
}
_LEAF_BASE = {
    "oak": ("leaves", 0), "spruce": ("leaves", 1), "birch": ("leaves", 2), "jungle": ("leaves", 3),
    "acacia": ("leaves2", 0), "dark_oak": ("leaves2", 1),
}
_PLANK_META = {w: i for i, w in enumerate(WOODS)}
_SLAB_BASE = {
    "oak": ("wooden_slab", 0), "spruce": ("wooden_slab", 1), "birch": ("wooden_slab", 2),
    "jungle": ("wooden_slab", 3), "acacia": ("wooden_slab", 4), "dark_oak": ("wooden_slab", 5),
}
_STONE_META = {
    "stone": 0, "granite": 1, "polished_granite": 2, "diorite": 3, "polished_diorite": 4,
    "andesite": 5, "polished_andesite": 6,
}


def _as_int(value, default=0):
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        table = {"true": 1, "false": 0, "x": 1, "y": 0, "z": 2, "east": 0, "west": 1,
                 "south": 2, "north": 3, "top": 1, "bottom": 0}
        return table.get(value.lower(), default)
    return default


def _color_meta(name):
    """red_wool / light_blue_concrete 这类颜色的 meta。"""
    for base in ("concrete_powder", "stained_glass_pane", "stained_glass", "stained_hardened_clay",
                 "concrete", "carpet", "wool"):
        suffix = "_" + base
        if name.endswith(suffix):
            color = name[: -len(suffix)]
            if color in COLORS:
                legacy_base = {
                    "concrete_powder": "concrete_powder",
                    "stained_glass_pane": "stained_glass_pane",
                    "stained_glass": "stained_glass",
                    "stained_hardened_clay": "stained_hardened_clay",
                    "concrete": "concrete",
                    "carpet": "carpet",
                    "wool": "wool",
                }[base]
                return legacy_base, COLORS.index(color)
    if name.endswith("_terracotta") and not name.endswith("_glazed_terracotta"):
        color = name[: -len("_terracotta")]
        if color in COLORS:
            return "stained_hardened_clay", COLORS.index(color)
    if name.endswith("_glazed_terracotta"):
        color = name[: -len("_glazed_terracotta")]
        if color in COLORS:
            return "glazed_terracotta", COLORS.index(color)
    return None


_SPECIAL_FALLBACK = {
    "copper_ore": (15, 0), "deepslate_copper_ore": (15, 0),
    "deepslate_iron_ore": (15, 0), "deepslate_gold_ore": (14, 0),
    "deepslate_redstone_ore": (73, 0), "deepslate_lapis_ore": (21, 0),
    "deepslate_diamond_ore": (56, 0), "deepslate_emerald_ore": (129, 0),
    "deepslate_coal_ore": (16, 0),
    "deepslate": (1, 0), "cobbled_deepslate": (4, 0), "polished_deepslate": (1, 0),
    "deepslate_bricks": (98, 0), "deepslate_tiles": (98, 0),
    "cracked_deepslate_bricks": (98, 0), "cracked_deepslate_tiles": (98, 0),
    "chiseled_deepslate": (1, 0),
    "copper_block": (42, 0), "cut_copper": (42, 0), "cut_copper_stairs": (42, 0),
    "cut_copper_slab": (42, 0), "oxidized_copper": (42, 0), "weathered_copper": (42, 0),
    "exposed_copper": (42, 0), "waxed_copper": (42, 0), "waxed_oxidized_copper": (42, 0),
    "waxed_weathered_copper": (42, 0), "waxed_exposed_copper": (42, 0),
    "raw_copper_block": (15, 0), "raw_iron_block": (15, 0), "raw_gold_block": (14, 0),
    "netherite_block": (42, 0), "ancient_debris": (42, 0),
    "crying_obsidian": (49, 0), "shroomlight": (89, 0),
    "soul_sand": (88, 0), "soul_soil": (3, 0), "basalt": (1, 0),
    "smooth_basalt": (1, 0), "blackstone": (1, 0), "polished_blackstone": (1, 0),
    "calcite": (1, 3), "tuff": (1, 0), "dripstone_block": (1, 0),
    "amethyst_block": (1, 0), "budding_amethyst": (1, 0),
    "moss_block": (2, 0), "moss_carpet": (31, 1),
    "azalea_leaves": (18, 0), "flowering_azalea_leaves": (18, 0),
    "cobbled_deepslate_wall": (139, 0), "blackstone_wall": (139, 0),
    "sandstone_wall": (139, 0), "deepslate_brick_wall": (139, 0),
    "kelp": (9, 0), "kelp_plant": (9, 0), "seagrass": (9, 0), "bubble_column": (9, 0),
    "tall_grass": (31, 1), "fern": (31, 2), "large_fern": (31, 3),
    "glow_lichen": (106, 0), "dried_kelp_block": (82, 0),
    "prismarine_bricks": (168, 2), "smooth_red_sandstone": (179, 0),
    "terracotta": (172, 0), "lodestone": (42, 0),
    "cartography_table": (58, 0), "smithing_table": (58, 0), "fletching_table": (58, 0),
    "loom": (58, 0), "lectern": (58, 0), "barrel": (54, 0), "smoker": (61, 0),
    "lit_smoker": (61, 0), "blast_furnace": (61, 0), "lit_blast_furnace": (61, 0),
    "grindstone": (1, 0), "stonecutter": (1, 0), "campfire": (1, 0),
    "composter": (54, 0), "beehive": (54, 0), "honey_block": (41, 0),
    "honeycomb_block": (41, 0), "target": (1, 0), "note_block": (25, 0),
}


def _legacy_block_impl(name, states):
    """(name, states) -> (旧版数字 ID, meta)。未知方块退回石头。"""
    n = name.split(":")[-1]
    states = states or {}

    if n in ("air", "cave_air", "void_air"):
        return 0, 0

    colored = _color_meta(n)
    if colored:
        base, meta = colored
        return blockmap.NAME_TO_ID.get(base, EXTRA_ID.get(base, 1)), meta

    # 木头家族
    for wood in WOODS:
        if n == f"{wood}_log":
            base, meta = _LOG_BASE[wood]
            axis = _as_int(states.get("pillar_axis", "y"))
            meta += {0: 0, 1: 4, 2: 8}.get(axis, 0)
            return blockmap.NAME_TO_ID.get(base, 17), meta
        if n == f"{wood}_wood":
            base, meta = _LOG_BASE[wood]
            return blockmap.NAME_TO_ID.get(base, 17), meta + 12
        if n == f"{wood}_planks":
            return blockmap.NAME_TO_ID.get("planks", 5), _PLANK_META[wood]
        if n == f"{wood}_leaves":
            base, meta = _LEAF_BASE[wood]
            return blockmap.NAME_TO_ID.get(base, 18), meta
        if n == f"{wood}_slab":
            base, meta = _SLAB_BASE[wood]
            if states.get("minecraft:vertical_half") == "top":
                meta |= 8
            return blockmap.NAME_TO_ID.get(base, 126), meta
        if n == f"{wood}_double_slab":
            base, meta = _SLAB_BASE[wood]
            return blockmap.NAME_TO_ID.get("double_wooden_slab", 125), meta

    # 石头变种
    if n in _STONE_META:
        return 1, _STONE_META[n]
    if n == "smooth_stone":
        return 1, 0

    # 台阶：上半砖加 8
    if n.endswith("_slab"):
        base = n[:-5]
        legacy = ALIAS.get(base + "_slab", base if base != "stone" else "stone_slab")
        if base in ("stone",):
            legacy = "stone_slab"
        if base in ("sandstone",):
            legacy = "sandstone"
        meta = 8 if states.get("minecraft:vertical_half") == "top" else 0
        return blockmap.NAME_TO_ID.get(legacy, 44), meta

    # 楼梯：weirdo_direction 0-3 + 上半 4
    if n.endswith("_stairs"):
        legacy = n
        direction = _as_int(states.get("weirdo_direction", 0))
        meta = direction & 3
        if states.get("upside_down_bit") or states.get("upside_down"):
            meta |= 4
        return blockmap.NAME_TO_ID.get(legacy, 53), meta

    # 水/岩浆：liquid_depth 0 是源，1-7 是流动
    if n in ("water", "flowing_water"):
        depth = _as_int(states.get("liquid_depth", 0))
        return 9, max(0, min(7, depth))
    if n in ("lava", "flowing_lava"):
        depth = _as_int(states.get("liquid_depth", 0))
        return 11, max(0, min(6, depth))

    # 雪层
    if n == "snow_layer":
        return 78, max(0, min(7, _as_int(states.get("height", 0))))

    # 直接查表 / 别名
    legacy = ALIAS.get(n, n)
    if legacy in blockmap.NAME_TO_ID:
        return blockmap.NAME_TO_ID[legacy], 0
    if legacy in EXTRA_ID:
        return EXTRA_ID[legacy], 0

    # 1.13+ 方块在 1.12 里的近似落点（不追求同名，只求地形颜色/材质接近）
    if n in _SPECIAL_FALLBACK:
        return _SPECIAL_FALLBACK[n]

    # 兜底：同族前缀（deepslate_bricks -> stonebrick、polished_* -> stone）
    for prefix, fallback in (
        ("deepslate", "stone"), ("blackstone", "stone"), ("tuff", "stone"),
        ("calcite", "stone"), ("dripstone", "stone"), ("copper", "stone"),
        ("polished_", "stone"), ("chiseled_", "stone"), ("cut_", "stone"),
        ("waxed_", "stone"), ("exposed_", "stone"), ("weathered_", "stone"),
        ("oxidized_", "stone"),
    ):
        if n.startswith(prefix):
            return blockmap.NAME_TO_ID.get(fallback, 1), 0

    return blockmap.legacy_id(legacy), 0


def legacy_block(name, states):
    """对外入口：保证旧版 ID 落在 0..255，超出的一律降级成石头。"""
    block_id, meta = _legacy_block_impl(name, states)
    if not (0 <= int(block_id) <= 255):
        block_id = 1
    return int(block_id), int(meta) & 0x0F


class RuntimeBlocks:
    """运行期方块表。线程内使用；所有 Endstone 调用都在主线程。"""

    def __init__(self, server, cache_path=None):
        self.server = server
        self.cache_path = Path(cache_path) if cache_path else None
        self.by_rid = {}
        self._legacy = {}
        self._dims = {}
        self._load_cache()
        self.preload_registry()

    # ------------------------------------------------------------------ 持久化
    def _load_cache(self):
        if not self.cache_path or not self.cache_path.exists():
            return
        try:
            raw = json.loads(self.cache_path.read_text(encoding="utf-8"))
            for rid, item in raw.items():
                name, states = item
                self.by_rid[int(rid)] = (name, dict(states or {}))
        except Exception:
            self.by_rid = {}

    def save_cache(self):
        if not self.cache_path:
            return
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            raw = {str(rid): [name, states] for rid, (name, states) in self.by_rid.items()}
            self.cache_path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    # ------------------------------------------------------------------ 注册表
    def preload_registry(self):
        try:
            from endstone.block import BlockType

            for bt in self.server.get_registry(BlockType):
                try:
                    bd = bt.create_block_data()
                    rid = int(bd.runtime_id) & 0xFFFFFFFF
                    self.by_rid.setdefault(rid, (bt.id, dict(bd.block_states)))
                except Exception:
                    continue
        except Exception:
            pass

    # ------------------------------------------------------------------ 世界采样
    def dimension(self, dim_id):
        name = DIM_NAMES.get(int(dim_id), "Overworld")
        dim = self._dims.get(name)
        if dim is None:
            try:
                dim = self.server.level.get_dimension(name)
            except Exception:
                dim = self.server.level.get_dimension("Overworld")
            self._dims[name] = dim
        return dim

    def resolve(self, dim_id, chunk_x, chunk_z, rid, lx, section, ly, lz):
        """用一个真实方块坐标反查 rid 的名字/状态；成功返回 True。"""
        rid = int(rid) & 0xFFFFFFFF
        if rid in self.by_rid:
            return True
        dim = self.dimension(dim_id)
        wx = chunk_x * 16 + lx
        wz = chunk_z * 16 + lz
        for base in (-64, 0):
            wy = base + section * 16 + ly
            try:
                block = dim.get_block_at(wx, wy, wz)
                data = block.data
                if (int(data.runtime_id) & 0xFFFFFFFF) == rid:
                    self.by_rid[rid] = (block.type, dict(data.block_states))
                    return True
            except Exception:
                continue
        return False

    def warmup_loaded(self, dim_id=0, max_chunks=9, y_min=-64, y_max=120):
        """扫描已加载区块，把真实方块的 (rid, name, states) 填进表。"""
        dim = self.dimension(dim_id)
        chunks = dim.loaded_chunks[:max_chunks]
        before = len(self.by_rid)
        for chunk in chunks:
            cx, cz = chunk.x, chunk.z
            for lx in range(16):
                for lz in range(16):
                    wx, wz = cx * 16 + lx, cz * 16 + lz
                    for y in range(y_min, y_max):
                        try:
                            block = dim.get_block_at(wx, y, wz)
                            data = block.data
                            rid = int(data.runtime_id) & 0xFFFFFFFF
                            if rid not in self.by_rid:
                                self.by_rid[rid] = (block.type, dict(data.block_states))
                        except Exception:
                            continue
        return {"chunks": len(chunks), "new": len(self.by_rid) - before, "total": len(self.by_rid)}

    # ------------------------------------------------------------------ 旧版映射
    def legacy(self, rid):
        rid = int(rid) & 0xFFFFFFFF
        if rid == 0:
            return 0, 0
        cached = self._legacy.get(rid)
        if cached is not None:
            return cached
        info = self.by_rid.get(rid)
        if info is None:
            return 1, 0
        value = legacy_block(*info)
        self._legacy[rid] = value
        return value

    def state116(self, rid):
        info = self.by_rid.get(int(rid) & 0xFFFFFFFF)
        if not info:
            return 5899
        key = str(info[0]).split(":")[-1]
        key = ALIAS.get(key, key)
        return int(_STATE116.get(key, 5899))

    def rid_to_state116(self):
        return {rid: self.state116(rid) for rid in self.by_rid}

    def state116_set(self):
        return {int(v) for v in _STATE116.values()}

    def rid_to_legacy(self):
        return {rid: self.legacy(rid)[0] for rid in self.by_rid}

    def stats(self):
        named = {info[0] for info in self.by_rid.values() if info}
        known = sum(1 for rid in self.by_rid if self.legacy(rid) != (1, 0))
        return {
            "rids": len(self.by_rid),
            "named": len(named),
            "legacy_known": known,
            "stone_fallback": len(self.by_rid) - known,
        }
