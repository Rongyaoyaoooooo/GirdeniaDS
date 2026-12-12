# 授权与分发边界

GirdeniaDS is an independent, unofficial project for the RG DDS. No game data or prebuilt game is provided. Supply your own lawfully obtained cartridge dump. The MIT license covers original contributions only. It grants no rights to the original game, names, marks, recordings, artwork or derived game data.

## 来源

| 组件 | 用途与许可 |
| --- | --- |
| [Tango · sm64ds-pc-port](https://github.com/tangosdev/sm64ds-pc-port/tree/422fd9fa764c880949e47402b46df270d77fcba5) | 平台层及补丁上下文。保留 [Tango MIT](LICENSES/Tango-MIT.txt) 和[贡献记录](https://github.com/tangosdev/sm64ds-pc-port/blob/422fd9fa764c880949e47402b46df270d77fcba5/CREDITS.md) |
| [Tango · sm64ds-decomp](https://github.com/tangosdev/sm64ds-decomp/tree/bddb9d36a60ef712d8805583c31c4d77381b5fbb) | 本地构建所需的源码及适配片段。原始贡献适用同一份 Tango MIT，感谢[反编译项目贡献者](https://github.com/tangosdev/sm64ds-decomp/blob/bddb9d36a60ef712d8805583c31c4d77381b5fbb/CREDITS.md) |
| [SSE2NEON](https://github.com/DLTcollab/sse2neon/tree/2272251cc3ad9cba8b8c47c4065811cfb396b802) | 本地编译 SIMD 适配。保留 [SSE2NEON MIT](LICENSES/SSE2NEON-MIT.txt) |
| [ndspy](https://github.com/RoadrunnerWMC/ndspy)、[llvmlite](https://github.com/numba/llvmlite) | 自行安装的构建依赖，未随本包分发，遵循其各自许可证 |
| [n64decomp/sm64](https://github.com/n64decomp/sm64) | 经典镜头行为参考。此源码包不附该仓库或 N64 采样 |

游戏名称仅用于识别兼容对象。游戏、角色、音乐、文本和相关标识的权利归相应权利人。保留适用的许可与署名，不要将本项目宣传为官方版本。

## 源码发行与本地生成物

公开包使用独立双屏矢量图标和程序生成的提示音。生成器在本机读取自备游戏数据，生成区域表、资源索引、源码替换和可重定位数据。部分初始化和场景数据会进入本地原生库。即使启动时仍需另外导入 ROM，也不要将 APK、原生库、工作目录或其缓存当成纯源码发行。

仅收录可审查的文本源码与说明。不要附加密钥、用户目录、设备序列号、存档、日志、转储、拆包文件、初始化数据、游戏美术或音频。其他项目的授权不自动延伸至游戏内容。如需另行发行二进制，请先独立核查权利与许可。

