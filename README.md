# Viral Product Mashup (双爆款/多段产品混剪通用 Skill)

面向千川、微信小店、抖音、小红书 9:16 竖屏带货投流素材的跨模型、全平台通用 Agent Skill（支持 **Windows / macOS / Linux**）。**零额外 AI 模型依赖**（仅需 Python 3 标准库 + `ffmpeg`/`ffprobe`），兼容 **Google Antigravity**、**Codex**、**Claude Code**、**Gemini** 等所有支持 `SKILL.md` 规范的 AI 工具。

## 核心规则

1. **按单条视频消耗降序扒素材（无固定阈值）**：在反重力等带浏览器能力的工具中，支持从千川与微信小店后台按单条视频消耗金额从高到低拉取素材，不写死日期或金额门槛，按当次需求灵活指定，并保留后台原素材标题落盘。
2. **同作者 + 同品类硬约束**：只允许同一作者、同一品类的素材互相混剪，严禁跨作者或跨品类混搭；提供 `spend_rank.json` 或导出的素材报表 CSV 时自动按消耗从高到低优先配对。
3. **清晰分类归档 + 保留原名**：整理素材时按 `<作者>-<品类>/` 自动建目录，文件严格保留原素材标题，方便人工随时增删改。
4. **线性无重合拼接**：支持 `A+B`（默认）以及 3-4 段 `A+B+C` / `A+B+C+D` 线性拼接（不做三明治结构），要求各段内容与画面不重复。
5. **保原人声 + 重配统一 BGM & 转场音效**：内置人声频段聚焦降噪、贯穿全片的统一 BGM（带人声自动闪避）及切点转场音效（SFX），并保护底部合规免责声明不被裁切。
6. **不做去重**：输出标准 `1080x1920 30fps H.264/AAC` 干净成片，去重留给人工自有流程处理。
7. **标准成片命名**：自动输出 `日期-余甘-品类名编号（原素材标题a+原素材标题b）.mp4`。

## 目录结构

```text
viral-product-mashup/
├── SKILL.md                        # 跨模型通用技能指令
├── README.md                       # 安装与使用说明
├── install_windows.ps1             # Windows 一键安装与环境自检脚本
└── scripts/
    ├── organize_and_group.py       # 按作者/品类分类归档 + 生成合法同组配对
    ├── probe_and_scenes.py         # 探测分辨率/时长 + 静音断句 + 镜头切点 + 1秒缩略图拼图
    ├── render_mashup.py            # 9:16 归一化渲染 + 转场 + 人声/BGM/音效混音 + QA 抽帧
    └── export_jianying_draft.py    # 导出剪映/CapCut 原生可编辑草稿（兼容 capcut-cli）
```

## 环境依赖

- Python 3.9+（仅使用标准库，无需 `pip install`）
  - Windows：`winget install Python.Python.3.12`（命令行使用 `python` 或 `py -3`）
  - macOS / Linux：命令行使用 `python3`
- `ffmpeg` 与 `ffprobe`
  - **Windows**：`winget install Gyan.FFmpeg`（或 `choco install ffmpeg` / `scoop install ffmpeg`；安装完成后请重启终端或 AI 客户端使 PATH 生效）
  - **macOS**：`brew install ffmpeg`
  - **Ubuntu/Debian**：`sudo apt-get install ffmpeg`
- **可选剪映命令行增强**：[`capcut-cli`](https://github.com/renezander030/capcut-cli)（需 Node.js ≥ 18，`npm install -g capcut-cli`）。不安装也可直接用 `export_jianying_draft.py` 生成标准明文草稿；推荐搭配 **剪映专业版 5.9.x** 或 **国际版 CapCut** 打开（剪映 6.0+ 会加密本地草稿）。

## 如何在各 AI 工具中安装使用

### Windows 一键安装（推荐）
在 PowerShell 中进入本仓库目录并运行：

```powershell
# 安装到 Antigravity 全局目录（默认）
powershell -ExecutionPolicy Bypass -File .\install_windows.ps1

# 或一次性安装到 Antigravity + Codex + Claude Code
powershell -ExecutionPolicy Bypass -File .\install_windows.ps1 -Target all
```

脚本会自动复制技能文件并检查本机 `python` 与 `ffmpeg` 环境。

### 手动安装路径参考

| AI 工具 | Windows 路径 | macOS / Linux 路径 |
| :--- | :--- | :--- |
| **Google Antigravity** | `%USERPROFILE%\.gemini\config\skills\viral-product-mashup\` | `~/.gemini/config/skills/viral-product-mashup/` |
| **Codex** | `%USERPROFILE%\.codex\skills\viral-product-mashup\` | `~/.codex/skills/viral-product-mashup/` |
| **Claude Code** | `%USERPROFILE%\.claude\skills\viral-product-mashup\` | `~/.claude/skills/viral-product-mashup/` |

### 典型触发话术
- “帮我把 `原素材/` 按作者和品类分类归档，保留原文件名。”
- “从 `青菀-中焦贴` 里挑两条不重合的素材做一条 9:16 混剪，保人声配统一 BGM，按 12.29-余甘-中焦贴1 命名。”
- “把刚才这套剪辑方案直接导出为剪映草稿（放到剪映草稿目录，方便我打开剪映精修）。”
