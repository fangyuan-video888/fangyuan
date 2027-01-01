# 方源视频助手 · macOS（Apple 芯片 arm64）版

本目录是「方源视频助手」的 macOS Apple 芯片（M1 / M2 / M3 / M4 …，arm64）移植版源码，版本 **1.58**（内部版本 1.5.8），与 Windows 版相互独立：Windows 源码（`项目\work\`）和 Windows 发布包都没有被修改。

> 为什么需要 GitHub 云端构建：macOS 的 `.app` 只能在 macOS 上打包（PyInstaller 不支持在 Windows 上交叉编译成 macOS 程序）。本目录附带 GitHub Actions 工作流，会自动在 GitHub 的 Apple 芯片 macOS 运行器上完成下载、打包、自检和生成更新清单，最后把成品给你下载，全程免费、无需 Mac 电脑，也无需本机安装 Git。

## 一、功能范围（仅 macOS 版）

- 视频链接解析、单条及批量下载视频。
- 单独下载音频（导出为独立 MP3；不会修改已下载的视频）。
- 展示播放量、点赞量、评论、分享等平台能返回的互动数据。
- 保存目录设置和上次设置记忆（保存目录、文件夹布局、批量画质上限）。
- 保留：浅色 / 深色主题、批量任务队列、抖音主页与合集导入、图文作品下载（抖音、快手图文）、在线更新、支持作者页面。
- 支持平台：抖音、YouTube、TikTok、快手、皮皮虾、哔哩哔哩、视频号、红果，以及 yt-dlp 通用解析。
- **已移除**：字幕识别（whisper.cpp 与语音模型）、字幕导出（SRT / VTT）和「下载三件套」入口，因此安装包比 Windows 版小很多。主按钮为「下载视频」，伴随按钮为「下载音频」；批量窗口按钮为「仅下载视频」和「下载音频」。

macOS 上的文件保存位置：

| 内容 | 位置 |
| --- | --- |
| 默认下载目录 | `~/Downloads/方源视频助手`（可在界面更改） |
| 所有视频同文件夹 | `标题 [作品ID] - 视频.<扩展名>`、`标题 [作品ID] - 音频.mp3` |
| 每个视频一个文件夹 | `标题 [作品ID]/视频.<扩展名>`、`标题 [作品ID]/音轨.mp3` |
| 设置、Cookie 路径等数据 | `~/Library/Application Support/FangyuanVideoAssistant` |
| 缓存、更新暂存 | `~/Library/Caches/FangyuanVideoAssistant` |

## 二、把 Mac 源码上传到 GitHub

目标仓库：<https://github.com/fangyuan-video888/fangyuan>（当前 `main` 分支根目录只有 Windows 版的 `README.md`）。Mac 源码需要上传到**仓库根目录**，与现有 `README.md` 并存，不要上传到子文件夹。

**只上传 `D:\抖音解析软件\项目\mac\` 里的以下内容**（它们是纯源码，不含任何 Cookie、登录信息、浏览器数据、私钥或 Windows 发布文件）：

- 根目录下的 `.py` 文件（`app.py`、`dashboard_ui.py`、`batch_ui.py` … 等全部）
- `Fangyuan.spec`、`requirements.txt`、`THIRD_PARTY_LICENSES.txt`、`README-mac.md`、`.gitignore`
- `assets\` 文件夹（`app.png`、`changelog.txt`、`update_config.json` 等）
- `scripts\` 文件夹（`build-macos.sh`、`make_update_manifest.py`、`gen_chinese_map.py`）
- `.github\workflows\macos.yml`（隐藏目录，见下面的方法）

**不要上传**：`项目\work\`、`发布包\`、`后台浏览器数据\`、任何 `*.path` / Cookie / 登录文件、`build\`、`dist\`、`.venv-build\`、`tools\`、`*.dmg`、`*.zip`、`*.exe`。本目录里目前也没有这些文件。

### 方法 A：网页上传（推荐，全部在浏览器里完成）

1. 打开 <https://github.com/fangyuan-video888/fangyuan> 并登录有推送权限的账号。
2. 点 **Add file → Upload files**。
3. 打开 Windows 资源管理器进入 `D:\抖音解析软件\项目\mac`，**全选根目录下的文件**以及 `assets`、`scripts` 两个文件夹，拖进网页的上传框。（Windows 默认不显示 `.github` 这种以点开头的文件夹，没关系，下一步单独创建。）
4. 等一下让文件列表出现，页面底部选 **Commit directly to the `main` branch**，点 **Commit changes**。
5. 再点 **Add file → Create new file**，文件名一栏输入（含斜杠，GitHub 会自动建目录）：
   `.github/workflows/macos.yml`
   然后把本机 `项目\mac\.github\workflows\macos.yml` 的全部内容复制粘贴进去，点 **Commit changes**。
   （也可以先在资源管理器「查看 → 显示 → 隐藏的项目」打勾，再用 Upload files 把 `.github` 文件夹拖进去。）

> 小提示：`gen_chinese_map.py` 在 `scripts\` 里，只是生成繁体→简体映射表的工具脚本，不影响构建；`Fangyuan.spec` 需要的 `tools\ffmpeg`、`tools\qjs`、`assets\app.icns` 都由构建脚本自动生成，不要手工上传。

### 方法 B：用 GitHub Desktop（以后熟悉了可选用）

安装 GitHub Desktop，Clone 仓库到本机，把 `项目\mac` 里的内容复制到克隆目录根下，Commit 后 Push。GitHub Desktop 会正确处理 `.github` 隐藏目录。

## 三、在 GitHub 上构建

1. 打开仓库的 **Actions** 标签页。
2. 左侧选择 **Build macOS (Apple Silicon)**。
3. 点右侧 **Run workflow**：
   - Branch 选 `main`；
   - `publish` **先不要勾选**（只构建、不上传发布）；
   - `release_tag` 保持 `v1.58`；
   - 点绿色 **Run workflow**。
4. 等待约 5～10 分钟。工作流依次执行：
   1. 检查运行器为 arm64 并安装 python.org 官方 Python 3.12.10（自带 Tk）；
   2. 下载 QuickJS-ng 0.19.0（arm64）与 ffmpeg 静态版（arm64，来源 ffmpeg-static b6.1.1），校验架构和 `libmp3lame / mpeg4 / aac` 编码器；
   3. 用 `assets/app.png` 生成 `assets/app.icns`；
   4. 运行 `scripts/build-macos.sh`：PyInstaller 打包 `方源视频助手.app`，ad-hoc 签名并校验；
   5. 运行打包后的 `--check-runtime` 自检（依赖导入、内置工具、资源文件、界面冒烟测试：主按钮文案「下载视频」、伴随按钮「下载音频」、批量按钮「仅下载视频 / 下载音频」、两种文件夹布局、主题切换等）；
   6. 运行打包后的 `--check-audio` 自检（用内置 ffmpeg 从测试视频导出 MP3、不修改原视频、静音视频给出「没有音轨」错误）；
   7. 用 `ditto` 打成 zip（保留权限和签名）并生成 dmg，再把 zip 解压回来重新验证签名与自检；
   8. 生成 `update-mac.json`（含 zip 的 SHA-256）和 `SHA256SUMS.txt`。
5. 绿色对勾后，在运行记录页底部 **Artifacts** 下载：
   - `FangyuanVideoAssistant-mac-arm64`：正式成品（zip 内含 `FangyuanVideoAssistant-mac-arm64.zip`、`FangyuanVideoAssistant-mac-arm64.dmg`、`update-mac.json`、`SHA256SUMS.txt`、`THIRD_PARTY_LICENSES.txt`）。
   - `macos-selfcheck-reports`：三份自检报告 JSON，可用来确认 `"ok": true`。

构建只上传 Actions 工件，**不会**自动改动 Releases，也不会碰 Windows 的任何文件。

如果某一步变红：把红色步骤的日志（尤其是 `[build-macos] ERROR:` 行和 `Show self-check reports` 里的 JSON）保存下来反馈，就能针对性修正。

## 四、发布（让下载链接和「在线更新」生效）

程序的在线更新读取的是**单独给 macOS 用的清单**：

`https://github.com/fangyuan-video888/fangyuan/releases/latest/download/update-mac.json`

Windows 版读取的 `update.json` 和 `FangyuanVideoAssistant.exe` 完全不受影响。发布方式二选一：

### 方式 1：让工作流自动附加到现有 Release（推荐）

1. Actions → **Build macOS (Apple Silicon)** → **Run workflow**；
2. 勾选 `publish`，`release_tag` 填 `v1.58`（必须与当前**最新正式 Release** 的标签一致）；
3. Run workflow。`publish-macos-assets` 任务会先校验 `SHA256SUMS.txt`、确认该 Release 不是草稿/预发布且已有 Windows 的 `update.json`，然后把 `update-mac.json`、`FangyuanVideoAssistant-mac-arm64.zip`、dmg、`SHA256SUMS.txt`、`THIRD_PARTY_LICENSES.txt` 附加到该 Release。`--clobber` 只作用于同名的 macOS 文件，不会删除或改动 `update.json`、`FangyuanVideoAssistant.exe`。
4. 到 Releases 页确认 `v1.58`（Latest）下多了这些 Mac 资产，且原有的 `CHANGELOG.txt`、`FangyuanVideoAssistant.exe`、`THIRD_PARTY_LICENSES.txt`、`update.json` 仍在。

### 方式 2：手动上传到现有 Release

在 GitHub Releases 页点 `v1.58` 的 **Edit release**，把构建工件里的 `update-mac.json`、`FangyuanVideoAssistant-mac-arm64.zip`（可选 dmg）拖到附件区，点 **Update release**。不要删除、改名或覆盖 `update.json` 和 `FangyuanVideoAssistant.exe`。

### 重要注意事项

- **不要新建一个只有 Mac 文件的新 Release**。Windows 版更新地址是 `releases/latest/download/update.json`，若最新 Release 缺少 `update.json`，Windows 版在线更新会 404。若将来确实要新建 Release（例如 1.59），必须同时附上 Windows 的 `update.json`、`FangyuanVideoAssistant.exe`、`CHANGELOG.txt` 等原有资产，并附上新的 `update-mac.json` 与 Mac zip。
- 以后发 Windows 新版时，记得把 Mac 的 `update-mac.json` 和 zip 也加到那个新 Release，否则 Mac 版在线更新会找不到清单。
- Mac 与 Windows 的更新清单、安装包文件名都不同（`update-mac.json` / `FangyuanVideoAssistant-mac-arm64.zip` 对 `update.json` / `FangyuanVideoAssistant.exe`），互不覆盖。
- 应用内更新流程：下载 zip → 校验 SHA-256 → `ditto` 解压 → `codesign --verify --deep --strict` → 运行新版 `--check-runtime` 预检 → 等旧进程退出后替换 `.app`（失败自动回滚并用新版重启）。自检报告写在缓存目录，不会写进 `.app` 包内（写进包内会破坏签名）。
- 若把应用放在没有写权限的目录（例如多用户共享的 `/Applications`），在线更新会提示先把「方源视频助手.app」移到「应用程序」文件夹或用户目录。

## 五、在 Mac 上安装与使用

1. 从 Releases 下载 `FangyuanVideoAssistant-mac-arm64.zip`（或 dmg），解压得到「方源视频助手.app」。
2. 把「方源视频助手.app」拖到「访达 → 应用程序」。
3. **首次打开**：本版本使用免费的 ad-hoc 签名，没有 Apple 开发者公证，直接双击可能提示“无法打开 / 无法验证开发者”。请：
   - 在「应用程序」里**右键（或按住 Control 点按）**应用 → 选择「打开」→ 在弹窗里再点「打开」；或
   - 在「终端」执行一次：
     ```bash
     xattr -dr com.apple.quarantine "/Applications/方源视频助手.app"
     ```
   之后即可正常双击启动。
4. 系统要求：Apple 芯片 Mac（M1 及以后），macOS 11 Big Sur 或更新。Intel Mac 不能运行（本包只含 arm64）。
5. 备用解析（抖音 API 失败时）需要本机安装 Microsoft Edge、Google Chrome、Chromium 或 Brave 之一；程序会使用独立的浏览器资料目录，不会读取你日常浏览器的登录状态。

## 六、本地（有 Mac 时）自行构建

```bash
# 先安装 Xcode Command Line Tools 和 python.org 的 Python 3.12（自带 Tk）
xcode-select --install
PYTHON=/Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12 bash scripts/build-macos.sh
```

产物在 `dist/`。脚本会拒绝非 arm64 主机、非 Python 3.12、缺少 Tk 的环境；可用环境变量 `FFMPEG_URL`、`QJS_URL` 覆盖内置工具下载地址，`RELEASE_TAG` 覆盖更新清单中的 Release 标签。

## 七、已知限制与验证状态

- 本移植在 Windows 电脑上编写，已做 Python 语法编译检查和非界面逻辑的本地测试；**尚未在真实 Mac 上运行或实际打包**，第一次真正编译发生在 GitHub Actions 上。
- 未做 Apple 开发者签名与公证，所以首次打开需要右键「打开」或去掉 quarantine 标记；这不影响功能与在线更新。
- 在线更新的替换脚本通过 `/bin/bash` 在后台等待旧进程退出后替换 `.app`；如果更新失败会自动恢复旧版本。
- 依赖的第三方二进制在构建时从 GitHub Releases 下载：QuickJS-ng v0.19.0（MIT）、ffmpeg-static b6.1.1（GPL-3.0-or-later）。许可说明见 `THIRD_PARTY_LICENSES.txt`。

## 八、目录结构

```
app.py  dashboard_ui.py  dashboard_widgets.py  glass_ui.py  ui_theme.py  control_art.py
batch_ui.py  batch_editor.py  recent_ui.py  support_page.py  douyin_list.py  text_menu.py
update_ui.py  updater.py  runtime_check.py  platform_utils.py  media_bundle.py
api_parser.py  browser_parser.py  kuaishou_parser.py  pipixia_parser.py  wechat_parser.py
hongguo_parser.py  bilibili_parser.py  youtube_parser.py  image_gallery.py
chinese_text.py  chinese_map.py  Fangyuan.spec  requirements.txt
assets/            # 图标、更新日志、更新地址配置、Cookie 帮助、赞赏页图片
scripts/           # build-macos.sh、make_update_manifest.py、gen_chinese_map.py
.github/workflows/macos.yml   # GitHub Actions：arm64 构建、自检、打包、可选发布
```
