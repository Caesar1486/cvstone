"""子区块调色板编解码（v8，1.16+ 格式），用于地形跨版本重编码。"""

from ..primitives import Reader


def decode_v8(r, y_index=0):
    """解析一个 v8 子区块，返回 (层列表, 消耗字节数)。"""
    start = r.i
    version = r.u8()
    if version not in (8, 9):
        raise ValueError(f"只支持 v8/v9，收到 {version}")
    layers = r.u8()
    out = []
    for _ in range(layers):
        header = r.u8()
        runtime = header & 1
        multi = (header >> 1) & 1
        bits = r.u8()
        if multi:
            n = r.uvarint()
            palette = [r.i32() for _ in range(n)]
        else:
            n = 1
            palette = [r.i32()]
        words = r.uvarint()
        data = r.bytes(words * 4)
        out.append({"runtime": runtime, "bits": bits, "palette": palette, "data": data})
    return out, r.i - start


def encode_v1(blocks, meta, block_light=None, sky_light=None):
    """blocks: 4096 个方块 ID(0-255)，meta: 4096 个 0-15 值 -> v1 子区块字节。

    v1 子区块固定带两层光照：方块光 2048 字节 + 天空光 2048 字节。
    没有真实光照数据时，天空光填 15（全亮），避免旧客户端进服一片黑。
    """
    if len(blocks) != 4096 or len(meta) != 4096:
        raise ValueError("子区块必须是 4096 格")
    ids = bytearray(blocks)
    nib = bytearray(2048)
    for i, m in enumerate(meta):
        if m & 0x0F:
            nib[i >> 1] |= (m & 0x0F) << (4 if i & 1 else 0)
    block_light = bytes(2048) if block_light is None else bytes(block_light)
    sky_light = bytes([0xFF]) * 2048 if sky_light is None else bytes(sky_light)
    # v1 没有层数字段：版本字节后直接是 4096 方块 + 2048 meta + 两层光照
    return bytes([1]) + bytes(ids) + bytes(nib) + block_light + sky_light


def decode_v1(r):
    """解析 v1 子区块，返回 (blocks, meta)。"""
    version = r.u8()
    if version != 1:
        raise ValueError(f"不是 v1 子区块：{version}")
    blocks = list(r.bytes(4096))
    nib = r.bytes(2048)
    meta = [((nib[i >> 1] >> (4 if i & 1 else 0)) & 0x0F) for i in range(4096)]
    r.bytes(2048)  # block light
    r.bytes(2048)  # sky light
    return blocks, meta, 1


def _unpack(data, bits, count=4096):
    """从打包位流里取出 count 个索引。"""
    if bits == 0:
        return [0] * count
    per = 32 // bits
    mask = (1 << bits) - 1
    out = []
    for w in range(0, len(data), 4):
        word = int.from_bytes(data[w:w + 4], "little")
        for k in range(per):
            if len(out) >= count:
                break
            out.append((word >> (k * bits)) & mask)
    return out + [0] * (count - len(out))


def _index_pos(i):
    """4096 索引 -> (x, y, z)，Bedrock 顺序 x*256 + z*16 + y。"""
    x = i >> 8
    z = (i >> 4) & 0x0F
    y = i & 0x0F
    return x, y, z


def v8_to_v1(data, lookup=None, dim_id=0, chunk_x=0, chunk_z=0, rid_to_legacy=None,
             section_offset=0, section_limit=16):
    """把一列 v8 子区块数据转成 v1（旧版 1.12 格式）。

    lookup(rid, section, lx, ly, lz) -> (id, meta) 或 int；返回 None 表示查不到。
    lookup 为空时退回全石头（id=1）。
    """
    r = Reader(data)
    count = r.u8()
    out = bytearray([0])
    emitted = 0
    cache = {}
    for section in range(count):
        layers, _ = decode_v8(r)
        if section < section_offset or (section_limit is not None and section >= section_offset + section_limit):
            continue
        emitted += 1
        layer = layers[0] if layers else {"runtime": 1, "bits": 0, "palette": [0], "data": b""}
        idx = _unpack(layer["data"], layer["bits"])
        pal = layer["palette"] or [0]

        # 每个调色板项固定一个代表坐标，用于向 BDS 反查名字
        first_pos = {}
        for pos, pi in enumerate(idx):
            first_pos.setdefault(pi, pos)

        conv = []
        for pi, rid in enumerate(pal):
            rid = int(rid) & 0xFFFFFFFF
            if not layer["runtime"]:
                conv.append((rid & 0xFF, 0))
                continue
            ent = cache.get(rid)
            if ent is None and rid_to_legacy is not None and rid in rid_to_legacy:
                ent = rid_to_legacy[rid]
                if isinstance(ent, int):
                    ent = (ent, 0)
                cache[rid] = ent
            if ent is None:
                if lookup is not None:
                    pos = first_pos.get(pi, 0)
                    lx, ly, lz = _index_pos(pos)
                    try:
                        ent = lookup(rid, section, lx, ly, lz)
                    except Exception:
                        ent = None
                if ent is None:
                    ent = (1, 0)
                elif isinstance(ent, int):
                    ent = (ent, 0)
                cache[rid] = ent
            conv.append(ent)

        blocks = [conv[i][0] & 0xFF if i < len(conv) else 1 for i in idx]
        meta = [conv[i][1] & 0x0F if i < len(conv) else 0 for i in idx]
        chunk = encode_v1(blocks, meta)
        out += chunk  # 每个子区块自带 v1 版本字节
    out[0] = emitted
    tail = data[r.i:]
    if len(tail) < 256:
        tail = tail + bytes(256 - len(tail))
    out += tail[:256]  # 1.12 只认 256 字节生物群系
    return bytes(out)


def v8_to_v8_116(data, rid_to_state, fallback=5899):
    """把 1.26 的 v8 子区块调色板换成 1.16 的方块状态 ID。

    1.16.201 仍然使用 v8 子区块，但调色板里必须是它自己的 state id；
    这里只改调色板，索引位流和分层结构原样保留。
    """
    r = Reader(data)
    count = r.u8()
    out = bytearray([count])
    for _ in range(count):
        version = r.u8()
        layers_n = r.u8()
        if version not in (8, 9):
            raise ValueError(f"不支持的子区块版本 {version}")
        out.append(8 if version == 9 else version)
        out.append(layers_n)
        for _layer in range(layers_n):
            header = r.u8()
            runtime = header & 1
            multi = (header >> 1) & 1
            bits = r.u8()
            if multi:
                n = r.uvarint()
                pal = [r.i32() for _ in range(n)]
            else:
                pal = [r.i32()]
            words = r.uvarint()
            body = r.bytes(words * 4)
            out.append(header)
            out.append(bits)
            if runtime:
                mapped = [int(rid_to_state.get(int(v) & 0xFFFFFFFF, fallback)) & 0xFFFFFFFF for v in pal]
            else:
                mapped = [int(v) & 0xFFFFFFFF for v in pal]
            if multi:
                out += _uvarint(len(mapped))
            for v in mapped:
                out += int(v).to_bytes(4, 'little', signed=True)
            out += _uvarint(words)
            out += body
    tail = data[r.i:]
    if len(tail) < 256:
        tail = tail + bytes(256 - len(tail))
    out += tail[:256]
    return bytes(out)


def _uvarint(v):
    out = bytearray()
    v &= 0xFFFFFFFF
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)
