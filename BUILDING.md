# 从源码构建 GirdeniaDS

目标为 RG DDS、ARM64、Android 11 或更新版本。开发验证环境为 Windows x64 和 Android 16 掌机。请使用短路径的新工作目录，保留足够的临时空间。下列命令均从源码包根目录运行。

## 1. 工具链

准备 Git、64 位 Python 3.11、JDK 21（含 javac、java 和 keytool）、Android SDK Platform 35、Build Tools 35.0.0、NDK r27d。构建脚本使用 Windows 版 LLVM 工具。按实际安装位置修改路径。

```powershell
$env:PYTHONUTF8 = "1"
$env:ANDROID_NDK_HOME = "D:\Android\android-ndk-r27d"
$env:ANDROID_BUILD_TOOLS = "D:\Android\Sdk\build-tools\35.0.0"
$env:ANDROID_JAR = "D:\Android\Sdk\platforms\android-35\android.jar"
py -3.11 -m venv ..\gia-env
$python = "..\gia-env\Scripts\python.exe"
& $python -m pip install -r requirements.txt
& $python release.py
```

## 2. 准备独立工作目录

```powershell
& $python prepare.py ..\gia-work
```

脚本下载三个固定提交，在仓库外应用图形、音频补丁，复制 Android 源码，检查两份编译清单。无需获取任何其他版本的游戏。

离线构建时，可用 `--local D:\Mirrors` 指定已有的 Git 仓库父目录。该目录应包含 `sm64ds-pc-port`、其已初始化的 `decomp` 子模块和并列的 `sse2neon`。此方式借用原仓库 Git 对象，构建期间请保留原仓库。查看 [prepare.py](prepare.py) 中的版本固定值。

## 3. 使用自己的卡带转储

仅识别 ASMC revision 0。SHA-256 为 `55f60590bb25add692b9865178f8da0a58b5810d36afcce84165ca26295c1319`。保留原始文件，勿将其放入仓库。

```powershell
& $python build_local.py ..\gia-work "D:\Private\ASMC.nds"
```

本地输出位于 `..\gia-work\port-src\android64\build\apk-audio\GirdeniaDS-local.apk`。首次启动时选择同一份转储。系统包名为 `org.girdeniads.rgdds`。签名仅用于开发，工作目录中含有生成数据、测试密钥和构建产物，整个目录均应保持私有。

## 构建阶段

1. `assets` 检查版本与哈希，在工作目录内生成资源目录、区域映射、补丁边界和音频索引。
2. `engine` 编译全量清单。部分未使用单元可能被标为 BLOCKED。只有清单完整且达到基线才继续。
3. `link` 生成启动、标题和数据对象，链接基础引擎。
4. `court` 编译关卡、输入和双屏适配。生成额外数据引用时，链接器会自动重试。检查 `android64/build/ilp32/court-build.json` 中的 linked 为 true、missing 为空、fast 为 false。
5. `apk` 校验原生引擎，打包并检查签名。

排查构建故障时，可加 `--from-phase link` 等选项重复当前阶段及后续步骤。此前的生成物必须来自同一版本、同一工作目录。源码变更后应重新准备独立目录。

## 本次验证范围

使用本机固定版本上游仓库，分阶段构建。全量清单 1,436 项中 1,336 项编译通过，最终链接无缺失符号，APK v3 签名验证通过。从该 APK 提取引擎，以隔离的测试存档在 RG DDS 执行 1,670 帧输入回放，进入庭院并恢复控制，正常退出。未安装本包测试 Android 入口，未验证在线下载依赖、全关卡或其他机型。隔离测试存档、回放及游戏画面不随源码包提供。

