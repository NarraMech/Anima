<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.svg">
    <img src="docs/assets/logo.svg" alt="Anima" width="300">
  </picture>
</h1>

<p align="center">
  <strong>让角色以「有状态且限知」的方式存在。</strong><br>
  <sub>自主 · 限知 · 连续</sub>
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: AGPL-3.0" src="https://img.shields.io/badge/license-AGPL--3.0-blue.svg"></a>
  <img alt="Python 3.14" src="https://img.shields.io/badge/python-3.14-3776AB.svg">
  <img alt="Status: M1 complete" src="https://img.shields.io/badge/status-m1%20complete-brightgreen.svg">
  <a href="https://github.com/NarraMech/Anima/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/NarraMech/Anima/actions/workflows/ci.yml/badge.svg"></a>
  <a href="docs/README.md"><img alt="文档" src="https://img.shields.io/badge/docs-zh-B31B1B.svg"></a>
</p>

> [!IMPORTANT]
> **冲突优先级：世界规则 > 角色意图 > 用户要求。** 角色可以拒绝、延迟、表面答应而另做打算；用户要求不自动成为角色必须执行的命令。

Anima 是一个处于概念与架构探索阶段的 AI 角色扮演项目，尝试回答角色能否以更像人的方式存在：有自己的身体状态、自己的注意、自己的人际关系，并且只依据真正感知到的信息行动。

## 30 秒了解

| 问题 | 回答 |
| --- | --- |
| **这是什么** | 概念与架构探索阶段的 AI 角色扮演项目 |
| **核心机制** | 角色有自己的身体、注意、记忆与关系，只依据感知到的信息行动 |
| **不是什么** | 不是助手产品，不是情感陪伴服务，也不是可运行的产品 |
| **现在能跑吗** | M1 已完成；完整角色（真实 LLM、手机 IM）尚未接通 |
| **技术栈** | Python 3.14 + uv、FastAPI、SQLite + FTS5 + jieba、OpenAI / Anthropic 双协议 |

## 设计主张

1. **自主性**：角色拥有极高的自主权限，可以拒绝、拖延、改做别的事，也可以阳奉阴违；行为由角色自己的意图支配。
2. **限知**：世界引擎持有客观世界状态，角色只拿到经其视角、注意和当前状态过滤后的主观感知；角色不读全图，因此“它不知道什么”是可被维持的。
3. **并行非主意识**：身体、情绪与需求、注意与记忆三类后台会话并行运行，但只能提交带来源、原因和置信度的状态建议；由单一状态协调器合并后写入共享状态。
4. **记忆分层**：事件、事实与概念、方法习惯、表达习惯、当前工作上下文分开处理；衰减锚定模拟时钟而非墙钟；记忆在叙事层不按用户隔离，是否透露由角色自己判断。
5. **关系连续**：关系是多维连续判断，由角色自己理解和更新，不由系统用固定标签或统一好感度决定。

## 架构

```mermaid
flowchart LR
    U["用户 / 适配器"] <-->|消息 / 表达| W["世界引擎"]
    W -->|主观感知| M["主意识"]
    M -->|行动意图| W
    M <-->|检索 / 写入| MEM[("记忆")]

    subgraph BG["并行非主意识"]
        direction TB
        B["身体状态"]
        F["情绪与需求"]
        N["注意与记忆"]
    end

    BG -. 状态建议 .-> C["状态协调器"]
    C -->|共享状态| M

    classDef engine fill:#0E7490,stroke:#0E7490,color:#FFFFFF
    classDef mind fill:#121212,stroke:#121212,color:#FFFFFF
    classDef bg fill:#475569,stroke:#475569,color:#FFFFFF
    classDef store fill:#B45309,stroke:#B45309,color:#FFFFFF
    class W,C engine
    class M mind
    class B,F,N bg
    class MEM store
```

世界引擎只把过滤后的主观感知交给主意识；三类后台会话不能直接行动，只能提交建议，由状态协调器合并后写入共享状态。表达同样是行动，需要经过世界引擎判定与送达。

## 路线图

M1 已完成（本地及 Kimi 独立复核通过）：事件模型、模拟时钟、受控状态写入、限知感知、分层记忆、最小编排。完整角色链路与 M2 场景尚未接通。首版阻塞项 B1–B5 的暂行默认值见[开放设计问题](docs/open-questions.md)。

| 里程碑 | 内容 | 状态 |
| --- | --- | --- |
| **M0** 文档与选型 | 设计文档、技术栈评估 | 已完成 |
| **M1** 最小引擎 | 中性事件模型、模拟时钟、受控状态写入、限知感知、分层记忆 | 已完成 |
| **M2** 单角色跑通 | 手机 IM 场景、世界引擎行动判定、三类后台会话 | 未开始 |
| **M3** 对外接口 | OpenAI 兼容端点、OneBot 适配器 | 未开始 |
| **M4** 对照实验 | 弱模型组合、组件消融、预算匹配 | 未开始 |

M1–M4 的研究验证设计见 [研究文献分析](docs/research.md) 的“建议的验证设计”；M1 的验收标准与本地验收状态见 [M1 验收标准](docs/m1-acceptance.md)；M2–M4 的验收标准在各自启动前补充。

## 开始阅读

- **5 分钟了解**：[设计概览](docs/overview.md) → [术语表](docs/glossary.md)
- **深入设计与理论**：[理论与生物学基础](docs/theory.md) → [研究文献分析](docs/research.md) → [开放设计问题](docs/open-questions.md)
- **参与实现**：[开放设计问题](docs/open-questions.md)（先看 B1–B5）→ [产品形态与分发](docs/product.md) → [M1 验收标准](docs/m1-acceptance.md) → [文档写作规范](docs/style-guide.md)

完整文档地图见[文档首页](docs/README.md)。

## 常见问题

**这是又一个 AI 情感伴侣产品吗？**

不是。Anima 的研究对象是角色运行机制——身体状态、注意、限知、记忆与自主性。它的研究目标不是情感陪伴，但使用场景面向愿意自行琢磨的情感类 AI 玩家。

**现在能跑吗？**

还不能跑完整角色。M1 核心已跑通（事件、时钟、状态、限知感知、分层记忆、最小编排）；但还没有真实 LLM、手机 IM 与后台会话，因此不能跑完整角色。

**需要什么模型？能本地跑吗？**

支持 OpenAI API 与 Anthropic API，也可以指向 Ollama、llama.cpp 等本地的 OpenAI 兼容服务。架构不绑定单一厂商。

**为什么不发布成平台或 App？**

这是非商业的个人研究项目，发布的是软件而不是服务：不托管内容、不运营注册与广场，避免内容合规与运维成本改变项目性质。

## 开发

需要 Python 3.14 与 [uv](https://docs.astral.sh/uv/)。

仓库采用 uv workspace 的 monorepo 布局：

```text
packages/core/   # anima-core：领域核心（当前）
apps/api/        # 以后：FastAPI / OpenAI 兼容端点
apps/web/        # 以后：Web UI
docs/            # 设计文档
```

```bash
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

## 参与

- 想了解全部文档：从[文档首页](docs/README.md)开始
- 想贡献：先读[贡献指南](CONTRIBUTING.md)与[文档写作规范](docs/style-guide.md)
- 发现安全问题：按[安全政策](SECURITY.md)私下报告

## 许可证

本项目以 [AGPL-3.0](LICENSE) 发布。它的网络服务条款要求：即使只以网络服务形式提供修改后的版本，也必须开源。项目不提供任何付费、充值或会员相关的代码钩子。
