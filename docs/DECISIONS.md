# 设计取舍

几个不太直观的决定，记下来省得以后改回去。

## 纯 Python 编解码

`bedrock_protocol` 的 Python 绑定不做类型检查。把错的对象塞进它的结构，`setattr` 阶段直接
SIGSEGV（-11），不是 Python 异常。对象逐字段转换的路线在 `LevelSettings` 一带稳定段错误，
试了两次就放弃了。

现在 `schema/packets.py` 里每个包一对 `decode(r, ver)` / `encode(w, obj, ver)`，走
`primitives.Reader/Writer` 的字节读写，版本差异写成 `ver >= 协议号` 分支。协议号只增不改、
包 ID 全局一致，所以只翻 payload，不动 ID。

`codec.py` 只留服务端 2225 的类（登录包和网关 AuthInput 用），旧客户端方向不走它。

## 不做链式翻译

跳数越多丢的字段越多（没识别的字段、union 分支）。现在按 `src` 的语义解出 dict，按字段名
对齐后直接用 `dst` 的编码写出去。中间不经过第三个版本，出错也好定位。

## 1.16 的 y 坐标 +64

BDS 26.65 的世界是 -64–319，1.16.201 是 0–255。区块重编码时 BDS 的 y 加 64，StartGame 的
`spawn_position` 也换成客户端坐标。两套坐标差 64，`_resolve_block_pos` 拿 `y` 和 `y-64`
两个候选比一下，取离玩家近的那个。

## 挖掘由插件执行

1.16 的 `PlayerAction` 到 BDS 1.26 会被当成未知输入，直接 `kicked_for_exploit(56)`；
`PlayerAuthInput.block_action` 也要过 1.26 的输入校验，实测两边都不会真落方块。

所以网关把 `player_action` 合成带 `block_action` 的 `PlayerAuthInput`，插件读出方块坐标，
校验距离，`set_type(air)`，再发 `UpdateBlock` 和 `AddItemEntity`。这条路径不走原版的
`BlockBreakEvent`（只留了诊断日志）。

## 地形按列采样

1.16 的区块格式（v8）和 1.26（v9+）对不上，没法透传。插件按列读 BDS 的方块：最高非空气方块
和下面 8 格，映射到 `y + 64` 重新编码，更深处补石头。转换失败或碰到 1.16 不认识的方块状态，
这个区块退回全空气占位。

## 1.12 及更早搁置

1.12（361）的 `StartGame`、`ResourcePacksInfo` 还有代码，但现在只维护 1.16 一条线：
登录、StartGame 419、资源包、地形 v8、Text / AddPlayer / SetEntityData / Disconnect、
经网关的挖掘都测过。更老的协议要补的 schema 太多，不再投入。

## 网关由插件拉起

1.16.201 是 RakNet 10，BDS 1.26 是 RakNet 11，客户端在 Login 之前就被传输层断开；加上
`PlayerAction` 的问题，BDS 外面必须有一个说 RakNet 10 的进程。这个进程是
[crossversion-raknet-gateway](https://github.com/Caesar1486/crossversion-raknet-gateway)，
单独一个仓库，插件启用时会下载它的 Release 并在 19140 起 `node proxy.js`，所以服主只需要
装插件。机器上没有 Node.js 时插件会跳过并记一行日志。