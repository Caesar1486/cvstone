# Changelog

本项目遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 规范，
版本号遵循 [Semantic Versioning](https://semver.org/lang/zh-CN/)。

## [1.2.0] - 2026-12-25

### Changed

- 发行包名改为 `endstone-cvstone`（Endstone 0.11.18 起要求发行包名是 `endstone-<入口名>`，旧名 `cvstone` 会被拒绝加载）。import 名 `cvstone`、数据目录、命令、权限都没变。
- Python 支持 3.12 – 3.14，补上 3.13 / 3.14 分类；三个版本都跑过 `tests/test_registry.py`。
- 支持范围写到 Endstone 0.11.18 / BDS 1.26.71：插件能在 0.11.18 上加载并启用。BDS 1.26.70 起服务端只走 NetherNet（19132 是 HTTP 信令 + WebRTC），网关回连 19132 的 RakNet 连不上，1.16 客户端那条链路仍要服务端开 RakNet（Endstone 0.11.16 + BDS 1.26.65）。
- 内置网关默认拉 v1.1.2。

### Fixed

- 找不到 PATH 里的 Node 时，内置网关会继续看 `/opt/nodejs/*/bin/node`、`~/.nvm/versions/node/*/bin/node` 等常见安装位置，也可以用环境变量 `CVSTONE_NODE` 指定（Endstone 0.11.16 的 CLI 会把服务器进程的 PATH 改写成 Python 的 `sys.path`）。
- 网关 v1.1.2：干净 `npm install` 下上游 Client 没用 `upstream_version`，连 19132 被断开（`Server closed connection: 25`）。

## [1.1.1] - 2026-12-25

### Changed

- Python 包 `endstone_crossversion` → `cvstone`，入口点 `crossversion` → `cvstone`。
- 数据目录 `plugins/crossversion/` → `plugins/cvstone/`。
- 命令 `/xv` → `/cv`（权限 `cvstone.command.cv`）。
- 环境变量 `CROSSVERSION_SERVER_ROOT` → `CVSTONE_SERVER_ROOT`。
- 日志前缀 `[crossversion]` → `[cvstone]`，启用 / 卸载 / 模式切换提示里的名字改成 `CVStone`。
- 内置资源包 `crossversion-*.mcpack` → `cvstone-*.mcpack`，包名 `cvstone-pack`。

## [1.1.0] - 2026-12-24

### Added

- 内置网关：插件启用时从 [crossversion-raknet-gateway](https://github.com/Caesar1486/crossversion-raknet-gateway) 的 Release 下载源码到 `plugins/cvstone/gateway/`，自动 `npm install` 并在 `listen_port`（默认 19140）拉起 `node proxy.js`；卸载时停止。19140 已有服务时跳过。
- 配置新增 `[gateway]`：`auto_launch`、`listen_port`、`upstream_port`、`release`（默认 `v1.1.1`）。
- `gateway.py`：下载 zip、检查 Node/npm、写网关 `config.json`、启动后检查进程是否存活并记录 `gateway.out` 尾部。

### Changed

- 安装流程简化：`pip install` 插件 wheel 后直接启动服务端，网关不用再手动 clone / 配 / 起（前提是机器上有 Node.js 22+）。

### Requires

- 网关 v1.1.1（修复了全新 `npm install` 下 `RelayPlayer` 未导出导致网关启动崩溃的问题）。

## [1.0.19] - 2026-12-24

仅文档与元数据，代码与 1.0.18 逐文件相同。

### Changed
- README 收敛为 1.16.201 单线：1.12 及更早版本标记为搁置，不再投入。
- `pyproject.toml` 的 description 与版本号同步。

## [1.0.18] - 2026-12-14

### Fixed
- 挖掘方块 y 被减了两次 64。`makeAuth` 无条件 `block.y - 64`，而 1.16 客户端发的本来就是客户端坐标。现在网关原样透传，插件新增 `_resolve_block_pos`：`(x, y, z)` 与 `(x, y-64, z)` 两个候选取离玩家更近的一个。
- 网关日志里 `pos.y` 在 9.62 与 74.62 之间跳变。`_pos` 统一成客户端坐标系；`readUpstream` 里的 `spawn_position.y < 100` 时补 64。
- 测试回填在区块未加载时 `set_type` 静默无效：延迟 100 → 400 tick，并打印 before → after。

### Removed
- 网关里已无调用点的旧辅助函数 `sendAction`（内含 `block.y - 64`）。

## [1.0.15] - 2026-12-14

### Added
- 网关把 1.16 的 `player_action`（`start_break` / `stop_break`）合成为 1.26 的 `PlayerAuthInput`，插件读取其中的 `block_action` 执行破坏并生成掉落物。
- `_handle_gateway_auth`：校验收到的方块坐标与玩家距离（> 6 格拒绝），再走 `set_type` → `UpdateBlock` / `AddItemEntity`。

## [1.0.12] - 2026-12-13

### Added
- 1.16（422）下行包覆盖：`TextPacket(9)`、`AddPlayerPacket(12)`、`SetEntityDataPacket(39)`、`DisconnectPacket(5)` 的双向转换。
- 真实地形：从服务端当前世界采样并重编码成 1.16 的 v8 子区块，1.16.201 经网关进服 390 个区块、平均 2662 字节。
- 1.12（361）/1.16（419、422）的 `StartGame`、`ResourcePacksInfo`、`ResourcePackStack` 编码。

## [1.0.0] - 2026-12-13

### Added
- 初版：纯 Python 包编解码（`schema/packets.py` REGISTRY）、按协议号翻译调度（`translator.py`）、运行时方块表（`blocks.py`）、v8 区块重编码（`terrain.py` / `schema/levelchunk.py`）。