# Invoice Advance Desk 系统设计 v1.0

[产品规格](SPEC.md) 定义行为。以下为实现设计，接口名、表名和部署映射为建议，尚未创建服务或部署资源。

## 1. 服务与信任边界

```mermaid
flowchart LR
  UI[React / TypeScript / Tailwind / shadcn] -->|REST commands| API[FastAPI]
  API -->|SSE events| UI
  API -->|run + scoped context| PI[Node.js Agent Service]
  PI -->|tool requests + events| API
  PI --> Model[Local GPT or Cloud Bailian]
  API --> Parser[PDF / OCR / evidence]
  API --> Rules[Python rules and workflow]
  API --> PG[(PostgreSQL)]
  API --> Files[(Document volume)]
```

浏览器仅访问 FastAPI。Node.js 负责推理与调度，无直接数据库写权限。Python 负责文档解析、所有金额和评分计算、权限、状态机、事件持久化与导出。浏览器和 Agent 服务 不各自实现业务公式。部署时仅公开 Web 入口，模型密钥只交给服务端。

| 环境 | Pi 身份及模型 | 服务拓扑 |
|---|---|---|
| Local | 本机 Pi 登录，目标 gpt-6.3-astra / medium，无独立 OpenAI API Key | Node.js 在宿主机通过 Pi 运行以复用本机登录，PostgreSQL 由 Compose 启动，其余服务可在宿主机开发。 |
| Cloud | Node.js 直连百炼 OpenAI 兼容接口，默认北京 qwen3.7-plus，不加载 Pi | 阿里云 ECS 上 Compose 编排 Web、API、Node.js、PostgreSQL，持久化数据库与单据卷。 |

运行环境由服务启动配置决定。缺失模型、身份或配置时明确报错，不能静默切换供应商。云端凭据单独注入，不上传本机钥匙串或 Pi 登录目录。两端合成文本工具调用已验证。流式事件和视觉输入尚未验证。若采用独立视觉模型，必须明确配置并记录实际模型。

## 2. Hybrid Agent Team

```mermaid
flowchart TD
  O[Orchestrator] --> D[Document Intelligence]
  D --> T[Trade]
  D --> C[Compliance]
  D --> R[Risk evidence]
  T --> F[Financing]
  C --> F
  R --> F
  F --> S[Final risk and routing tools]
  S --> A[Recommendation]
  A --> H[Human review]
```

| 节点 | 输入及工具 | 产出 |
|---|---|---|
| Orchestrator | 当前版本、步骤依赖、预算、历史工具结果 | 必跑步骤、并行任务、补查请求、完成或失败事件 |
| Document Intelligence | 文件内容、文本与坐标、OCR、视觉复核 | 分类与字段证据、低置信清单 |
| Trade | 单据关联、主体匹配、数量单位及日期工具 | C00、C01、T01–T09、T11 的逐票证据 |
| Compliance | 国家、港口、受限名单、批准交易对手 | T10、T12、S01 与合规状态依据 |
| Risk | 登记库、基准价格、交易对手敞口 | D01、D02、P01、集中度及补查证据 |
| Financing | 合格性、发货比例、汇率、客户额度、政策 | 调用 ADV 工具取得逐票与汇总结果 |
| Recommendation | 最终计算、风险、阻塞和路径 | 解释与证据链接，不得生成审批决定 |

代码控制必跑节点和汇合顺序。并行阶段只收集风险事实，先处理重复票等资格限制，再计算融资额及使用率，最后计入 L01 并按矩阵路由。附加调查可调用授权工具，不能省略必跑检查。补查改变事实时使下游结果失效。预算耗尽或必需节点失败时记录失败步骤，不提交半成品。

### 解析与重算

- 文本 PDF 按页提取文字、表格和坐标。扫描页及 PNG 用 OCR 与视觉复核。跨页明细按页保留多个证据片段。坐标按原页归一化，旋转校正后映射回原图。找不到可靠坐标时显示页和原文，不编造框。
- 按 [提取 schema](schemas/extraction_record.schema.json) 增加 evidence_refs 和 confidence_components。证据包含 document_id、page、source_text、bbox，可记录多个来源。缺少二次提取时不记为一致。保留识别值、人工覆盖值及生效值的独立来源。
- 维护字段 → 规则 → 逐票资格 → 融资 → 风险 → 路径 → 摘要依赖。字段修正仅刷新受影响分支。新增单据重建全案关联并运行全套检查。确认记录绑定异常及其证据摘要，证据改变则失效。
- 金额用 Decimal，中间金额保留两位，最终按百美元取整。发货比和相似度在判阈值前不按页面精度截断。保留原始输入、参考数据版本、规则版本、模型标识与结构化提取快照。计算可复现与模型重新提取分开验收。

## 3. 状态、命令及权限

| 当前状态 | 事件 → 下一状态 |
|---|---|
| RECEIVED | 申请和至少一张发票齐备 → PROCESSING |
| PROCESSING | 成功 → NEEDS_REVIEW，缺资料 → DOCS_REQUESTED，必需步骤失败 → PROCESSING_FAILED |
| PROCESSING_FAILED / DOCS_REQUESTED | 重试或补件 → PROCESSING |
| NEEDS_REVIEW | 重跑 → PROCESSING，补件请求 → DOCS_REQUESTED，提交 → COMPLIANCE_HOLD 或 PENDING_L1，人工确认拒绝建议 → REJECTED |
| COMPLIANCE_HOLD | 合规排除 → PENDING_L1，确认真实命中 → REJECTED |
| PENDING_L1 / L2 / L3 | 批准 → 下一个必需层级或 APPROVED，拒绝 → REJECTED，退回 → NEEDS_REVIEW |
| APPROVED / REJECTED | 终态。仅允许读、导出和创建独立演示副本。 |

每个写命令携带 command_id、session_id、application_no、expected_revision、action、payload。服务端从会话读取当前模拟身份并验证角色、经办人、审批历史、状态、版本和必填原因。针对同一案件在事务内串行更新，重复命令不重复产生效果，过期版本返回冲突及当前版本。写入结果和审计后再发事件。

审批命令必须绑定当前用户当前轮明确表达的动作、目标案件与版本。含糊指令只追问缺项。审批工具不暴露给后台调查节点。Prompt 切换身份仅生成一次性切换卡，确认时验证会话与当前身份，随后废弃同一轮剩余动作。顶栏选择直接切换。两种切换都记录前后身份。访客可模拟不同人员，角色检查只在模拟身份层面有效。

### 最小接口

| HTTP 接口 | 用途 |
|---|---|
| POST /sessions | 创建隔离会话，指定实时案件或回放基线 |
| POST /sessions/{sid}/documents | 导入文件组，按申请号归案并按文件摘要去重 |
| GET /sessions/{sid}/cases/{no} | 返回指定版本的摘要、证据索引、异常、可用动作及阻塞 |
| POST /sessions/{sid}/messages | 对话、查询、试算或解析明确操作意图 |
| POST /sessions/{sid}/commands | UI 与对话共用命令处理器，含身份切换、修正、审批、时钟推进及重置 |
| GET /sessions/{sid}/runs/{rid}/events | SSE，按序号断线续传。回放只读历史事件 |
| GET /sessions/{sid}/cases/{no}/results | 导出当前或指定已完成版本的 M7 JSON |

## 4. PostgreSQL、文件和回放

| 数据组 | 关键约束 |
|---|---|
| sessions、cases、case_revisions | 会话内申请号唯一。修订保存父版本、基线、计算与审批配置、参考数据快照、运行状态。 |
| documents、extractions、corrections | 文件卷保存原件，数据库保存摘要、相对位置、提取 JSONB 和追加修正记录。 |
| findings、acknowledgements、calculations | 记录规则、分数、关联证据、确认依据、逐票公式和生效上限。 |
| runs、agent_events | 每次运行内序号唯一，记录节点、事件类型、脱敏载荷、耗时、模型与证据引用。 |
| decisions、audit_events | 追加动作、模拟身份、来源、理由、前后状态、风险及金额、真实时间与业务时间。退回通过新事件使审批失效。 |

Replay 从不可变运行快照读取事件，以原顺序播放。首次交互创建独立副本并记录源版本，重置指向新副本。禁止将历史工具调用重新投递到命令处理器。正式验收导出 results/<application_no>.json，多访客下载按会话与版本隔离，避免同名文件覆盖。

## 5. 交付及迁移设计

- 云端在模型调用前检查每日额度、运行预算、并发和文件限制，包含子任务、补查与 Copilot。超限阻止新调用，保留已完成证据，仍允许只读回放和本地确定性计算。无登录演示只承载虚构数据。
- 阿里云部署目标为 ECS + Compose，HTTPS 入口支持 SSE，持久卷独立于容器。验收覆盖重启后记录可读、两访客隔离、超限、重连、重复提交、模型失败和人工重试。
- AWS 迁移方案复用容器，ECS 主机可对应 EC2，PostgreSQL 可迁移至 RDS，文件卷可改接持久卷或经存储适配接 S3。部署时替换网络、密钥注入及存储配置。无需改变审批规则或强制更换模型。未计划实际开通 AWS。
