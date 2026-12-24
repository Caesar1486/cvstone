"""用 BDS 的真实方块数据生成 1.16.201 可读的 v8 区块。

不依赖 1.26 区块负载的内部布局：每个 16x16 列向服务端查询最高非空气方块，
取表层及以下 3 格真实方块，再向下补石头。生成的是服务端真实地表，不是随机造假。
"""
from __future__ import annotations

AIR_116 = 134
STONE_116 = 5899
BIOME_PLAINS = 1
SECTION_COUNT = 16


def _pack_indices(indices, bits):
    """按 1.16 v8 的 32 位字内打包：每个字放 32//bits 个索引，不足补 0。

    不能用连续位流：v8 的 _unpack 每 32 位重新对齐，连续位流会产生斜纹。
    """
    if bits == 0:
        return b""
    per = 32 // bits
    mask = (1 << bits) - 1
    out = bytearray()
    values = list(indices)
    for start in range(0, len(values), per):
        word = 0
        for k, value in enumerate(values[start:start + per]):
            word |= (int(value) & mask) << (k * bits)
        out += (word & 0xFFFFFFFF).to_bytes(4, "little")
    return bytes(out)

def _encode_section(states):
    """states: 4096 个 1.16 state id，索引顺序 x*256+z*16+y。"""
    palette = []
    index = {}
    for value in states:
        value = int(value) & 0xFFFFFFFF
        if value not in index:
            index[value] = len(palette)
            palette.append(value)
    if len(palette) == 1:
        bits = 0
        header = 1  # runtime=1, multi=0
        words = b""
        out = bytearray([8, 1, header, bits])
        out += palette[0].to_bytes(4, "little", signed=True)
        out += b"\x00"
        return bytes(out)
    bits = max(1, (len(palette) - 1).bit_length())
    header = 3  # runtime=1, multi=1
    data = _pack_indices([index[int(v) & 0xFFFFFFFF] for v in states], bits)
    out = bytearray([8, 1, header, bits])
    out += _uvarint(len(palette))
    for value in palette:
        out += int(value).to_bytes(4, "little", signed=True)
    out += _uvarint(len(data) // 4)
    out += data
    return bytes(out)


def build_real_chunk_116(blocks, dim_id, cx, cz):
    """blocks: RuntimeBlocks；返回 (payload, 统计)。

    BDS 世界 y=-64..319 映射到 1.16 的 y=0..255：
    y_bds=-64 -> y=0，y_bds=191 -> y=255。只取前 256 格，超出裁掉。
    """
    dim = blocks.dimension(dim_id)
    sections = [[AIR_116] * 4096 for _ in range(SECTION_COUNT)]
    columns = 0
    surface_blocks = 0

    for lx in range(16):
        for lz in range(16):
            wx = cx * 16 + lx
            wz = cz * 16 + lz
            try:
                top = dim.get_highest_block_at(wx, wz)
                top_y = int(getattr(top, "y", -64))
            except Exception:
                top_y = -64
            top_y = max(-64, min(191, top_y))
            columns += 1

            # 表层向下 4 格用真实方块
            for dy in range(8):
                by = top_y - dy
                if by < -64:
                    continue
                my = by + 64
                if not (0 <= my < 256):
                    continue
                try:
                    block = dim.get_block_at(wx, by, wz)
                    sid = blocks.state116(int(block.data.runtime_id) & 0xFFFFFFFF)
                except Exception:
                    sid = STONE_116
                sec, yy = divmod(my, 16)
                idx = lx * 256 + lz * 16 + yy
                sections[sec][idx] = sid
                surface_blocks += 1

            # 更深处补石头，保证玩家不会掉进空气
            for my in range(0, max(0, top_y - 7 + 64)):
                sec, yy = divmod(my, 16)
                idx = lx * 256 + lz * 16 + yy
                if sections[sec][idx] == AIR_116:
                    sections[sec][idx] = STONE_116

    payload = bytearray([SECTION_COUNT])
    for states in sections:
        payload += _encode_section(states)
    payload += bytes([BIOME_PLAINS]) * 256
    return bytes(payload), {"columns": columns, "surface_blocks": surface_blocks}


def _uvarint(v):
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)
