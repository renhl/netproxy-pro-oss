# NetProxy Pro

本地 HTTP 调试与接口回归工作台。用一条失败请求建立可重复执行的测试，保留请求、响应、断言和分析依据。后端采用 Python、FastAPI、mitmproxy 和 SQLite，前端采用 Vue 3、TypeScript 和 Vite。

## 从请求到复测

1. 在授权的测试环境中选取请求，检查状态码、响应内容和耗时。可生成可编辑的 Mock 规则，模拟异常返回或延迟。
2. 选择本地规则或已配置的模型。先核对将要提交的内容，再生成边界用例与预期断言。真实请求需要单独确认执行。
3. 诊断失败时，可导入 [缺陷分析 Skill](https://github.com/renhl/bug-analysis-workflow)，补充必要的测试日志。内置只读 MCP 从指定工作区提取带行号的代码快照。审核证据后，由 Codex 给出可能的原因、代码位置和复测建议。
4. 修复后在测试环境重放保存的用例，按状态码和响应字段核对本次结果。模型建议与实际执行结果分别保留。

[查看使用合成订单复现缺陷的记录](docs/ROOT_CAUSE_VALIDATION.md) · [AI 工作流](docs/AI_WORKFLOW_GUIDE.md) · [Skills 与 MCP](docs/SKILLS_MCP_GUIDE.md) · [工作台说明](docs/WORKBENCH_GUIDE.md)

## 本地运行

已使用 Python 3.13、Node.js 20 和 npm 验证。先构建前端，再从 backend 目录启动后端。后端会直接提供构建好的工作台。

```sh
cd frontend
npm ci
npm run check
cd ../backend
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python run.py
```

打开 [本机工作台](http://127.0.0.1:8090/)。默认 API 端口为 8090，调试代理端口为 8889。首次使用可仅运行本地规则，无需模型密钥。若需要 AI 功能，参阅 [接入与模型设置](docs/AI_ACCESS_GUIDE.md) 和 [分析方案](docs/ANALYSIS_PLANS_GUIDE.md)。

## 验证

先完成前端构建。在 backend 目录使用隔离数据目录运行测试，避免读写日常调试记录。

```sh
APP_DATA_DIR="$(mktemp -d)" python -m unittest discover -s tests
```

测试覆盖本地请求回放、Mock、分析计划、模型调用边界、MCP 取证、历史数据与二进制内容处理。

## 使用范围

- 本仓库提供可本地运行的前后端源码。安装包、组织登录服务、城市 IP 数据、测试账号、证书和真实抓包数据均不随源码分发。
- 仅用于自己的应用或明确授权的测试环境。默认监听本机地址。工作台使用本地身份，不适合直接部署到公网。
- 请用合成数据演练。提交模型分析前检查请求头、正文和日志，排除凭据与个人资料。使用外部 MCP 时，逐项核对工具、权限和返回内容。不要将运行数据或证书提交到 Git。
- 相关开源项目包括 [缺陷分析工作流](https://github.com/renhl/bug-analysis-workflow) 和 [埋点校验工具](https://github.com/renhl/buried-test)。

[MIT 许可证](LICENSE)
