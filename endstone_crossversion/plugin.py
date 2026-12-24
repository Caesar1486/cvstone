"""插件主体：配置、事件钩子、统计与命令。"""

import json
import time
import urllib.request
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from endstone import Player
from endstone.command import Command, CommandSender
from endstone.event import BlockBreakEvent, EventPriority, PacketReceiveEvent, PacketSendEvent, PlayerJoinEvent, event_handler
from endstone.inventory import ItemStack
from endstone.level import Location
from endstone.plugin import Plugin

from .blocks import RuntimeBlocks
from .codec import CODEC, MISS
from .config import Config
from .gateway import GatewayLauncher
from .primitives import Reader, Writer
from .schema.packets import REGISTRY, move_player_encode, start_game_header
from .translator import has_schema, packet_name, translate

REQUEST_NETWORK_SETTINGS = 193
LOGIN = 1


@dataclass
class Stats:
    packets_in: int = 0
    packets_out: int = 0
    translated_in: int = 0
    translated_out: int = 0
    dropped_in: int = 0
    dropped_out: int = 0
    passthrough_in: int = 0
    failures: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    per_protocol: dict[int, int] = field(default_factory=lambda: defaultdict(int))
    started_at: float = field(default_factory=time.time)

    def summary(self) -> str:
        secs = int(time.time() - self.started_at)
        lines = [
            f"运行 {secs}s | 收 {self.packets_in} 包(译 {self.translated_in}) | "
            f"发 {self.packets_out} 包(译 {self.translated_out}, 丢弃 {self.dropped_out})"
        ]
        if self.per_protocol:
            detail = ", ".join(f"{p}×{n}" for p, n in sorted(self.per_protocol.items()))
            lines.append(f"客户端协议: {detail}")
        if self.failures:
            top = sorted(self.failures.items(), key=lambda kv: -kv[1])[:5]
            lines.append("失败最多: " + ", ".join(f"{k}×{v}" for k, v in top))
        return "\n".join(lines)


class Bootstrap(Plugin):
    api_version = "0.11"
    prefix = "crossversion"
    description = "跨版本协议支持：把 1.21.20–1.26.70 的客户端翻译到当前服务端协议"
    authors = ["忧渊"]
    website = "https://github.com/Caesar1486"

    commands = {
        "xv": {
            "description": "查看跨版本状态",
            "usages": ["/xv", "/xv stats", "/xv on", "/xv off", "/xv reload", "/xv probe"],
            "permissions": ["crossversion.command.xv"],
        }
    }
    permissions = {
        "crossversion.command.xv": {
            "description": "使用 /xv 命令",
            "default": "op",
        }
    }

    def __init__(self) -> None:
        super().__init__()
        self.cfg = Config()
        self.stats = Stats()
        self.sessions: dict[str, int] = {}
        self._warned: set[tuple[int, int]] = set()
        self._unknown_log = None
        self._traffic_log = None
        self._traffic_count = 0
        self.blocks: RuntimeBlocks | None = None
        self._spawn: tuple[int, int, int] | None = None
        self._spawn_key: tuple[int, int] | None = None
        self._player_rids: dict[str, int] = {}
        self._gateway: GatewayLauncher | None = None

    # ---------------------------------------------------------------- 生命周期
    def on_enable(self) -> None:
        self._dig_start = {}
        self._unknown_log = self.data_folder / "unknown_packets.log"
        self._traffic_log = self.data_folder / "traffic.log"
        self.cfg = Config.load(self.data_folder / "config.toml")
        CODEC.configure(int(self.server.protocol_version))
        self.blocks = RuntimeBlocks(self.server, self.data_folder / "block_cache.json")
        self.level_info = {"level_id": "Bedrock level", "level_name": "Endstone Server", "spawn": (0, 64, 0)}
        try:
            level = self.server.level
            self.level_info["level_id"] = level.name
            self.level_info["level_name"] = level.name
            # 不在 on_enable 里遍历方块：会强制加载区块，曾导致 BDS 崩溃。
            # 真实 spawn 在首个 StartGame 发送时从服务端头部取 x/z，
            # y 用该列最高非空气方块现扫，避免写死坐标。
            pass
        except Exception:
            pass
        self.logger.info(f"方块表就绪：{self.blocks.stats()}")
        # 让出生点附近常驻加载，否则 StartGame 阶段 get_block_at 全是 air。
        def _load_spawn_area():
            try:
                ok = self.server.dispatch_command(self.server.command_sender, "tickingarea add -32 0 -80 0 0 0 cvspawn")
                self.logger.info(f"[spawn] tickingarea add -> {ok} level_time={self.server.level.time}")
            except Exception as exc:
                self.logger.info(f"[spawn] tickingarea 失败 {type(exc).__name__}: {exc}")
        self.server.scheduler.run_task(self, _load_spawn_area, delay=0)

        def _restore_test_hole():
            marker = self.data_folder / "dig_restore_done_v2"
            if marker.exists():
                return
            try:
                dim = self.blocks.dimension(0)
                plan = [(-25, 65, "minecraft:stone"), (-25, 66, "minecraft:stone"), (-25, 67, "minecraft:stone"),
                        (-25, 68, "minecraft:dirt"), (-25, 69, "minecraft:dirt"), (-25, 70, "minecraft:dirt"),
                        (-25, 71, "minecraft:grass_block"), (-24, 71, "minecraft:grass_block")]
                seen = []
                for x, y, t in plan:
                    blk = dim.get_block_at(x, y, -68)
                    before = str(blk.type)
                    blk.set_type(t)
                    seen.append(f"({x},{y}) {before}->{dim.get_block_at(x, y, -68).type}")
                marker.write_text("ok", encoding="utf-8")
                self.logger.info("[dig] 已回填测试挖出的出生点方块: " + ", ".join(seen))
            except Exception as exc:
                self.logger.info(f"[dig] 回填失败 {type(exc).__name__}: {exc}")
        self.server.scheduler.run_task(self, _restore_test_hole, delay=400)

        try:
            import os
            from .pack_install import install
            root = os.environ.get("CROSSVERSION_SERVER_ROOT")
            if root:
                packs = install(root)
                if packs:
                    self._log(f"资源包已同步 {len(packs)} 个")
        except Exception:
            pass
        self.register_events(self)
        if self.cfg.gateway_auto_launch:
            try:
                upstream_port = int(getattr(self.server, "port", 19132) or 19132)
                self._gateway = GatewayLauncher(self.data_folder, self.logger.info, upstream_port, self.cfg)
                self._gateway.start_async()
            except Exception as exc:
                self.logger.info(f"内置网关初始化失败 {type(exc).__name__}: {exc}")
        self.logger.info(
            f"CrossVersion 已启用：服务端 {self.server.minecraft_version}"
            f"（协议 {self.server.protocol_version} / 翻译目标 {CODEC.server_protocol}），"
            f"支持 {self.cfg.min_protocol}–{self.cfg.max_protocol}，模式 {self.cfg.mode}"
        )
        if self.cfg.mode == "monitor":
            self.logger.info("当前为 monitor 模式：只统计，不改包")

    def on_disable(self) -> None:
        if self._gateway is not None:
            try:
                self._gateway.stop()
            except Exception:
                pass
            self._gateway = None
        self.logger.info("CrossVersion 已卸载")

    # ---------------------------------------------------------------- 事件
    @event_handler(priority=EventPriority.MONITOR)
    def on_player_join(self, event: PlayerJoinEvent) -> None:
        try:
            self.logger.info(f"[join] {event.player.name} location={event.player.location} pos={getattr(event.player, 'position', None)}")
        except Exception as exc:
            self.logger.info(f"[join] 位置读取失败 {type(exc).__name__}: {exc}")
        if self.blocks is None:
            return
        plugin = self

        def run() -> None:
            try:
                dim = plugin.blocks.dimension(0)
                stats = plugin.blocks.warmup_loaded(0, max_chunks=9)
                plugin.blocks.save_cache()
                samples = list(plugin.blocks.by_rid.items())[:12]
                plugin.logger.info(f"[palette] 区块预热 {stats}")
                for rid, (name, states) in samples:
                    plugin.logger.info(f"[palette] {rid} 0x{rid & 0xFFFFFFFF:08x} {name} {states}")
            except Exception as exc:
                plugin.logger.info(f"[palette] 预热失败 {type(exc).__name__}: {exc}")

        self.server.scheduler.run_task(self, run, delay=60)

    # ---------------------------------------------------------------- 命令
    def on_command(self, sender: CommandSender, command: Command, args: list[str]) -> bool:  # type: ignore[override]
        sub = args[0].lower() if args else "stats"
        if sub == "on":
            self.cfg.mode = "translate"
            self.cfg.save(self.data_folder / "config.toml")
            sender.send_message("§aCrossVersion 已切换为 translate 模式")
        elif sub == "off":
            self.cfg.mode = "monitor"
            self.cfg.save(self.data_folder / "config.toml")
            sender.send_message("§eCrossVersion 已切换为 monitor 模式（只统计）")
        elif sub == "reload":
            self.cfg = Config.load(self.data_folder / "config.toml")
            sender.send_message("§a配置已重载")
        elif sub == "probe":
            sender.send_message("§7正在强制加载出生点区块并采样...")
            try:
                self.server.dispatch_command(self.server.command_sender, "tickingarea add 0 0 0 0 0 0")
            except Exception as exc:
                self.logger.info(f"[probe] tickingarea 失败 {exc}")
            plugin = self

            def run() -> None:
                try:
                    dim = plugin.blocks.dimension(0)
                    chunks = dim.loaded_chunks
                    plugin.logger.info(f"[probe] loaded_chunks={len(chunks)}")
                    chunk = next((c for c in chunks if c.x == 0 and c.z == 0), None)
                    if chunk is None:
                        plugin.logger.info("[probe] 区块 0,0 尚未加载")
                        return
                    seen = {}
                    for lx in range(16):
                        for lz in range(16):
                            for y in range(-64, 121):
                                b = dim.get_block_at(lx, y, lz)
                                rid = int(b.data.runtime_id) & 0xFFFFFFFF
                                if rid not in seen:
                                    seen[rid] = (b.type, dict(b.data.block_states), lx, y, lz)
                    known = sum(1 for rid in seen if rid in plugin.blocks.by_rid)
                    resolved = 0
                    for rid, (name, states, lx, y, lz) in seen.items():
                        if plugin.blocks.resolve(0, 0, 0, rid, lx, (y + 64) // 16, (y + 64) % 16, lz):
                            resolved += 1
                    plugin.blocks.save_cache()
                    plugin.logger.info(f"[probe] 方块种类={len(seen)} 预载已知={known} 反查成功={resolved} 总表={len(plugin.blocks.by_rid)}")
                    for rid, (name, states, lx, y, lz) in list(seen.items())[:20]:
                        plugin.logger.info(f"[probe] {rid} 0x{rid:08x} {name} {states} @{lx},{y},{lz} -> {plugin.blocks.legacy(rid)}")
                except Exception as exc:
                    plugin.logger.info(f"[probe] 失败 {type(exc).__name__}: {exc}")

            self.server.scheduler.run_task(self, run, delay=100)
        for line in self.stats.summary().splitlines():
            sender.send_message("§7" + line)
        return True

    # ---------------------------------------------------------------- 会话跟踪
    CLIENT_VERSIONS = {
        291: "1.7.0", 313: "1.9.0", 332: "1.10.0", 340: "1.11.0", 354: "1.11.0",
        361: "1.12.0", 388: "1.13.0", 389: "1.13.0", 390: "1.13.0", 407: "1.16.0",
        408: "1.16.0", 419: "1.16.100", 422: "1.16.201", 431: "1.16.210", 440: "1.16.220",
        554: "1.19.30", 712: "1.21.20", 2225: "1.26.65", 2259: "1.26.70",
    }

    def _gateway_protocol(self, address: str) -> int | None:
        base = getattr(self.cfg, "gateway_meta_url", "")
        if not base:
            return None
        port = address.rsplit(":", 1)[-1]
        try:
            with urllib.request.urlopen(f"{base}/session?port={port}", timeout=0.25) as resp:
                data = json.loads(resp.read().decode())
            protocol = int(data.get("protocol") or 0)
            if protocol:
                self.logger.info(f"[gateway] {address} 原始协议 {protocol}（RakNet {data.get('raknet')}）")
                return protocol
        except Exception as exc:  # noqa: BLE001
            self.logger.debug(f"网关元数据查询失败: {exc}")
        return None

    def _client_version(self, protocol: int) -> str:
        return self.CLIENT_VERSIONS.get(int(protocol), "1.16.201")

    def _traffic(self, protocol: int, packet_id: int, name: str | None, size: int, action: str) -> None:
        if self._traffic_log is None or self._traffic_count > 600:
            return
        self._traffic_count += 1
        line = f"{protocol}\t{packet_id}\t{name or '?'}\t{size}\t{action}"
        try:
            with open(self._traffic_log, "a", encoding="utf-8") as fp:
                fp.write(line + "\n")
        except Exception:
            pass
        if self._traffic_count <= 80:
            self.logger.info(f"[traffic] {line}")

    def _remember(self, address: str, protocol: int, player: Player | None) -> None:
        if protocol and self.cfg.min_protocol <= protocol <= self.cfg.max_protocol:
            if address not in self.sessions:
                self._traffic_count = 0
                self.logger.info(f"[session] {address} 客户端协议 {protocol}（{self._client_version(protocol)}）")
            self.sessions[address] = protocol
            self.stats.per_protocol[protocol] += 1

    def _note_unknown(self, protocol: int, packet_id: int) -> None:
        key = (protocol, packet_id)
        if key in self._warned:
            return
        self._warned.add(key)
        if self._unknown_log is None:
            return
        try:
            with open(self._unknown_log, "a", encoding="utf-8") as fp:
                fp.write(f"{protocol}\t{packet_id}\n")
        except Exception:
            pass

    def _warn_once(self, protocol: int, packet_id: int, reason: str) -> None:
        key = (protocol, packet_id)
        if key in self._warned or not self.cfg.log_unknown:
            return
        self._warned.add(key)
        self.logger.warning(
            f"协议 {protocol} 的包 {packet_id} 无法转换（{reason}），后续同项不再提示"
        )

    # ---------------------------------------------------------------- 收包
    @event_handler(priority=EventPriority.LOWEST)
    def on_packet_receive(self, event: PacketReceiveEvent) -> None:
        if not self.cfg.enabled:
            return
        self.stats.packets_in += 1
        address = str(event.address)
        payload = event.payload
        packet_id = event.packet_id

        if packet_id == REQUEST_NETWORK_SETTINGS:
            try:
                obj = CODEC.decode(CODEC.server_protocol, CODEC.server_class(packet_id), payload)
                client_protocol = int(obj.client_network_version)
                original = self._gateway_protocol(address)
                if original:
                    client_protocol = original
                self.logger.info(f"[request_network_settings] 原始头={payload[:8].hex()} 解出协议={client_protocol} 长度={len(payload)}")
                self._remember(address, client_protocol, event.player)
                self._traffic(client_protocol, packet_id, "RequestNetworkSettingsPacket", len(payload), "in-login")
                if client_protocol != CODEC.server_protocol and self.cfg.mode == "translate":
                    obj.client_network_version = CODEC.server_protocol
                    event.payload = CODEC.encode(CODEC.server_protocol, obj)
                    self.stats.translated_in += 1
            except Exception as exc:  # noqa: BLE001
                self.logger.debug(f"解析 RequestNetworkSettings 失败: {exc}")
            return

        if packet_id == LOGIN:
            try:
                obj = CODEC.decode(CODEC.server_protocol, CODEC.server_class(packet_id), payload)
                client_protocol = int(obj.client_network_version)
                original = self._gateway_protocol(address)
                if original:
                    client_protocol = original
                self.logger.info(f"[login] 原始头={payload[:8].hex()} 解出协议={client_protocol} 长度={len(payload)}")
                self._remember(address, client_protocol, event.player)
                self._traffic(client_protocol, packet_id, "LoginPacket", len(payload), "in-login")
                if not original and client_protocol != CODEC.server_protocol and self.cfg.mode == "translate":
                    obj.client_network_version = CODEC.server_protocol
                    event.payload = CODEC.encode(CODEC.server_protocol, obj)
                    self.stats.translated_in += 1
            except Exception as exc:  # noqa: BLE001
                self.logger.debug(f"解析 Login 失败: {exc}")
            return

        protocol = self.sessions.get(address)
        if protocol is None or protocol == CODEC.server_protocol:
            return
        if self.cfg.mode != "translate":
            return
        # 网关已把 1.16 的 move_player/player_action 换成 1.26 的 PlayerAuthInput，
        # 这个包是 1.26 结构，不能再按 422 schema 解一遍；直接放给 BDS。
        if packet_id == 144:
            self._traffic(protocol, packet_id, "PlayerAuthInputPacket", len(payload), "in-gateway-auth")
            # 1.26 服务端不接受旧客户端转上来的方块动作（实测 PlayerAction 与 AuthInput
            # block_action 都不会落方块），由网关层把动作交给这里执行，保证旧客户端能挖。
            try:
                self._handle_gateway_auth(payload, address)
            except Exception as exc:  # noqa: BLE001
                self.logger.info(f"[dig] AuthInput 解析失败 {type(exc).__name__}: {exc}")
            return
        name = packet_name(packet_id, protocol)
        if name is not None and has_schema(name):
            result = translate(
                payload, protocol, CODEC.server_protocol, name,
                {"blocks": self.blocks, "info": self.level_info},
            )
        else:
            result = None
            if name is None:
                self._note_unknown(protocol, packet_id)
        if result is None:
            self.stats.failures[f"in:{packet_id}"] += 1
            self._warn_once(protocol, packet_id, "升级失败")
            if protocol < 431 and packet_id != 4:
                event.cancel()
                self.stats.dropped_in += 1
                self._traffic(protocol, packet_id, name, len(payload), "in-fail-drop")
            elif not self.cfg.passthrough_on_error:
                event.cancel()
                self._traffic(protocol, packet_id, name, len(payload), "in-fail-drop")
            else:
                self.stats.passthrough_in += 1
                self._traffic(protocol, packet_id, name, len(payload), "in-fail-pass")
            return
        if result is not payload:
            event.payload = result
            self.stats.translated_in += 1
            self._traffic(protocol, packet_id, name, len(result), "in-trans")
        else:
            self._traffic(protocol, packet_id, name, len(payload), "in-pass")

    # ---------------------------------------------------------------- 网关挖掘
    def _handle_gateway_auth(self, payload: bytes, address: str) -> None:
        """解析网关合成的 1.26 PlayerAuthInput，只取 block_action 部分执行。"""
        r = Reader(payload)
        r.f32(); r.f32()                      # pitch / yaw
        r.f32(); r.f32(); r.f32()             # position
        r.f32(); r.f32()                      # move_vector
        r.f32()                               # head_yaw
        n = r.uvarint()
        for _ in range(n):
            r.varint()
        r.uvarint()                           # input_mode
        r.uvarint()                           # play_mode
        r.varint()                            # interaction_model
        r.f32(); r.f32()                      # interact_rotation
        tick = r.uvarlong()
        r.f32(); r.f32(); r.f32()             # delta
        if r.u8() != 0 or r.u8() != 0:        # transaction / item_stack_request
            return
        if r.u8() != 1:                       # block_action 不存在
            return
        count = r.uvarint()
        actions = []
        for _ in range(count):
            act = r.varint()
            x = r.varint(); y = r.varint(); z = r.varint()
            face = r.varint()
            actions.append((act, x, y, z, face))
        for act, x, y, z, face in actions:
            pos = self._resolve_block_pos(address, x, y, z)
            if act == 0:
                self._dig_start[address] = (pos[0], pos[1], pos[2], tick)
                self.logger.info(f"[dig] start {address} {pos} face={face} tick={tick}")
            elif act == 2:
                start = self._dig_start.pop(address, None)
                if start and (start[0], start[1], start[2]) == pos:
                    self._dig_break(address, pos[0], pos[1], pos[2], tick - start[3])
                else:
                    self.logger.info(f"[dig] stop 与 start 不匹配 {pos}，忽略")
            elif act == 1:
                self._dig_start.pop(address, None)

    def _player_server_pos(self, address: str):
        """玩家在服务端坐标系里的位置；旧客户端位置未生效时退回真实出生点。"""
        player = self._player_for_address(address)
        if player is not None:
            loc = player.location
            if abs(loc.y) <= 1000:
                return (loc.x, loc.y, loc.z)
        if self._spawn:
            sx, sy, sz = self._spawn
            return (sx + 0.5, sy, sz + 0.5)
        return None

    def _resolve_block_pos(self, address: str, x: int, y: int, z: int):
        """方块坐标可能是客户端坐标（1.16 = 服务端 + 64），也可能已经是服务端坐标。

        两套都算一遍距离，取离玩家近的那个：真机发的是客户端坐标，会减 64；
        测试工具直接发服务端坐标，则原样保留。
        """
        candidates = [(x, y, z)]
        if -64 <= y - 64 <= 319:
            candidates.append((x, y - 64, z))
        pos = self._player_server_pos(address)
        if pos is None:
            return candidates[0]
        px, py, pz = pos

        def dist(c):
            dx = c[0] + 0.5 - px; dy = c[1] + 0.5 - py; dz = c[2] + 0.5 - pz
            return dx * dx + dy * dy + dz * dz

        return min(candidates, key=dist)

    def _dig_break(self, address: str, x: int, y: int, z: int, ticks: int) -> None:
        pos = self._player_server_pos(address)
        if pos is None:
            self.logger.info(f"[dig] 找不到玩家 {address}，忽略")
            return
        loc = type("L", (), {"x": pos[0], "y": pos[1], "z": pos[2]})()
        dx = loc.x - (x + 0.5); dy = loc.y - (y + 0.5); dz = loc.z - (z + 0.5)
        if dx * dx + dy * dy + dz * dz > 36.0:
            self.logger.info(f"[dig] 距离过远 ({x},{y},{z}) 玩家=({loc.x:.1f},{loc.y:.1f},{loc.z:.1f})")
            return
        dim = self.blocks.dimension(0)
        block = dim.get_block_at(x, y, z)
        btype = str(block.type)
        if btype.endswith("air") or btype.endswith("bedrock"):
            self.logger.info(f"[dig] 目标不可破坏 {btype} @({x},{y},{z})")
            return
        block.set_type("minecraft:air")
        try:
            dim.drop_item(Location(dim, x + 0.5, y + 0.5, z + 0.5), ItemStack(btype))
        except Exception as exc:  # noqa: BLE001
            self.logger.info(f"[dig] 掉落物失败 {type(exc).__name__}: {exc}")
        self.logger.info(f"[dig] 破坏 {btype} @({x},{y},{z}) by {address} {ticks} tick")

    @event_handler
    def on_block_break_diag(self, event: BlockBreakEvent) -> None:
        try:
            b = event.block
            name = event.player.name if event.player else "?"
            self.logger.info(f"[diag] 方块破坏 {b.type} @({b.x},{b.y},{b.z}) by {name}")
        except Exception:
            pass

    # ---------------------------------------------------------------- 真实出生点
    def _sync_spawn_from_start_game(self, payload: bytes, address: str) -> None:
        """StartGame 的 x/z 用服务端真实值，y 用该列最高非空气方块现扫。"""
        self.logger.info("[spawn] 进入 spawn 同步")
        try:
            h = start_game_header(payload)
            try:
                self.level_info["tick"] = int(self.server.level.time)
            except Exception:
                self.level_info["tick"] = 0
            x = int(h["pos"][0] // 1)
            z = int(h["pos"][2] // 1)
            key = (x, z)
            if self.blocks is None:
                return
            dim = self.blocks.dimension(0)
            ground = None
            hy = int(dim.get_highest_block_y_at(x, z))
            candidates = [hy] + list(range(hy - 1, -65, -1))
            for y in candidates:
                block = dim.get_block_at(x, y, z)
                name = str(getattr(block, "type", "")).split(":")[-1].lower()
                if name not in ("air", "cave_air", "void_air"):
                    ground = y
                    break
            if ground is None:
                return
            spawn = (x, ground + 1, z)
            self._spawn = spawn
            self._spawn_key = key
            self.level_info["spawn"] = spawn
            self.logger.info(f"[spawn] 服务端 x/z=({x},{z}) 地面 y={ground} -> 1.16 脚部 y={ground + 65} spawn={spawn} tick={self.level_info['tick']}")
        except Exception as exc:
            self.logger.info(f"[spawn] 扫描失败 {type(exc).__name__}: {exc}")

    def _player_for_address(self, address: str) -> Player | None:
        try:
            for player in self.server.online_players:
                if str(player.address) == address:
                    return player
        except Exception:
            pass
        return None

    def _translate_player_location(self, event: PacketSendEvent, address: str) -> bool:
        """1.26 的 player_location（SetPlayerPosition）-> 1.16 MovePlayer(19)。"""
        try:
            r = Reader(event.payload)
            eid = r.varlong()
            typ = r.varint()
            r.varint()
            if typ != 0:
                return True
            pos = r.vec3()
            rid = self._player_rids.get(address)
            if rid is None:
                rid = abs(int(eid)) & 0x7FFFFFFF
            obj = {
                "rid": rid, "pos": pos, "rot": (0.0, 0.0, 0.0), "mode": 2,
                "on_ground": False, "riding": 0, "teleport_cause": 3, "entity_type": 0,
                "tick": 0,
            }
            w = Writer()
            move_player_encode(w, obj, 422)
            player = self._player_for_address(address)
            if player is None:
                return False
            player.send_packet(19, w.getvalue())
            self.logger.info(f"[move] player_location -> MovePlayer(19) pos={pos} rid={rid}")
            self._traffic(protocol=422, packet_id=326, name="PlayerLocationPacket", size=len(event.payload), action="to-move-player")
            return True
        except Exception as exc:
            self.logger.info(f"[move] player_location 转 MovePlayer 失败：{type(exc).__name__}: {exc}")
            return False

    # ---------------------------------------------------------------- 发包
    @event_handler(priority=EventPriority.LOWEST)
    def on_packet_send(self, event: PacketSendEvent) -> None:
        if not self.cfg.enabled:
            return
        self.stats.packets_out += 1
        address = str(event.address)
        protocol = self.sessions.get(address)
        if protocol is None or protocol == CODEC.server_protocol:
            return
        if self.cfg.mode != "translate":
            return
        # 1.26 的 player_location 是独立的 SetPlayerPosition 包，ID 326 没有 1.16 对应包；
        # 必须手工改写成 1.16 的 MovePlayer(19)，不能只换 payload。
        if protocol < 431 and event.packet_id == 326:
            if self._translate_player_location(event, address):
                event.cancel()
            return
        name = packet_name(event.packet_id, protocol)
        size = len(event.payload)
        if event.packet_id == 11:
            self.logger.info(f"[spawn] 收到 StartGame 原始包 {len(event.payload)} 字节，开始同步真实 spawn")
            try:
                h = start_game_header(event.payload)
                self._player_rids[address] = int(h["rid"])
            except Exception:
                pass
            self._sync_spawn_from_start_game(event.payload, address)
        if name == "DisconnectPacket":
            try:
                info = REGISTRY["DisconnectPacket"]["decode"](Reader(event.payload), CODEC.server_protocol)
                self.logger.info(f"[disconnect] 协议 {protocol} 服务端断开：{info}")
            except Exception:
                pass
        if name is None:
            self._note_unknown(protocol, event.packet_id)
            if protocol < 431 and self.cfg.drop_unsupported and event.packet_id not in (3, 4):
                event.cancel()
                self.stats.dropped_out += 1
                self._traffic(protocol, event.packet_id, None, size, "drop-unknown")
            else:
                self._traffic(protocol, event.packet_id, None, size, "pass-unknown")
            return
        if not has_schema(name):
            self._traffic(protocol, event.packet_id, name, size, "no-schema-pass")
            return
        info = dict(self.level_info)
        info["version"] = self._client_version(protocol)
        result = translate(
            event.payload, CODEC.server_protocol, protocol, name,
            {"blocks": self.blocks, "info": info} if self.blocks is not None else None,
        )
        if result is None:
            self.stats.failures[f"out:{event.packet_id}"] += 1
            self._warn_once(protocol, event.packet_id, "降级失败")
            if self.cfg.drop_unsupported:
                event.cancel()
                self.stats.dropped_out += 1
                self._traffic(protocol, event.packet_id, name, size, "fail-drop")
            else:
                self._traffic(protocol, event.packet_id, name, size, "fail-pass")
            return
        if result is not event.payload:
            event.payload = result
            self.stats.translated_out += 1
            self._traffic(protocol, event.packet_id, name, len(result), "trans")
            if name == "StartGamePacket":
                self.logger.info(f"[crossversion] 已向协议 {protocol} 发送 StartGame 合成包（{len(result)} 字节）")
            elif name == "LevelChunkPacket":
                self.logger.info(f"[crossversion] 已向协议 {protocol} 发送区块包（{len(result)} 字节）")
        else:
            self._traffic(protocol, event.packet_id, name, size, "pass")
