# 根因分析验收记录

## 2026-09-14：导入本地 Skill + MCP 取证 + 真实 Codex

- 技能：本机 `bug-analysis-workflow/skills/BUG_ANALYZER.md`，名称 `bug-analyzer`。
- 运行版本：现有 ChatGPT 应用内 Codex **0.153.4**，未替用户安装、升级或重新登录。
- 数据：隔离目录中创建的 `orders.py`、`handler.py`，以及合成的不存在订单编号；不使用真实抓包、业务仓库、日志平台或数据库。
- 复现：独立 Python 运行合成入口，确认抛出 `TypeError: 'NoneType' object is not subscriptable`。
- 取证：通过应用 API 启动真正的内置 MCP stdio 服务，两次 `read_file` 读取代码，取得行号、文件哈希和结果快照。
- 分析：导入 Skill → 启用 → 取证 → 审核扩展快照 → 指定现有 Codex → 确认调用。

### 实际结论

`handler.py:4` 调用 `get_total({}, order_id)`，空字典中不存在目标订单；`orders.py:2` 的 `orders.get(order_id)` 返回 `None`，经 `orders.py:5` 传递后，`orders.py:6` 直接执行 `order["total"]`，触发异常。入口也没有把“订单不存在”转换为明确的未找到结果。

模型给出的修复方向是：明确处理缺失订单的业务语义，返回 404 等预期结果，并为缺失订单补回归；不是仅在崩溃点笼统包异常。

验收断言通过：`source=ai`、`status=DONE`、置信度受宿主限制为 `0.85`，包含实际代码位置、完整 None 来源链、最小修复及验证建议。置信度不代表真实业务修复已经完成。

### 测试中修复的问题

第一次调用实际上已有模型结果，但 CLI 把实验特性/Code Mode 不可用警告编码为 `item.error`，原解析器误判为禁用工具执行。已将“有完整回答的非致命警告”与“真实工具事件、终止失败”分开：真实工具事件仍被阻断；无最终回答的错误仍失败。

修复后复测通过。本次合计 **两次真实模型调用尝试**；未开启 Code Mode、Shell 或任意文件读取权限，未通过修改用户 Codex 配置来消除警告。

### 保存与清理

- 用户请求的 `bug-analyzer` 已导入应用本机扩展注册表并启用；原始文件 SHA-256 前后相同。
- 合成源码、隔离数据库和临时运行目录测试后删除。
- 未查询 SLS、MySQL、WeKnora，未创建 Jira，未写入业务数据或修改系统代理。
- 此验证不代表全部模型、第三方 MCP、真实业务根因、Intel/Windows 或线上写操作已验收。
