"""跨版本编解码用的读写原语。生成的序列化代码全部落在这层上。"""
import struct


class Reader:
    def __init__(self, buf: bytes):
        self.b = buf
        self.i = 0

    def _take(self, n):
        if self.i + n > len(self.b):
            raise EOFError("需要 %d 字节，剩余 %d" % (n, len(self.b) - self.i))
        v = self.b[self.i:self.i + n]
        self.i += n
        return v

    def u8(self): return self._take(1)[0]
    def i8(self): return struct.unpack("<b", self._take(1))[0]
    def bool(self): return self._take(1)[0] != 0
    def u16(self): return struct.unpack("<H", self._take(2))[0]
    def i16(self): return struct.unpack("<h", self._take(2))[0]
    def u32(self): return struct.unpack("<I", self._take(4))[0]
    def i32(self): return struct.unpack("<i", self._take(4))[0]
    def u64(self): return struct.unpack("<Q", self._take(8))[0]
    def i64(self): return struct.unpack("<q", self._take(8))[0]
    def f32(self): return struct.unpack("<f", self._take(4))[0]
    def f64(self): return struct.unpack("<d", self._take(8))[0]

    def uvarint(self):
        r, s = 0, 0
        while True:
            b = self._take(1)[0]
            r |= (b & 0x7F) << s
            if not b & 0x80:
                return r
            s += 7
            if s > 35:
                raise ValueError("varint 过长")

    def varint(self):
        v = self.uvarint()
        return (v >> 1) ^ -(v & 1)

    def uvarlong(self):
        r, s = 0, 0
        while True:
            b = self._take(1)[0]
            r |= (b & 0x7F) << s
            if not b & 0x80:
                return r
            s += 7
            if s > 70:
                raise ValueError("varlong 过长")

    def varlong(self):
        v = self.uvarlong()
        return (v >> 1) ^ -(v & 1)

    def varint64(self): return self.varlong()

    def string(self):
        n = self.uvarint()
        return self._take(n).decode("utf-8", "replace")

    def string_max(self, limit):
        n = self.uvarint()
        if n > limit:
            raise ValueError("字符串超长 %d > %d" % (n, limit))
        return self._take(n).decode("utf-8", "replace")

    def bytes(self, n): return self._take(n)

    def bytearray(self):
        return self._take(self.uvarint())

    def blockpos(self):
        # 1.16 的 y 是 unsigned varint；1.19+（含 1.26）改成 zigzag32。
        # 必须按 x → y → z 的顺序读，之前先算 y 会把三个值整体读错位。
        x = self.varint()
        y = self.varint() if getattr(self, "blockpos_version", 0) >= 527 else self.uvarint()
        z = self.varint()
        return (x, y, z)

    def vec3(self): return (self.f32(), self.f32(), self.f32())
    def vec2(self): return (self.f32(), self.f32())

    def uuid(self): return self._take(16)

    def nbt(self):
        """读 Bedrock 小端 NBT（无长度前缀），返回原始字节。"""
        start = self.i
        tag = self.u8()
        if tag == 0:
            return self.b[start:self.i]
        # 根 tag 有名字（Bedrock 网络 NBT 用 varint 长度）
        n = self.uvarint()
        self._take(n)
        self._nbt_body(tag, 0)
        return self.b[start:self.i]

    def _nbt_body(self, tag, depth):
        if depth > 64:
            raise ValueError("NBT 嵌套过深")
        if tag == 1: self._take(1)
        elif tag == 2: self._take(2)
        elif tag == 3: self._take(4)
        elif tag == 4: self._take(8)
        elif tag == 5: self._take(4)
        elif tag == 6: self._take(8)
        elif tag == 7:
            n = self.uvarint()
            self._take(n)
        elif tag == 8:
            n = self.uvarint()
            self._take(n)
        elif tag == 9:
            sub = self.u8()
            n = self.uvarint()
            for _ in range(n):
                self._nbt_body(sub, depth + 1)
        elif tag == 10:
            while True:
                sub = self.u8()
                if sub == 0:
                    break
                n = self.uvarint()
                self._take(n)
                self._nbt_body(sub, depth + 1)
        elif tag == 11:
            n = self.uvarint()
            self._take(n * 4)
        elif tag == 12:
            n = self.uvarint()
            self._take(n * 8)
        else:
            raise ValueError("未知 NBT tag %d" % tag)

    def array(self, fn, n=None):
        if isinstance(fn, str):
            name, fn = fn, getattr(self, fn)
        n = n if n is not None else self.uvarint()
        return [fn() for _ in range(n)]

    def optional(self, fn, default=None):
        return fn() if self.bool() else default

    def remaining(self):
        v = self.b[self.i:]
        self.i = len(self.b)
        return v


class Writer:
    def __init__(self):
        self.parts = []

    def getvalue(self): return b"".join(self.parts)

    def u8(self, v): self.parts.append(bytes([v & 0xFF]))
    def i8(self, v): self.parts.append(struct.pack("<b", v))
    def bool(self, v): self.parts.append(b"\x01" if v else b"\x00")
    def u16(self, v): self.parts.append(struct.pack("<H", v))
    def i16(self, v): self.parts.append(struct.pack("<h", v))
    def u32(self, v): self.parts.append(struct.pack("<I", v))
    def i32(self, v): self.parts.append(struct.pack("<i", v))
    def u64(self, v): self.parts.append(struct.pack("<Q", v))
    def i64(self, v): self.parts.append(struct.pack("<q", v))
    def f32(self, v): self.parts.append(struct.pack("<f", v))
    def f64(self, v): self.parts.append(struct.pack("<d", v))

    def uvarint(self, v):
        v &= 0xFFFFFFFF
        out = bytearray()
        while True:
            b = v & 0x7F
            v >>= 7
            out.append(b | (0x80 if v else 0))
            if not v:
                break
        self.parts.append(bytes(out))

    def varint(self, v): self.uvarint((v << 1) ^ (v >> 31))

    def uvarlong(self, v):
        v &= 0xFFFFFFFFFFFFFFFF
        out = bytearray()
        while True:
            b = v & 0x7F
            v >>= 7
            out.append(b | (0x80 if v else 0))
            if not v:
                break
        self.parts.append(bytes(out))

    def varlong(self, v): self.uvarlong((v << 1) ^ (v >> 63))
    def varint64(self, v): self.varlong(v)

    def string(self, s):
        b = s.encode("utf-8") if isinstance(s, str) else bytes(s)
        self.uvarint(len(b))
        self.parts.append(b)

    def string_max(self, s, limit):
        b = s.encode("utf-8") if isinstance(s, str) else bytes(s)
        if len(b) > limit:
            raise ValueError("字符串超长")
        self.string(s)

    def bytes(self, b): self.parts.append(bytes(b))
    def bytearray(self, b): self.uvarint(len(b)); self.parts.append(bytes(b))

    def blockpos(self, p):
        self.varint(p[0])
        if getattr(self, "blockpos_version", 0) >= 527:
            self.varint(p[1])
        else:
            self.uvarint(p[1])
        self.varint(p[2])
    def vec3(self, v): self.f32(v[0]); self.f32(v[1]); self.f32(v[2])
    def vec2(self, v): self.f32(v[0]); self.f32(v[1])
    def uuid(self, u): self.parts.append(bytes(u))
    def nbt(self, d): self.parts.append(bytes(d))

    def array(self, fn, items):
        if isinstance(fn, str):
            name, fn = fn, getattr(self, fn)
        self.uvarint(len(items))
        for it in items:
            fn(it)

    def optional(self, fn, value, default=None):
        if value is None:
            self.bool(False)
        else:
            self.bool(True)
            fn(value)
