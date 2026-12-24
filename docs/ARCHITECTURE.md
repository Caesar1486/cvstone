# 架构

插件的职责只有一件事：让 BDS 认为对面是 1.26 客户端。整个链路里有两个处理层：

```
1.16.201 客户端（RakNet 10 / 协议 422）
        │  连 19140
        ▼
crossversion-raknet-gateway（Node）
  · RakNet 10 ↔ 11
  · 1.16 的 player_action → 1.26 的 PlayerAuthInput（挖掘合成）
  · 把上游 Login 的 protocol_version 写成 422
        │  连 127.0.0.1:19132（1.26 客户端）
        ▼
BDS 1.26.65 + Endstone 0.11.16 + 本插件（422 ⇄ 2225）
        ▲
        │  直连 19132（原生协议，不经过任何翻译）
1.26 客户端
```

网关不用手动部署：插件启用时 `gateway.py` 会从网关仓库的 Release 下载源码、`npm install`，写一份
`plugins/crossversion/gateway/config.json`，在 `listen_port`（默认 19140）起 `node proxy.js`；
卸载插件时停掉。`upstream_port` 取服务端自己的端口（默认 19132）。

## 会话识别

- `on_packet_receive` 在 `LOWEST` 优先级收到原始包。`RequestNetworkSettingsPacket(193)` 与
  `LoginPacket(1)` 里的 `client_network_version` 被记到 `sessions[address]`。
- 网关会把 Login 的协议号写成 422，所以插件看到的就是 1.16.201（422）。
- `sessions[address] == CODEC.server_protocol` 或不在 `[min_protocol, max_protocol]` 时直接放行，不碰包。
- 可选的 `[gateway] meta_url` 会在 `{meta_url}/session?port=<本地端口>` 问网关原始协议；
  留空不影响 1.16 链路。

## 收包（客户端 → 服务端）

`on_packet_receive` → `translator.translate(payload, src, dst, name, ctx)`：

1. 按包名查 `schema/packets.py` 的 `REGISTRY`，取该包的 `decode(r, ver)` / `encode(w, obj, ver)`；
2. 用 `src` 版本的语义解码出 dict，按字段名对齐到 `dst` 版本再编码；
3. 个别包有额外处理：
   - `LevelChunkPacket`：1.26 的 v9 子区块格式 → 1.16 的 v8（`schema/levelchunk.py`），
     数据不足时用 `terrain.build_real_chunk_116` 按 BDS 真实方块重建；
   - `AddItemEntityPacket`：1.26 的 `ItemV4` 网络 ID 是哈希，换算回 1.16 的数值 ID（`NAME_TO_ID`）；
   - `UpdateBlockPacket`：把 1.26 的块状态换回 1.16 state ID；
   - 1.26 的 `PlayerAuthInput(144)` 直接放行给 BDS，但会读其中的 `block_action` 交给 dig 流程（见下）。

失败策略看配置：`passthrough_on_error=true` 放行原包，`drop_unsupported=true` 时不可翻译的下行包直接丢弃。

## 发包（服务端 → 客户端）

`on_packet_send`：

- `name = packet_name(packet_id, 协议)` 按**客户端协议**的包名表查名（包 ID 全局一致，只追加不改号）；
- 有 schema 的包走 `translate(payload, server_protocol, client_protocol, name, ctx)`；
- 1.16 特例：
  - `StartGame(11)` → `start_game_419`（419/422 不带方块调色板，由同名方块表补）；
  - `ResourcePacksInfo` / `ResourcePackStack` → 422 的结构；
  - 1.26 的 `player_location(326)` 在 1.16 没有对应包，改写成 `MovePlayer(19)`；
  - 无 schema 的包在 1.16 上丢弃（`drop_unsupported`），避免把 2225 的结构塞给旧客户端。

## 方块表

`blocks.py` 维护 `runtime_id → (name, states)`：

- 数据源优先级：Endstone 的 BlockType 注册表 → 已加载区块的实际采样（BDS 自己给出的
  `(runtime_id, name, states)`）→ 落盘 `block_cache.json`；
- 需要旧版方块 ID 时查 `schema/legacy_ids.py` 的 `NAME_TO_ID` 与 `schema/block_ids_116.json`。

## 挖掘（经网关）

1.16 的 `PlayerAction` 直接发给 BDS 会被 `kicked_for_exploit(56)` 断开，所以走网关合成：

```
1.16 player_action(start_break) ──网关──> 1.26 PlayerAuthInput(block_action, tick, position…)
                                                │
                                                ▼
                             插件 _handle_gateway_auth：读 block_action
                             距离校验（> 6 格拒绝）→ _dig_break
                             → level.set_type(air) → UpdateBlock + AddItemEntity
```

- 网关每 50 ms 发一次 `PlayerAuthInput`（`_pumpAuth`），`tick` 单调递增；
- 方块坐标原样透传（客户端坐标），插件 `_resolve_block_pos` 在 `(x, y, z)` 与 `(x, y-64, z)`
  里取离玩家更近的候选，避免两套坐标系打架；
- 服务端 `BlockBreakEvent` 只做诊断日志，不参与改方块。

## 地形

1.16 的世界高度是 0–255，BDS 是 -64–319。插件把 BDS 每列的方块映射到 `y + 64`，
取表层及其下 8 格真实方块，编码成 1.16 的 v8 子区块（`terrain.py`），更深处补石头，
避免玩家掉进空气。天空光填 15、方块光填 0（没有真实光照数据）。

## 模块表

| 文件 | 职责 |
| --- | --- |
| `plugin.py` | Endstone 入口：事件钩子、会话记录、dig、命令、统计 |
| `config.py` | `config.toml` 读写，默认 291–2259 接管区间 |
| `translator.py` | 按 `(src, dst, 包名)` 调度，含 LevelChunk / AddItemEntity / UpdateBlock 特例 |
| `schema/packets.py` | 全部包的 `decode(r, ver)` / `encode(w, obj, ver)` 与 `REGISTRY` |
| `schema/levelchunk.py` | v8 ↔ v1 子区块转换 |
| `schema/items.py` | 1.26 ItemV4 ↔ 1.16 ItemStack |
| `schema/legacy_ids.py` / `block_ids_116.json` | 方块名 → 1.16 数值 ID / state |
| `codec.py` | 服务端 2225 的 schema（登录包、网关 AuthInput） |
| `blocks.py` | 运行时方块表与旧版映射 |
| `terrain.py` | 用 BDS 真实方块数据生成 v8 区块 |
| `primitives.py` | Reader / Writer：varint、bitflag、vec、blockpos 等原语 |
| `rules.py` | 字段名拷贝覆盖不到的包，逐包显式规则 |
| `gateway.py` | 内置网关：下载 Release、npm install、拉起 / 停止 `node proxy.js` |