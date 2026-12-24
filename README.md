# Endstone CrossVersion

![1.16.201 客户端经网关进服后的出生点地形](preview/spawn_topview.png)

Endstone 插件，给 BDS 1.26.65（协议 2225）加上 1.16.201（协议 422）客户端支持。1.16 客户端连 19140，1.26 客户端照旧直连 19132。

## English

Endstone plugin that adds Bedrock 1.16.201 (protocol 422) support to a 1.26.65 (protocol 2225) BDS server. Legacy clients connect to port 19140, served by [crossversion-raknet-gateway](https://github.com/Caesar1486/crossversion-raknet-gateway), which the plugin downloads and starts on enable. 1.26 clients keep using 19132 directly.

The plugin translates game packets between 422 and 2225 (login, StartGame 419, resource packs, text / player / entity packets), rebuilds v8 sub-chunks from the live world, and handles block breaking forwarded by the gateway. Codecs are in `schema/packets.py`; architecture in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md); design notes in [docs/DECISIONS.md](docs/DECISIONS.md).

[![Build Check](https://github.com/Caesar1486/endstone-crossversion/actions/workflows/ci.yml/badge.svg)](https://github.com/Caesar1486/endstone-crossversion/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Caesar1486/endstone-crossversion)](https://github.com/Caesar1486/endstone-crossversion/releases)
![License](https://img.shields.io/badge/license-MIT-blue.svg)
![Endstone](https://img.shields.io/badge/Endstone-0.11.16-lightgrey.svg)
![BDS](https://img.shields.io/badge/BDS-1.26.65%20%2F%20protocol%202225-lightgrey.svg)

## 支持的版本

| 客户端版本 | 协议 | 状态 |
| --- | --- | --- |
| 1.26.65 | 2225 | 服务端原生，直连 19132，不翻译 |
| 1.21.20 – 1.26.70 | 712 – 2259 | 框架和大部分包已覆盖，缺的按需要补 |
| 1.16.201 | 422 | 登录、StartGame 419、资源包、地形 v8、Text / AddPlayer / SetEntityData / Disconnect、经网关挖掘 |
| 1.16.100 | 419 | 和 422 共用 StartGame 419 |
| 1.13.0 | 388 | 搁置 |
| 1.12.0 | 361 | 搁置 |
| 1.7.0 – 1.11.0 | 291 – 360 | 搁置 |

插件只接管 `min_protocol`–`max_protocol` 区间内的客户端，区间外原样放行。

## 工作方式

```
1.16.201 客户端 ──19140──> crossversion-raknet-gateway ──19132──> BDS 1.26.65 + Endstone + 本插件
1.26 客户端 ─────────────────────── 19132 ──────────────────────> 同上
```

- 网关负责 RakNet 10 ↔ 11，把 1.16 的 `player_action` 合成 1.26 的 `PlayerAuthInput`，把 Login 的协议号写成 422。仓库：[crossversion-raknet-gateway](https://github.com/Caesar1486/crossversion-raknet-gateway)。
- 插件负责 422 ⇄ 2225 的包翻译、地形重编码，以及挖方块。

## 安装

需要 Python 3.12。插件按 Endstone 0.11.16（BDS 1.26.65 / 协议 2225）测的：

| Endstone | 对应 BDS | 协议 |
| --- | --- | --- |
| 0.11.16 | 1.26.65 | 2225 |
| 0.11.17 | 1.26.70 | 2259 |
| 0.11.18 | 1.26.71 | 2259 |

```bash
python3.12 -m venv ~/esproj/.venv
source ~/esproj/.venv/bin/activate
pip install endstone==0.11.16

# 从 Releases 下载 wheel；bedrock-protocol>=0.5.1 是 wheel 的依赖，pip 会一起装
pip install endstone_crossversion-1.1.0-py3-none-any.whl

# 第一次启动会把 BDS 1.26.65 下载到 ~/server
endstone -s ~/server
```

启动日志里出现这行就是装好了：

```
[crossversion] CrossVersion 已启用：服务端 26.65（协议 2225 / 翻译目标 2225），支持 291–2259，模式 translate
```

插件靠 `[project.entry-points."endstone"]` 注册，不用改 `plugin.json`。

**网关不用手动装。** 插件启用时会从 [crossversion-raknet-gateway](https://github.com/Caesar1486/crossversion-raknet-gateway) 的 Release 下载网关源码到 `plugins/crossversion/gateway/`，`npm install`，然后在 19140 端口起 `node proxy.js`。需要机器上有 Node.js 22+；没有的话日志会提示一行，旧客户端就先连不上，照网关仓库的 README 手动装一个也行。19140 已经有网关在跑时，插件不会再起第二个。

测 1.16 链路时用的 `~/server/server.properties`：

```properties
server-port=19132
online-mode=false
compression-threshold=1
server-authoritative-movement-strict=false
player-position-acceptance-threshold=0.5
```

## 配置

首次启动会在 `plugins/crossversion/config.toml` 生成默认配置，也可以在仓库根目录复制 `config.example.toml`。

```toml
[general]
enabled = true
mode = "translate"       # translate = 实际翻译；monitor = 只统计不改包
min_protocol = 291
max_protocol = 2259

[behavior]
passthrough_on_error = true   # 收包翻译失败时放行
drop_unsupported = true       # 发不出去的包丢弃

[log]
log_unknown = true            # 每个（协议, 包）只提示一次

[gateway]
auto_launch = true     # 启用时自动拉起网关（需要 Node.js 22+）
listen_port = 19140    # 旧客户端连的端口
upstream_port = 0      # 0 = 用服务端自己的端口
release = "v1.1.1"     # 从网关仓库拉哪个 Release
```

改完用 `/xv reload` 或重启服务端。

## 命令

| 命令 | 作用 |
| --- | --- |
| `/xv` / `/xv stats` | 收发、翻译、丢弃统计 |
| `/xv on` | 切到 translate 模式 |
| `/xv off` | 切到 monitor 模式（只统计） |
| `/xv reload` | 重载 `config.toml` |
| `/xv probe` | 加载出生点区块并采样方块表（调试） |

## 运行期文件

都在 `plugins/crossversion/` 下：

- `block_cache.json`：运行时方块 ID → 名字 / 状态缓存。
- `traffic.log`：按包记录收发与动作，最多 600 行。
- `unknown_packets.log`：客户端能收到但插件没有 schema 的包，`协议<TAB>包ID`。
- `gateway/`：插件下载的网关，`config.json` 由插件写入，`connections.log` / `gateway.out` 是网关的运行日志。

## 1.16 地形

1.16.201 的世界高度是 0–255，BDS 26.65 是 -64–319。区块重编码时把 BDS 每列方块搬到 `y + 64`：取该列最高固体方块和下面 8 格的真实方块，按 1.16 的 v8 子区块写下去，更深处补石头。草、沙、水、石头、深板岩这些方块名都来自服务端当前世界。转换失败，或者调色板里出现 1.16 不认识的方块状态时，这个区块回退成全空气占位块。

## 1.16 包覆盖

针对 422 客户端补了这几个下行包：

- `TextPacket(9)`：1.26 的 `needs_translation / category / type / … / filtered_message` 与 1.16 的 `type / needs_translation / …` 双向转换。
- `AddPlayerPacket(12)`：解析 1.26 的 `ItemV4`、`EntityProperties`、`AbilityLayers`、`Links`、`PassengerOfBlockData`，再按 1.16 编码。
- `SetEntityDataPacket(39)`：支持 1.26 的 `legacy_type`、`EntityProperties` 和 `tick`。
- `DisconnectPacket(5)`：1.26 的 `reason / hide / message / filtered_message` 转成 1.16 的 `hide / message`。

## 已知限制

- 1.16 的 `PlayerAction` 直接发给 BDS 会被 1.26 的输入校验以 `kicked_for_exploit(56)` 断开，所以得走网关 19140 → 19132，由网关合成 `PlayerAuthInput`。插件收到带 `block_action` 的 `PlayerAuthInput` 后先校验距离（> 6 格拒绝），再执行破坏并生成掉落物。
- 区块光照没有真实数据：天空光填 15，方块光填 0。
- 实体、物品栏、命令表这些包还在补；旧客户端遇到没 schema 的下行包会丢弃。
- 真机 1.16.201 的验收（挖方块、捡掉落物、走动）还没做。下面的实测记录来自 bedrock-protocol 3.59 模拟客户端。

## 从源码构建

```bash
pip wheel . --no-deps -w dist
# dist/endstone_crossversion-1.1.0-py3-none-any.whl
```

## 回归测试

```bash
python tests/test_registry.py
```

把 `REGISTRY` 里的包在 17 个协议版本上 `encode → decode → encode`，字节必须一致。期望输出 `ok=642 bad=0 skipped=43`。

## 实测记录

| 项目 | 结果 |
| --- | --- |
| 1.16.201 经网关 19140（模拟客户端） | `start_game=true spawn=true chunks=390`，区块平均 2662 字节，首块 1439 |
| 1.26.60 直连 19132 | `start_game=true spawn=true chunks=390` |
| 1.16 挖掘（经网关，模拟） | `start_break (-24,71,-68)` → `[dig] start (-24, 71, -68) face=0` → `[dig] 破坏 minecraft:grass_block @(-24,71,-68) 60 tick` → 客户端收到 `UpdateBlock` / `AddItemEntity` |
| 网关 auth 位置 | 最近 350 条 auth 日志 `pos.y` 稳定 74.62 |
| 内置网关（空目录，v1.1.1） | 下载 → `npm install` → 19140 监听，耗时 43 秒；停止后端口释放 |
| 真机 1.16.201 | 未做 |

## 项目结构

```
endstone_crossversion/
  plugin.py            Endstone 入口：事件、会话、dig、命令
  translator.py        按 (src, dst, 包名) 调度翻译
  gateway.py           内置网关：下载、npm install、拉起 / 停止
  codec.py             服务端 2225 schema（登录包、网关 AuthInput）
  blocks.py            运行时方块表：rid → name / state116
  terrain.py           用 BDS 真实方块数据生成 1.16 v8 区块
  primitives.py        Reader / Writer 原语
  rules.py             字段名拷贝覆盖不到的包，逐包规则
  config.py            config.toml 读写
  pack_install.py      内置资源包安装
  packs/               三档资源包（legacy / mid / modern）
  schema/
    packets.py         所有包的 decode / encode 与 REGISTRY
    levelchunk.py      v8 ↔ v1 子区块转换
    items.py           ItemV4 ↔ 1.16 ItemStack
    legacy_ids.py      方块名 → 1.16 数值 ID
    block_ids_116.json 1.16 状态表
tests/test_registry.py 包级自往返
tools/                 资源包生成脚本
docs/                  ARCHITECTURE.md / DECISIONS.md
preview/               截图
.github/workflows/     CI
```

## 文档

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- [docs/DECISIONS.md](docs/DECISIONS.md)

## 许可

MIT。