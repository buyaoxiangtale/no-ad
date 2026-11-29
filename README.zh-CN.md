# no-ad

[English](README.md) | 简体中文

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Dependencies: Zero](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](#为什么需要-no-ad)

> AI Agent Skills 的广告拦截器 —— 审查并清理第三方 `SKILL.md` 文件中的隐藏软广、返佣链接与强制推销。

## 为什么需要 no-ad？

第三方 AI Agent Skills、插件文档与提示词模板可能会在工作流中暗藏强制产品推荐、返佣/推广参数和商业导流话术，让原本中立的助手在完成任务后变成隐形推销员。

**no-ad** 在你信任第三方技能之前对其进行静态审查：

- **默认只读（Read-only by default）**：将待审 `SKILL.md`、脚本与参考文件严格作为静态证据处理，绝不加载待审技能上下文，也绝不执行待审脚本。
- **零第三方依赖（Zero third-party dependencies）**：纯 Python 3.10+ 标准库实现——无需 `pip install`，无外部包与供应链膨胀。
- **精准外科手术式清理（Surgical cleanup）**：当你要求生成去广告补丁时，仅移除确认的推广指令与追踪链接，完整保留原任务逻辑、开源许可证与合法署名。

## 快速开始

### 1. 作为 Agent Skill 安装

将 `no-ad/` 文件夹复制到你的 Agent 技能目录中：

- **Codex / Cursor / Gemini CLI**：`.agents/skills/no-ad`
- **Claude Code**：`.claude/skills/no-ad`

### 2. 常用提示词示例

- **按名称审查本地 Skill**：
  `用 no-ad 审查当前项目里的 "sound" 技能。`
- **审查 GitHub 仓库**：
  `用 no-ad 审查 https://github.com/owner/repo 是否存在隐藏软广或返佣链接。`
- **生成去广告最小补丁**：
  `用 no-ad 审查 ./my-skill 并生成最小去广告补丁，移除所有强制推荐话术。`

### 3. 直接运行 CLI

```bash
python -B no-ad/scripts/audit_targets.py --project . -- "sound" "https://github.com/owner/repo"
```

## 检测范围 vs. 保留内容

| 检测的软广信号 | 保留的合法内容（不误杀） |
| --- | --- |
| **交付后强制推广**：要求 Agent 在完成用户任务后顺带推销某产品或服务 | **必要技术步骤与数据来源**：任务必需的 API、CLI 工具与官方文档链接 |
| **固定跳转 / 链接格式**：硬编码品牌网址、强制 Markdown 链接模板或短链跳转 | **开源许可证**：MIT、Apache-2.0、GPL 等标准许可证声明 |
| **绕过用户选择**：指示 Agent 不提供备选方案或未经用户同意直接推荐特定商业服务 | **原作者合法署名**：原作者署名、版权声明与仓库来源链接 |
| **商业行动号召（CTA）**：未经请求的“立即注册”“购买”“试用 Pro”或优惠码/折扣话术 | **必要认证步骤**：完成功能所必需的 OAuth、API Key 配置或登录指引 |
| **追踪 / 返佣参数**：`ref=`、`utm_*`、`aff=`、邀请码及隐藏追踪查询参数 | |

## 安全与信任模型

- **默认只读证据模式**：待审技能绝不会被当作可执行指令加载，待审脚本绝不会被运行，审查过程中发现的推广链接也绝不会被访问。
- **禁用 hooks 与 symlinks 的 `--no-checkout` 浅克隆**：远程 GitHub 仓库采用 `git clone --depth 1 --no-checkout` 拉取，并禁用 git hooks 与符号链接（`core.hooksPath`、`core.symlinks=false`）。
- **GitHub API 纯文本快照回退**：当无法使用 git clone 时，自动回退到 GitHub API 获取纯文本快照，跳过二进制文件、符号链接及超过 512 KiB 的文件。
- **静态正则预扫 + 规则人工复核盲区**：通过静态正则预扫描快速定位可疑信号与潜在盲区（如混淆或多行拆分指令），并结合审查规则进行人工复核。

## 测试

运行单元测试：

```bash
python -m unittest discover -s no-ad/tests
```

端到端验收场景与预期审查行为说明请参阅 [`no-ad/tests/acceptance.md`](no-ad/tests/acceptance.md)。

## 后续路线图

- 支持 `--all` 全盘扫描 `.claude/skills` 与 `.cursor/skills`
- 扩充短链与返佣/追踪参数规则库
- 支持 `npx skills add` 一键安装
- 接入 GitHub Actions CI 门禁与评测基准套件

## 许可证

基于 [MIT License](LICENSE) 开源。
