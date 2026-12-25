# GirdeniaDS

> [!IMPORTANT]
> **本项目尚未完成完整游戏测试。** 目前仅验证了部分流程，尚未确认能从头到尾通关或完成全收集。试玩前请备份存档。
>
> **Full-game testing is still incomplete.** Only selected sections have been tested. Neither a full playthrough nor 100% completion has been verified. Back up your saves before testing.

**面向 RG DDS 开发的 Android 原生双屏移植项目**  
A native dual-screen Android port of Super Mario 64 DS, developed primarily for the RG DDS.

GirdeniaDS 以神游中文版为适配目标，基于 Tango 的 [PC 移植工程](https://github.com/tangosdev/sm64ds-pc-port)和[反编译工程](https://github.com/tangosdev/sm64ds-decomp)。游戏逻辑在 ARM64 上原生执行，上屏负责主画面，下屏负责触控与地图。项目独立开发，与任天堂、神游科技及掌机厂商没有隶属或授权关系。

**开发者源码预览** · [构建说明](BUILDING.md) · [授权与分发边界](NOTICE.md) · [贡献指南](CONTRIBUTING.md)

> **仅发布源码，请使用自己的正版游戏自行构建。** 需要自行从正版神游中文版卡带转储 ASMC revision 0，按[构建指南](BUILDING.md)在本地生成 APK。
>
> **Source only.** Build locally with your own legally obtained iQue Chinese cartridge dump (ASMC revision 0). No ROM, assets or prebuilt APK are distributed.

## Girdenia Home 卡片

神游马力欧 DS 使用 `SM64DS`。本机素材的目标包名为 `local.rgdds.sm64ds.nativepreview`，公开构建会将卡片元数据适配到 `org.girdeniads.rgdds`。两者保留各自的应用数据。

将环境变量 `GIRDENIA_CARDS` 设为本机素材根目录的绝对路径，也可以在用户目录的 `.girdenia/cards-root.txt` 中写入这条路径（UTF-8）。环境变量优先。每款游戏的目录结构为 `<根目录>/<代号>/girdenia/`，只读取 `card.json`、`icon.png`、`upper.png`、`scene.json` 和 `sound.wav`。请将素材留在源码树外。

构建会在签名前把这五个文件写入 APK 的 `assets/girdenia/`。未配置素材根目录时沿用普通构建。配置后若文件缺失、包名不匹配或超出桌面读取上限，打包会报错。固定三维标题采用 format 2 单帧场景，轨道设置 `billboard: true`，不设旋转支点。可用 `jar tf game.apk` 检查路径。

## 0.10.27 开发预览

同步宽屏边缘物体剔除、八方向相机中心、飞行嘿呵击倒状态、沙漠飞鸟的星星碰撞和火焰敌人动画表修复。完整通关仍未验证。

## 0.10.24 开发预览

- 补全迷失洞窟入口水银和其他画框共用的波纹参数，增加构建时的表长检查。砰砰要塞机关资源和木箱搬运偏移也改为按完整数据范围读取。
- 修复解救路易吉时镜子演出卡住的问题。宽屏两侧的金币和三类旋转机关会继续更新模型。
- 补齐部分入口所需的模块和回调数据，修复部分入口模型缺失的问题。

私人版在 RG DDS 上通过测试回放验证了从城堡地下室水银入口选星、进入迷失洞窟并恢复控制。测试直接从入口附近开始，未覆盖关卡内的全部任务。

### 0.10.21 的主要改动

- 现代双摇杆模式现在按区域识别八方向镜头。三条库巴路线、熔岩关、彩虹巡航和护城河底隐藏关可连续转向，松开右摇杆后保持朝向。固定镜头、过场和经典分段转向保留原有行为。
- 调整海盗湾入水时的俯仰控制，修正部分水面和毒气纹理动画读取不完整的问题。
- 优化 ARM64 软件绘制和双屏合成，保持 30 帧游戏速度和最高 1280×768 的上屏内部渲染。
- 扩展主关、库巴关及部分隐藏区域的加载支持，修正雪山树木、移动平台碰撞和部分菜单循环音效。增加挂起与上次进程退出原因的日志。

## 双屏与操控

| 功能 | RG DDS 适配 |
| --- | --- |
| 上屏 | 5∶3 关卡视野，最高 1280×768 内部渲染。拓宽左右绘制范围，保留原有敌人活动和碰撞判定 |
| 下屏 | 独立画面、地图与触控。切回桌面时释放下屏，恢复游戏时重新连接 |
| 帧率 | 目标 30 FPS，保持原游戏速度 |
| 左摇杆 | 轻推慢走，满推奔跑 |
| 右摇杆 | L3 切换现代、DS 和经典分档镜头，R3 回正 |
| 十字键 | 游玩时上调近、下调远 |
| 动作键 | 游玩时 A 跳跃、B 吐舌或攻击，L/R 互换。菜单保留 A 确认、B 取消 |

## 使用范围

仅支持自备的神游中文版 ASMC 修订版 0。构建和首次运行均需本地卡带转储。本仓库只分发适配源码、补丁、文件清单和构建工具。没有 ROM、预编译游戏、游戏截图、商标图案、前端语音或提取资源。请勿在 Issue、发布附件或自动构建产物中上传这些内容。

RG DDS 私人测试版已验证开场、城堡庭院、城堡内部和部分关卡。0.10.21 在上述六张地图的入口附近测试了转向、松杆、横跑和反向跑。入口可加载不代表所有任务可完成。长时间挂起后仍可能被 Android 回收。音乐、音效、特殊镜头和关卡覆盖仍有缺口。其他双屏设备未经验证。新包使用独立应用 ID，不继承私人版存档。

## 仓库结构

- `android64/app` 包含 Android 界面、双屏窗口和文件导入。
- `android64/ilp32` 包含 ARM64 构建、32 位对象布局适配、输入、音频和本地数据处理。
- `patches/rgdds.patch` 调整上游图形和声音接口。
- `manifests` 仅列出参与编译的源文件路径。
- `prepare.py` 在仓库外准备固定版本的依赖，`build_local.py` 用自备数据生成私人测试版。

## 许可

GirdeniaDS 新增的原创代码采用 [MIT](LICENSE) 许可。上游原有代码和第三方组件保留各自许可。MIT 许可不涵盖原作或由游戏数据生成的内容。详见 [NOTICE.md](NOTICE.md)。

