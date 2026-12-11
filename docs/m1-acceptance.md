# M1 验收标准

> 状态：M1 实现验收（已完成；本地与 Kimi 独立复核通过） · 读者：实现者、审查者 · 依赖：[设计概览](overview.md)、[开放设计问题](open-questions.md)

本文定义 M1 的可检查范围、非目标、验收标准和暂行默认值。它不把 M1 说成完整角色产品；真实 LLM、手机 IM、后台会话和持久化属于 M2+。

## M1 范围

M1 是“最小引擎”，包含：

1. 中性事件模型；
2. 模拟时钟与时钟驱动；
3. 受控状态写入（状态建议 → 状态协调器 → 不可变快照）；
4. 限知感知（客观世界事实 → 视角/位置/注意/疲劳过滤后的主观感知）；
5. 分层记忆（事件、事实/概念、方法习惯、表达习惯、当前工作上下文）；
6. 一条确定性的端到端垂直切片。

## 非目标（M2+）

- 真实 LLM 调用、Prompt 组装、OpenAI/Anthropic/Ollama 适配器；
- 手机 IM 场景、消息送达/已读/未读、打字延迟、通知；
- FastAPI、OpenAI 兼容端点、OneBot 适配器；
- 三类并行后台会话及其模型路由；
- SQLite/FTS5/jieba/numpy/向量检索、持久化、快照；
- 离线追赶、惰性连续状态、显著事件重放、暂停/倍速/跳转的正常玩法；
- 关系动力学、需求/情绪动力学的完整模型；
- 多用户隔离、鉴权、联邦、遥测、规模上限；
- Event bus、插件系统、CLI/HTTP/UI/Docker/CI。

## 验收标准

| 条目 | 标准 | 证据 |
| --- | --- | --- |
| 事件模型 | `Event` 深冻结，嵌套 payload 不可变；`SimTime` 只接受非负整秒 | `test_events.py`、`test_values.py` |
| 模拟时钟 | 时钟单调；墙钟驱动 1:1；手动驱动用于测试；调度与到期顺序确定 | `test_clock.py`、`test_drivers.py` |
| 行动完成 | 完成时间取 `max(预期完成, 实际完成)`；行动不直接推进时钟 | `test_actions.py` |
| 受控状态 | 状态建议带来源/原因/置信度；未来建议延迟提交；只有协调器写入；版本/审计/钳制正确 | `test_state.py` |
| 限知感知 | engine/他人/错位置事实不可见；注意 0 可被 focus 豁免；疲劳降低外周确定性；直接投递可见；无遗漏计数 | `test_perception.py` |
| 分层记忆 | 五类记录；半衰期精确；过期/未来读取；来源与解释分离；强化单调；ASCII/CJK 检索；稳定排序；working context 预算 | `test_memory.py` |
| 最小编排 | 用户消息 → 感知 → 记忆 → MindContext → 裁决 → 调度/完成 → 世界/状态/记忆 | `test_engine.py` |
| 信息边界 | `MindContext` 不含 WorldState/事件日志/审计/记忆 store；隐藏事实和 engine-only reason 不出现在感知、上下文、反馈、记忆 | `test_engine.py` |
| 确定性 | 相同固定 id 脚本两次运行产生相同的 event/state/memory 投影 | `test_engine.py` |
| 架构边界 | core 仅依赖标准库；`time` 只在 drivers；禁止 LLM/网络/存储/tokenizer 导入；下层不导入 engine | `test_architecture.py` |
| 工程卫生 | pytest、ruff check、ruff format --check 通过；core `dependencies = []`；模块有 docstring；无 print/TODO | `test_architecture.py` + 本地命令 |

## M1 暂行默认值

这些默认值用于推进 M1，仍可在 Q7/Q8/Q10–Q14/Q24/Q27 中修改：

- **冲突解决（Q7）**：置信度 > 优先级 > 更早的建议时间 > 来源名字典序较大者优先。
- **记忆衰减（Q24）**：`strength = significance × 0.5^(elapsed / half_life)`；默认半衰期 86400 模拟秒；读取时惰性计算；过期记录强度为 0；不按用户分区。
- **感知确定性（Q14）**：直接投递 1.0；否则非 focus 的 subject 按疲劳减 0.30 × fatigue，再按注意权重封顶 `0.5 + 0.5 × weight`；focus 免除疲劳惩罚但仍受注意权重封顶；注意权重恰好 0.0 时省略，除非 focus 或直接投递。
- **身体漂移（B5/Q8）**：疲劳以每 12 模拟小时 +1.0 的速率上升并在 1.0 截断（默认 0.2 约 9.6 小时到顶）；唤醒度以 2 小时半衰期衰减；心率/呼吸每小时向静息值移动剩余距离的 10%；只通过状态协调器提交。
- **离线与调试（Q27）**：M1 不实现离线追赶、暂停/倍速/跳转的正常玩法；这些是 M2+ 的调试/后续能力。M1 的正常时钟由 `WallClockDriver` 1:1 驱动，测试用 `ManualClockDriver`。
- **持久化**：M1 世界状态与记忆都在进程内；重启丢失是已知限制，SQLite/FTS5 属于 M2+。

## 本地验收结果

- `uv run pytest`：173 passed。
- `uv run ruff check .`：通过。
- `uv run ruff format --check .`：通过。
- `packages/core/pyproject.toml`：`dependencies = []`。
- 构建产物包含 `LICENSE` 与 `License-File: LICENSE`。
- GitHub Actions CI：`.github/workflows/ci.yml` 运行 pytest、ruff、lock 检查和核心包构建。
- Kimi 独立复核：173 passed、垂直切片与确定性回放 2 passed、构建与 wheel 运行验证通过。
- 端到端切片：`test_engine.py::test_vertical_slice_rejects_hidden_information`。
- 确定性回放：`test_engine.py::test_replay_projection_is_deterministic`。
- 架构边界：`test_architecture.py`。
- README/路线图已标记 M1 完成；M2 尚未开始。

## 相关文档

[M1 设计约束](overview.md) · [开放设计问题](open-questions.md) · [研究验证设计](research.md) · [文档首页](README.md)
