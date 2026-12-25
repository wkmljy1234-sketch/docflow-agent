# DocFlow Agent

一个面向财务应付流程的 **企业文档自动化 Agent 作品**：员工上传发票，Agent 完成字段提取、pgvector 制度检索、采购订单核对、风险判断并创建审批任务；财务人员明确批准或驳回后，系统才会写入模拟 ERP。它把 LangChain/LangGraph、MCP、RAG、FastAPI、React、PostgreSQL、Redis 和 Docker 组合成一条可以实际演示的端到端流程。

## 实际演示什么

1. 上传文本型 PDF、TXT 或 Markdown 发票，或直接选择四张合成发票。
2. `deepseek-flash` 将发票提取成结构化字段：供应商、发票号、日期、币种、税号、PO、未税金额、税额、总额。
3. LangGraph 调用真实 stdio MCP 服务：
   - `search_policies`：用本地 BGE 向量在 PostgreSQL/pgvector 中检索采购与财务制度；
   - `lookup_purchase_order`：从模拟 ERP 读取授权采购订单；
   - `create_approval_task`：创建分配给正确岗位的人工审批任务。
4. 9 类确定性规则检查必填字段、日期、算术、PO 必要性、PO 存在性、供应商、税号、币种和授权金额。LLM 负责解释制度与撰写风险摘要，但规则引擎可以提升模型给出的风险等级，模型不能把严重异常降为低风险。
5. 前端显示提取字段、校验清单、制度依据、审批建议、执行时间线与审计事件。
6. 人工批准后，后端调用 `post_invoice_to_erp`。MCP 服务端会再次查询数据库中的审批状态；没有人工批准的工具调用会直接返回 `approval_gate` 错误。
7. 模拟 ERP 入账按 workflow_id 幂等，重复请求返回同一个 posting id；驳回、通知、审批和入账都会写入审计表。

## 架构

```mermaid
flowchart LR
    U[React + TypeScript 工作台] -->|REST| A[FastAPI]
    A --> G[LangGraph invoice agent]
    G --> D[DeepSeek extraction + risk review]
    G --> C[MCP Client]
    C -->|stdio JSON-RPC| S[Business MCP Server]
    S --> P[(PostgreSQL + pgvector)]
    S --> E[Simulated ERP tables]
    A --> R[(Redis dashboard cache)]
    H[Human reviewer] -->|approve / reject| A
    A -->|approved only| C
```

### MCP 工具边界

| 工具 | 作用 | 权限边界 |
|---|---|---|
| `search_policies` | BGE 查询向量 + pgvector cosine 检索 | 只读 |
| `lookup_purchase_order` | 查询模拟 ERP 授权订单 | 只读 |
| `create_approval_task` | 为工作流创建或刷新唯一审批任务 | 只创建待审批任务 |
| `send_notification` | 记录模拟邮件通知 | 不发送真实邮件 |
| `post_invoice_to_erp` | 写入模拟发票入账记录并更新 PO | 服务端检查已记录的人工批准 |

## 四张演示发票的实测路由

| 场景 | 关键字段或异常 | Agent 结果 | 分配审批人 |
|---|---|---|---|
| `clean` | PO-1042；供应商、税号、币种、算术与授权金额全部一致 | 低风险；建议提交人工审批 | Department Head |
| `overcharge` | 发票 13,000.00，超过授权 PO 12,000.00 共 1,000.00 | 高风险；`hold_for_review`；失败规则 `authorized_amount` | Finance Manager |
| `missing_po` | 3,390.00 的发票没有采购订单号 | 高风险；`hold_for_review`；失败规则 `purchase_order_required` | Finance Manager |
| `tax_mismatch` | 发票税号 US-TAX-3099 与 PO-3050 的 US-TAX-3050 不一致 | 高风险；`hold_for_review`；失败规则 `tax_id_match` | Finance Manager |

这些是用于验证控制流的合成场景，不是模型准确率测试。

## 已实际验证的完整流程

- 资料齐全的发票经人工批准后状态变为 `completed`，写入模拟 ERP；审批记录、制度证据、通知和审计事件均存在。
- 超额发票由人工驳回后状态为 `rejected`，`erp_posting` 为空。
- 对未审批的发票直接尝试 `post_invoice_to_erp`，返回 `human approval is required before ERP posting`。
- 对同一审批任务再次提交决定，API 返回 HTTP 409；重复 MCP 入账请求返回同一个 posting id，`idempotent_replay=true`。
- 后端健康检查确认 PostgreSQL、Redis 和 5 个 MCP 工具均可用；Dashboard 第二次读取命中 Redis 缓存。
- React/TypeScript 生产构建通过；PostgreSQL 17 + pgvector 与 Redis 7.4 在 Docker 中健康运行。

结构化证据保存在 [live_verification.json](docs/evidence/live_verification.json)。

## 快速启动

### 方式 A：完整 Docker Compose

仓库提供 PostgreSQL/pgvector、Redis、后端和 Nginx 前端四个服务。首次启动需要下载镜像、安装 Python 依赖、下载 BGE 模型。

```bash
cd outputs/docflow-agent
# 先把轮换后的新密钥写入本地 .env 的 DEEPSEEK_API_KEY
docker compose up -d --build
```

打开 http://localhost:5173 ；API 文档位于 http://localhost:8000/docs 。

> 本次开发实际采用方式 B 验证业务链路；完整四服务 Compose 文件已提供，但容器内首次模型下载和整套镜像构建尚未在本次运行中复用验证。

### 方式 B：Docker 运行数据库，本机运行源代码

需要 Python 3.11 稳定版、Node.js 和 Docker Desktop。

```bash
cd outputs/docflow-agent

# 首次在全新环境安装
python3.11 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 本工作区已有共享稳定环境时
docker compose up -d db redis
export PYTHONPATH=src
export HF_HOME="$PWD/../../work/hf-cache"
export TOKENIZERS_PARALLELISM=false

# 初始化 schema、3 张模拟 PO，并为 3 份制度文件生成 10 条向量切片
../../work/env/bin/python scripts/seed_db.py --reset

# 启动 API；MCP 服务会由后端作为 stdio 子进程启动
../../work/env/bin/uvicorn docflow_agent.api:app --host 127.0.0.1 --port 8000
```

另开终端启动前端：

```bash
cd outputs/docflow-agent/frontend
npm install
npm run dev -- --host 127.0.0.1
```

也可以不打开网页直接运行一张发票：

```bash
PYTHONPATH=src HF_HOME="$PWD/../../work/hf-cache" \
  ../../work/env/bin/python scripts/run_demo.py clean --approve
```

## 测试

```bash
cd outputs/docflow-agent
../../work/env/bin/pytest -q
cd frontend && npm run build
```

当前 6 项单元测试通过，覆盖四类典型发票风险、规则优先级、审批权限阈值、文档类型限制和制度切片。前端 TypeScript 检查与 Vite 构建通过。

## API 摘要

| 方法与路径 | 用途 |
|---|---|
| `GET /api/health` | PostgreSQL、Redis、MCP 工具与模型状态 |
| `GET /api/dashboard` | 聚合统计和最近流程；使用 Redis 短缓存 |
| `POST /api/workflows/process` | 上传文档并运行 Agent |
| `POST /api/workflows/demo/{sample_id}` | 运行内置合成发票 |
| `GET /api/workflows/{id}` | 提取结果、规则、证据、审批与审计详情 |
| `POST /api/workflows/{id}/decision` | 人工批准或驳回 |

## 与 FDE 实习要求的对应关系

- **Python 与工程基础**：类型化数据模型、纯函数规则引擎、异常状态、REST/JSON、SQL、审计与幂等。
- **AI 应用**：LangGraph 工作流、Function Calling 风格的受约束结构化输出、MCP、RAG、文档提取与风险判断。
- **全栈与数据**：FastAPI、React + TypeScript、PostgreSQL/pgvector、Redis、Docker Compose。
- **交付能力**：可操作中文界面、API 文档、合成数据、架构图、测试、可重复验证证据。

## 简历表述参考

- 设计并实现人机协同发票审批 Agent，以 LangGraph 编排文档提取、pgvector 制度 RAG、模拟 ERP 查询、9 类确定性校验和审批任务创建；4 类合成场景均按预期路由风险与审批岗位。
- 将 5 个业务能力封装为 MCP 工具，并在工具服务端实现强制审批门与幂等入账；验证未审批请求被拒绝、重复审批返回 409、重复 ERP 请求复用同一 posting id。
- 使用 FastAPI、React + TypeScript、PostgreSQL + pgvector、Redis 和 Docker 构建全栈演示，加入 Redis Dashboard 缓存、随机载荷审计、失败状态与人工决定记录。

## 明确边界

- ERP、邮件、审批人均为本地模拟数据，不连接真实付款、银行或企业邮箱。
- PDF 仅支持可提取文字的文档；扫描图片 OCR、真实 SSO/RBAC、异步消息队列和云部署属于后续扩展，不在当前已实现范围内。
- 页面和 README 不应把当前演示描述为生产财务系统或真实客户案例。
