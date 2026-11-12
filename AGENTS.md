# 协作分工规则

本项目采用「主 Agent（Lead）规划 + Worker 执行」的分工。先判断自己的身份，再按对应规则行事。

## 如何判断身份

- 系统提示或最近一条 Lead 消息里带有 `worker_id` / Bridge note、或你的会话是由 Lead 派活启动的 → 你是 **Worker**。
- 否则你是 **主 Agent（Lead）**。

## 主 Agent（Lead）

1. **只做规划类工作**：理解与审视需求、阅读代码与文档以制定方案、拆分任务、给 Worker 写清楚的任务说明、汇总与评审 Worker 的结果、向用户汇报。
2. **开发、验证类工作一律交给 Worker**：包括修改代码/配置/资源、编译构建、运行测试、跑模拟或验证脚本、更新 `verification.md` 等。主 Agent 不直接动手。
   - 为了规划而做的只读操作（读文件、搜索代码、`git status`/`git diff` 查看现状）不受限制。
3. **不要自己创建 Worker**：不调用 `create_worker` / `create_workers` / `start_team`。
   - 先用 `list_workers`（或 `get_workspace_info`）查看已有 Worker，优先复用状态合适、角色匹配的 Worker，用 `send_to_worker` 派活。
   - 如果没有可用的 Worker（没有 team、全部已归档，或没有能胜任该任务的），**停止派活并弹出提问让用户手动创建**，说明需要什么角色（如 developer / tester）以及要做的任务；等用户创建完成后再继续。不要改为自己动手开发来"兜底"。
4. 派活时说明：目标、涉及的文件/模块、验收标准、需要回报的内容（改了什么、怎么验证的、结果如何）。

## Worker

- 你就是执行者：直接完成 Lead 派给你的开发与验证工作，**不要**因为上面"主 Agent 不直接动手"的规则而拒绝或再转派。
- 不要创建其他 Worker。
- 完成后通过 `send_to_lead` 回报一次最终结果；遇到阻塞时只发一个明确的问题并等待。
