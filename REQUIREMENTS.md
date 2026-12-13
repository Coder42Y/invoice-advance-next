# Kestrova Bank · 发票融资工作台需求拆解

完整产品范围与交互以 [产品规格](SPEC.md) 和 [系统设计](SYSTEM_DESIGN.md) 为准。本文保留比赛分级与样例基线。

首版完成标准是经办人能从原始单据复核 CASE-001 和 CASE-002，解释每一笔金额，处理异常后提交，由另一人完成 L1 决策。以下均为待实现需求，预期值来自 FRS 或样例推算。

## 1. 验收基线

以 [FRS v1.4](brief/pack-frs.docx) §10 为验收依据。比赛幻灯片第 9 页引用 v1.1，包内和单独下载的 v1.4 正文一致。主数据以 [reference_data](reference_data/) 的 9 个 JSON 为准。以下两案使用 Example + Standard。规则冲突见 [ASSUMPTIONS.md](ASSUMPTIONS.md)。

| MUST 验收项 | [CASE-001](cases/CASE-001/) | [CASE-002](cases/CASE-002/) |
|---|---|---|
| 申请号 / 类型 | IA-APP-26-1101 · 进口 | IA-APP-26-1102 · 出口 |
| 文件 | 申请、发票、采购单、提单各 1 份 | 申请 1、发票 3、采购单 1、运输单 4、宣传页 1 |
| 合格金额 USD | 44,200 | 66,960 + 50,000 + 87,750 = 204,710 |
| 申请额 / 可融资额 / 可用额度 | 35,000 / 35,360 / 380,000 | 190,000 / 174,003.50 / 260,000 |
| 生效上限 → 最终放款建议 USD | 申请额 → 35,000 | 合格金额 × 85% → 174,000 |
| 期限 / 到期日 / 融资后使用率 | 60 天 / 2027-01-17 / 31% | 90 天 / 2027-02-17 / 71.33% |
| 风险与异常 | 0 LOW，无异常 | 10 LOW，T06 MAJOR +10，C00 MINOR +0 |
| 推荐路径 / 提交条件 | L1，满足通用门槛 | L1，另须对 T06 填写确认意见 |

CASE-002 必须能从 NT-24017 回溯到 EUR 62,000 × 1.08，从 NT-24018 回溯到 USD 49,500 货款和 500 运费，从 NT-24019 回溯到 doc_08、doc_09 的 18,000 + 9,000 KG，与开票 30,000 KG 比较得 90%。doc_10 是宣传页，其文字不参与交易计算。

## 2. MUST 工作项与验收

| ID / FRS | 工作项 | 可观察的完成条件 |
|---|---|---|
| M1 · IN、CL | 导入、去重、分类 | 从 cases/ 选目录，按内容分类。申请号为主键，重复导入不增案、不重复计量。仅发票不建案，申请和至少一张发票齐备才开始处理。UNKNOWN 标 C00 并忽略。 |
| M2 · EX | 提取和人工校正 | 遵循下方字段契约，支持跨页明细。低置信关键字段高亮并阻止提交。修改保留初值、改值、原因、操作者和时间，重算受影响的结论。 |
| M3 · NM、CC | 跨单据核对 | 执行下方六项检查。每条异常包含规则、严重度、分数、简述、关联单据和字段。明确区分单票不合格与整案缺件。 |
| M4 · GR、ADV、RK | 确定性计算 | 同一输入得到相同金额、期限、风险、异常。逐票显示采用值、每份运单贡献、发货比例、合格额及排除原因。汇总显示三个上限、实际限制项、取整前后值、期限、到期日、使用率和风险明细。 |
| M5 · UI、OF | 经办人工作台 | 案件页可从汇总数字定位到规则、字段、页码和原文。展示文件类型与置信度、客户提示、异常及建议路径。可改值、确认低置信字段、逐条备注 MAJOR、提交或看到阻塞原因。 |
| M6 · AP、§6 | L1 审批 | 使用 users.json 身份。经办人不能自批，审批期间禁止上传。组长可批准、拒绝或退回，退回清除已有审批并恢复复核。重复决策被拒绝。 |
| M7 · AU、NFR | 审计、输出与失败恢复 | 持久化只追加审计，记录人、时间、动作、状态变化、意见及相关金额和风险前后值。输出逐案 JSON。解析失败可见错误并允许经办人重试，禁止编造金额。 |

### M2 字段契约

按 [extraction_record.schema.json](schemas/extraction_record.schema.json) 的 x-fields-by-type 提取全量字段。文件记录 case_id、file、doc_type、type_confidence、fields。字段必须有 value、confidence、page、source_text，发票号和名称另存 raw。日期用 ISO，金额为数值，币种用 ISO 代码，数量和单位分开。只认印刷内容。

FR-EX-02 中以下关键字段低于配置阈值 0.80 时须人工确认或更正。

| 单据 | 关键字段 |
|---|---|
| 申请 | application_no、application_date、customer_id、applicant_name、transaction_type、invoice_numbers、requested_amount、requested_tenor_days |
| 发票 | invoice_no、invoice_date、seller、buyer、currency、lines、stated_total、payment_terms_days |
| 采购单 | po_no、po_date、total |
| 运输单 | doc_no、port_of_loading、port_of_discharge、shipment_date、invoice_refs、quantity |
| 装箱单 | invoice_ref、gross_weight_kg |

### M3 规则与异常处理

| 规则 | 判断 | 结果 |
|---|---|---|
| C01 | 申请、发票、运输单必需，进口另需采购单，客户要求时另需装箱单 | 缺件 CRITICAL，转 DOCS_REQUESTED |
| T01 | 进口核买方，出口核卖方。名称大写、清标点和公司后缀、压缩空格，按词排序比较，取法定名及别名最高分 | ≥0.90 通过，≥0.80 且 <0.90 为 MAJOR，更低为 CRITICAL 且该票归零 |
| T03 | 申请所列票号与实收票号标准化后比集合 | 缺票 CRITICAL 并补件，多票 MINOR 并排除 |
| T04 | 重算数量 × 单价之和及加运税减折扣后的总额，分别比对，容差 USD 1 | 超差 MAJOR，总额取印刷值与重算值较低者 |
| T06 | 按发票引用合并全部运输单，MT 与 KG 互换，合格比例最高 1 | 无运单 CRITICAL 归零，超 102% 为 MINOR，单位不兼容 MAJOR 按 1 计，短装冲突见 A2 |
| T07 | 采购日 ≤ 开票日，发运日在采购日至申请日之间，票龄按申请日计算 | 未来票或超 90 天 CRITICAL 归零，其余日期顺序错误 MAJOR |

### M4 计算与路由

- 运行时读取 customers、product_policy、approval_matrix、fx_rates。比赛日 2026-11-20 仅用于汇率和 SLA。客户 special_instructions 仅展示。所有算术、名称相似度与风险评分由代码完成，金额中间步骤保留两位小数。
- 合格额按票换算 USD 并乘发货比例，不合格票为零。融资建议取申请额、合格总额 × 融资比例、额度减已用额三者最小值，再取最近的百美元。正数低于 10,000 USD 标 CRITICAL。
- 期限取申请天数、产品上限、客户上限（如有）、各合格票付款期加宽限期的最小值。截短不告警。到期日等于申请日加期限。
- 使用率为（已用额 + 最终建议额）÷ 额度，超过 90% 加 10 分。MAJOR 默认 +10，特殊权重依矩阵，MINOR 为 0。LOW 0–19，MEDIUM 20–44，HIGH ≥45。
- 缺件优先 DOCS_REQUESTED。资料齐全但无可融资金额时 REJECT_RECOMMENDED。命中禁止国家时 AUTO_REJECT_RECOMMENDED。推荐拒绝由人确认。普通 MUST 路径为 L1。

### M5–M7 操作与输出

正常状态为 RECEIVED → PROCESSING → NEEDS_REVIEW → PENDING_L1 → APPROVED / REJECTED。退回转 NEEDS_REVIEW。处理失败转 PROCESSING_FAILED，重试回 PROCESSING。提交要求无未解决 CRITICAL、所有 MAJOR 均有确认意见、所有低置信关键字段已复核。权限与提交门槛须在执行动作时校验。

每案写入 results/<application_no>.json，包含 application_no、route、advance_usd、advance_before_rounding_usd、binding_cap、eligible_value_usd、tenor_days、maturity_date、risk_score、risk_band、levels、flags。route 为推荐路径，与实时状态分开。每条 flag 至少含 rule、severity、points。

## 3. SHOULD 与异常演示

| 顺序 | 样例与直接证据 | 验收目标 |
|---|---|---|
| S1 · [CASE-005](cases/CASE-005/) | 扫描件 PE-3301 印刷总额 32,050，明细合计 30,250。申请另列 PE-3302，缺该票和运输单 | T04 采用较低值，忽略手写内容。C01、T03 触发补件并阻止审批，补件后完整重跑。作为第三个演示案例。 |
| S2 · [CASE-003](cases/CASE-003/) | INV 2026/0042 对应登记库 INV-2026-0042。小麦 395 USD/MT 对比基准 280，Cassmere 为 MEDIUM | D01 排除重复票并加 40，P01 偏高约 41.07% 加 15，国家风险加 10。核对剩余票与提交阻塞。 |
| S3 · [CASE-004](cases/CASE-004/) | Veldra 高风险，交易方与 WL-001 名称近似且不在白名单，装箱单 12,400 kg 对运输单 12,950 kg | 验证 T10、T11、T12、S01 与合规拦截。合规放行后才进入审批，确认命中则拒绝。 |
| S4 · 完整矩阵 | 补齐 T02 当事方、T05 采购关联与超额、T08 币种、T09 商品、D02 近似重复，完善审计筛选 | 金额 >100,000 或中高风险加 L2，>300,000 或高风险或豁免加 L3。同一人只能批一级。CASE-002 在该范围走 L1 → L2。 |

STRETCH 包括降额批准、原文框选、集中度、自动监听新增文件、SLA 计时及政策豁免。排除真实支付、入账、额度回写、生产身份系统、真实名单接口、邮件网关和模型训练。

## 4. 现场交付顺序

按幻灯片第 7–9 页拆分开发时段。FRS 的 3 小时包含非编码环节，实际给出的 UI 与后端时段合计 150 分钟。

1. **UI 60 分钟**。先定 M7 输出及 M2 证据结构，用两案预期数据串起案件选择、摘要、逐票核对、原文定位、经办与审批操作。明确标记示例数据。
2. **后端 90 分钟**。前 30 分钟完成 M1–M2，随后 30 分钟完成 M3–M4，最后 30 分钟接通 M5–M7，核对两案 JSON、未确认阻塞、自批拒绝及退回。先保证 MUST，再扩展 S1–S4。
3. **交付与演示**。准备可运行仓库、启动说明、AI 使用的规格与指导文件、假设清单、已支持案件的真实运行结果。演示 001 正常审批、002 短装复核、005 缺件。云部署能力是评分维度，FRS 允许本地运行。发布、发邮件和部署均不在本次拆解范围。
