# Anima 项目文档

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
    <img src="assets/logo.svg" alt="Anima" width="300">
  </picture>
</p>

Anima 是一个处于概念与架构探索阶段的 AI 角色扮演项目：探索如何通过角色状态、记忆、世界交互与多会话协作，呈现更连续、更具自主性的角色行为。

本目录是项目的全部文档。仓库已有 M1 核心实现（事件模型、模拟时钟、受控状态写入、限知感知、分层记忆、最小编排）与测试；M1 已完成（本地及 Kimi 独立复核通过），M2 尚未开始。

## 文档地图

| 文档 | 内容 | 主要读者 |
| --- | --- | --- |
| [overview.md](overview.md) | 项目目标、产品模式、角色自主性、世界引擎、主/非主意识、记忆与关系 | 所有人 |
| [theory.md](theory.md) | 双过程理论、HEXACO、戈夫曼戏剧理论、生理学事实及各自的适用边界 | 关心设计依据的人 |
| [research.md](research.md) | 记忆与多模型协作的文献分析、四条研究假设、验证设计 | 研究、实验设计 |
| [product.md](product.md) | 网关协议、三种产品形态、三级分发、合规护栏、技术栈 | 产品、部署、合规 |
| [open-questions.md](open-questions.md) | 27 个未定问题，含首版阻塞项 B1–B5 与暂行默认值 | 参与者、实现者 |
| [m1-acceptance.md](m1-acceptance.md) | M1 范围、非目标、验收标准与本地验收状态 | 实现者、审查者 |
| [style-guide.md](style-guide.md) | 文档写作与排版规范：状态标记、术语、表格、引用 | 贡献者、维护者 |
| [glossary.md](glossary.md) | 术语表：自造词的含义、边界与常见误解 | 新读者 |

## 阅读路径

- **第一次了解项目**：[术语表](glossary.md)（先对齐用词）→ [设计概览](overview.md) → [理论与生物学基础](theory.md) → [研究文献分析](research.md) → [产品形态与分发](product.md) → [开放设计问题](open-questions.md)
- **参与实现**：[设计概览](overview.md)（约束）→ [开放设计问题](open-questions.md)（首版阻塞项与暂行默认值）→ [M1 验收标准](m1-acceptance.md) → [产品形态与分发](product.md)（技术栈与分发）→ [文档写作规范](style-guide.md)（写作规范）
- **只关心产品与合规**：[产品形态与分发](product.md) 一篇足够

## 内容约定

文档区分三类内容：

- **已明确原则**：项目发起人明确提出的目标或约束。
- **暂行建议**：为推进原型提出、仍可讨论和修改的方案。
- **开放问题**：尚未决定的事项。

术语说明：“主意识”“非主意识”是描述软件会话职责的暂用术语，不主张它们与人脑中的意识或无意识结构一一对应，完整定义见[术语表](glossary.md)。Anima 是娱乐项目，不是心理评估、诊断或治疗工具；文中引用的心理学与生物学理论只用于启发设计，不代表项目声称复现人类心智或神经系统。

## 维护约定

- 新增、移动或删除文档时，同步更新本页的文档地图。
- 文档之间使用仓库内相对链接；移动文件后检查链接是否失效。
- 文档只使用 `docs/assets/` 下的 logo 变体（`logo.svg`、`logo-dark.svg`、`logo-mark-*.svg`、`logo-stacked-*.svg`）与 `social-preview.png`，不引入其他素材。
