---

## title: Atelier AI 用户体系与商业化设计

date: 2026-06-28
status: A1–A3 已实现（Firebase Auth + Firestore）
audience: 产品、工程、运营
related:

- ./GCP_COST_ANALYSIS.md
- ./ATELIER_AI_PRODUCT_INTRO.md
- ./SSE_MIGRATION_EVALUATION.md

# Atelier AI 用户体系与商业化设计

> **范围说明：** 本文档仅描述产品与架构设计，不包含代码实现。实现按 **A1 → A2 → A3 → A4** 循序渐进交付，每一阶段均可独立上线、独立验证价值。

---

## 1. 设计目标

### 1.1 业务目标


| 目标        | 说明                                         |
| --------- | ------------------------------------------ |
| **身份与隔离** | 注册用户拥有独立作品库与操作历史，支撑 B2B 客户「方案可追溯」诉求        |
| **可观测**   | 运营与产品能看清「谁在用、用了什么、用了多少」，为定价与功能迭代提供数据       |
| **可持续盈利** | 在真实 GCP 成本结构下，通过订阅 + 积分机制覆盖 AI 推理费用并保留合理毛利 |
| **低摩擦上手** | MVP 先解决「能登录、数据不丢」，付费与限流后置，避免过早阻碍种子用户       |




### 1.2 非目标（当前阶段）

- 不做完整 CRM / 工单系统（A3 反馈为轻量入口）
- 不做多租户企业 SSO（可列入 A4 之后）
- 不在 A1 引入积分扣减与支付（避免与鉴权改造耦合）



### 1.3 成本锚点（来自 GCP 成本分析）

单次操作粗估（USD，详见 [GCP_COST_ANALYSIS.md](./GCP_COST_ANALYSIS.md)）：


| 操作                 | 粗估/次       | 备注                    |
| ------------------ | ---------- | --------------------- |
| 设计工坊（Start Design） | $0.10–0.30 | Flash 多轮 + 1 张图 + RAG |
| 全景织造师（仅成图）         | $0.08–0.15 | 1 次视觉分析 + 2 张图        |
| 全景织造师 / 作品库视频      | $3.20–6.40 | Veo 8s，400 错误可能双倍     |
| 服装三视图              | $0.08–0.12 | 2 张图                  |
| setup-rag（一次性）     | $10–50+    | 运维成本，不计入用户计费          |


**关键结论：** 视频类操作成本约为成图类的 **20–40 倍**，必须在 A4 积分模型中单独定价或单独套餐权益。

---



## 2. 总体架构愿景

```mermaid
flowchart TB
  subgraph client [Web 客户端]
    UI[React UI]
    AuthUI[登录 / 注册]
    AdminUI[管理后台 A2]
    FeedbackUI[反馈入口 A3]
  end

  subgraph api [FastAPI REST + SSE]
    AuthMW[鉴权中间件 A1]
    Workflows[POST /api/workflows/*]
    SSE[GET /api/jobs/id/events]
  end

  subgraph data [数据层]
    Users[(users)]
    Sessions[(design_sessions)]
    Library[(library_items + user_id)]
    AuditLog[(audit_events A2)]
    Usage[(usage_records A2)]
    Feedback[(feedback A3)]
    Billing[(subscriptions + credits A4)]
  end

  subgraph external [外部服务]
    IdP[身份提供商\nGoogle / 邮箱 magic link]
    Stripe[Stripe 订阅 A4]
    GCS[GCS 媒体]
    Vertex[Vertex AI]
  end

  UI --> AuthMW
  UI --> Workflows
  Workflows --> SSE
  AuthUI --> IdP
  AuthMW --> Users
  AuthMW --> Library
  AuthMW --> Sessions
  api --> AuditLog
  api --> Usage
  api --> Vertex
  api --> GCS
  Billing --> Stripe
```



**原则：**

1. **用户 ID 自 A1 起贯穿作品库、会话、日志**（`user_id` 外键，禁止仅依赖 IP / 匿名 cookie）
2. **用量记录在 A2 落地**，A4 再挂接扣费逻辑（避免重复改造）
3. **管理后台与主站 UI 分离路由**（`/admin`），独立权限校验

---



## 3. 分阶段 MVP 路线图


| 阶段     | 名称      | 核心交付                 | 用户可见变化                       | 预估工期  |
| ------ | ------- | -------------------- | ---------------------------- | ----- |
| **A1** | 身份与数据归属 | 注册登录、作品库绑定用户         | 登录后看到自己的作品；未登录可浏览落地页，使用功能需登录 | 2–3 周 |
| **A2** | 运营可观测   | 管理后台、行为日志、Agent 用量统计 | 仅管理员可见；产品/运营可分析使用体量          | 2–3 周 |
| **A3** | 用户反馈    | 产品建议与问题反馈入口          | 用户提交反馈；管理员查看与标记状态            | 1–2 周 |
| **A4** | 订阅与积分   | 套餐、积分包、扣费与限流         | 免费档额度、付费升级、余额不足提示            | 3–5 周 |


各阶段 **可独立发布**；A2 依赖 A1 的用户表；A4 依赖 A2 的用量记录。

---



## 4. A1：用户鉴权与作品库归属



### 4.1 目标

- 用户可注册/登录，会话持久化（JWT 或 session cookie）
- 作品库、设计会话、元数据（标题/备注/收藏）与 `user_id` 绑定
- 工作流经 **REST 启动作业 + SSE 事件流**（`POST /api/workflows/`* → `GET /api/jobs/{id}/events`）在鉴权后执行；匿名用户仅可访问落地页与静态内容



### 4.2 身份方案（推荐）


| 方案                               | 优点                             | 缺点           | 建议         |
| -------------------------------- | ------------------------------ | ------------ | ---------- |
| **Google OAuth + 邮箱 Magic Link** | 服装行业用户常用 Google；Magic Link 免密码 | 需邮件服务        | **MVP 首选** |
| 邮箱 + 密码                          | 传统                             | 密码安全、重置流程成本高 | A4 前可不做    |
| 企业 SSO (SAML)                    | 大客户                            | 集成重          | A4 之后      |


**技术选型建议：**

- 自建：`FastAPI` + `python-jose` + PostgreSQL `users` 表
- 或托管：**Firebase Auth** / **Supabase Auth**（与 GCS 同 GCP 生态，减少运维）



### 4.3 数据模型（A1 最小集）

```
users
  id            UUID PK
  email         VARCHAR UNIQUE
  display_name  VARCHAR
  avatar_url    VARCHAR NULL
  role          ENUM('user', 'admin') DEFAULT 'user'
  created_at    TIMESTAMPTZ
  last_login_at TIMESTAMPTZ

library_items（现有 GCS 元数据扩展）
  ... 现有字段 ...
  user_id       UUID FK → users.id NOT NULL
  （迁移：历史匿名数据可标记 user_id=NULL，仅管理员可见或设保留期后清理）

design_sessions（可选，A1 建议一并引入）
  id            UUID PK
  user_id       UUID FK
  workflow      VARCHAR  -- marketing | fabric_weaver | garment_three_view
  started_at    TIMESTAMPTZ
  prompt_summary TEXT NULL  -- 截断后的简报摘要，供 A2 统计
```



### 4.4 API / SSE 工作流改造要点

实时通信已采用 **Job + SSE** 模式（详见 [SSE_MIGRATION_EVALUATION.md](./SSE_MIGRATION_EVALUATION.md)）：上行走 REST，下行走 SSE；无全局长连接。


| 触点                                   | A1 行为                                                 |
| ------------------------------------ | ----------------------------------------------------- |
| `GET /api/library/*`                 | 仅返回当前 `user_id` 下的条目                                  |
| `PATCH/DELETE /api/library/items/*`  | 校验 `user_id` 与条目归属                                    |
| `POST /api/workflows/start-design` 等 | 请求头校验 token；创建 job 时绑定 `user_id`；SSE 流仅允许 job 归属者订阅   |
| `GET /api/jobs/{job_id}/events`      | 校验 token 与 job 归属；`usage` 类 SSE 事件预留 `user_id`（A2 写入） |
| GCS 路径                               | 建议 `library/{user_id}/{session_id}/...` 便于隔离与审计       |


**Cloud Run 部署注意：** SSE 需 **session affinity**（同一 job 的 POST 与 events 请求须路由至同一实例）；详见 DEPLOY 与 SSE 迁移文档。

### 4.5 前端（A1）


| 页面       | 变更                         |
| -------- | -------------------------- |
| 落地页 `/`  | 保持公开；CTA 跳转登录或设计工坊         |
| 设计工坊等工作流 | 未登录 → 跳转登录页，登录后回跳          |
| 作品库      | 仅展示当前用户数据                  |
| 导航       | 增加「登录 / 账户」入口；登录后显示头像或邮箱缩写 |




### 4.6 A1 验收标准

- [ ] 新用户注册后，设计工坊生成的成图仅出现在自己的作品库
- [ ] 用户 A 无法通过 API 访问用户 B 的作品库条目
- [ ] 历史匿名数据有明确迁移或过期策略（文档化）
- [ ] 未带有效 token 时，`POST /api/workflows/*` 返回 401；无权订阅他人 job 时 `GET /api/jobs/{id}/events` 返回 403



### 4.7 A1 风险与缓解


| 风险             | 缓解                                                                                                  |
| -------------- | --------------------------------------------------------------------------------------------------- |
| 现有 GCS 库无用户维度  | 一次性迁移脚本 + 30 天保留期公告                                                                                 |
| SSE 跨实例 job 丢失 | Cloud Run 启用 session affinity；job 状态暂存于进程内存，多 worker 时保持 `--workers 1`                              |
| REST/SSE 鉴权    | `POST` 与 `GET .../events` 均携带 `Authorization: Bearer`（`@microsoft/fetch-event-source` 支持自定义 Header） |


---



## 5. A2：管理后台与使用可观测



### 5.1 目标

管理员可：

1. 查看注册用户列表与基本画像（注册时间、最近活跃）
2. 查看用户操作行为日志（审计级，非调试级 Agent 全文日志）
3. 查看各用户、各工作流的 **Agent / API 调用次数与估算成本**，掌握使用体量



### 5.2 角色与权限


| 角色            | 权限                                 |
| ------------- | ---------------------------------- |
| `user`        | 仅自己的作品库与工作流                        |
| `admin`       | `/admin` 全部只读 + 反馈处理（A3）+ 用户封禁（可选） |
| `super_admin` | 角色分配、系统配置（A4 套餐配置）                 |


首版可仅 `user` / `admin` 两档。

### 5.3 审计事件模型（`audit_events`）

记录 **产品/运营关心的用户行为**，与 Agent 内部 `function_call` 日志分离：

```
audit_events
  id            UUID PK
  user_id       UUID FK NULL  -- 未登录行为可为 NULL
  event_type    VARCHAR       -- 见下表
  workflow      VARCHAR NULL
  session_id    UUID NULL
  metadata      JSONB         -- 如 workflow 筛选、是否含视频
  ip_hash       VARCHAR NULL  -- 隐私：存 hash 非明文 IP
  created_at    TIMESTAMPTZ
```

**建议** `event_type` **枚举：**


| event_type                   | 触发时机                                       |
| ---------------------------- | ------------------------------------------ |
| `auth.login` / `auth.logout` | 登录登出                                       |
| `workflow.start`             | 各 `POST /api/workflows/*` 成功受理并返回 `job_id` |
| `workflow.complete`          | 工作流终态（成功/失败）                               |
| `library.view`               | 打开作品库（可选，用于活跃度）                            |
| `library.meta_update`        | 保存标题/备注                                    |
| `library.delete`             | 删除作品                                       |
| `video.request`              | 发起视频生成（高成本，单独统计）                           |




### 5.4 用量记录（`usage_records`）— A4 扣费的基础

每次产生 **可计费 GCP 调用** 时写入一条记录（A2 先记录、A4 再扣积分）：

```
usage_records
  id              UUID PK
  user_id         UUID FK
  session_id      UUID NULL
  workflow        VARCHAR
  operation       VARCHAR   -- flash_text | flash_image | veo_video | bq_embedding
  quantity        INT       -- 如图片张数、视频秒数
  estimated_cost_usd  DECIMAL(10,4)  -- 按 GCP_COST_ANALYSIS 公式预估
  credits_charged INT DEFAULT 0      -- A4 启用后写入
  created_at      TIMESTAMPTZ
```

**与工作流映射（默认估算参数）：**


| workflow           | operation   | quantity 含义 | 默认 estimated_cost   |
| ------------------ | ----------- | ----------- | ------------------- |
| marketing          | flash_text  | Agent 轮次    | 按 token 累计或按次 $0.02 |
| marketing          | flash_image | 张数          | $0.039/张            |
| fabric_weaver      | flash_text  | 分析次数        | $0.02/次             |
| fabric_weaver      | flash_image | 张数          | $0.039/张            |
| fabric_weaver      | veo_video   | 秒数          | $0.40/秒             |
| garment_three_view | flash_image | 张数          | $0.039/张            |
| library            | veo_video   | 秒数          | $0.40/秒             |


实现可在 `genai_client.py` 返回处统一 hook，避免各 Agent 散落记账逻辑。

### 5.5 管理后台功能清单（`/admin`）



#### 5.5.1 用户管理


| 功能     | 说明                                                             |
| ------ | -------------------------------------------------------------- |
| 用户列表   | 邮箱、显示名、注册日、最近登录、累计会话数                                          |
| 用户详情   | 作品库数量、各工作流次数、累计估算成本、最近 20 条 audit                              |
| 搜索/筛选  | 按邮箱、注册日期、是否活跃（7 日内有 workflow.complete）                         |
| 封禁（可选） | `users.status = suspended`，拒绝 `POST /api/workflows/*` 与 SSE 订阅 |




#### 5.5.2 使用体量仪表盘


| 指标              | 维度                   |
| --------------- | -------------------- |
| DAU / WAU / MAU | 时间                   |
| 各工作流调用次数        | 日/周，workflow 拆分      |
| 成图张数、视频条数       | 日/周                  |
| 估算 GCP 成本       | 日/周，与用户 tier（A4 后）交叉 |
| Top 10 活跃用户     | 周期可选                 |
| 视频占比            | 成本结构监控（Veo 是毛利杀手）    |




#### 5.5.3 行为日志查询

- 按 `user_id`、`event_type`、时间范围筛选
- 导出 CSV（运营分析）
- **不**在后台默认展示完整 Agent prompt（隐私与体积）；需要时 A2+ 可做「工单关联调试」



### 5.6 A2 验收标准

- [ ] 仅 `admin` 可访问 `/admin` 及对应 API
- [ ] 每次工作流完成，`usage_records` 有对应条目且 `estimated_cost_usd` 与文档公式偏差 < 50%（允许粗估）
- [ ] 仪表盘「今日设计工坊次数」与 audit `workflow.complete` 一致
- [ ] 管理员可定位任一用户的「本月全景织造师 + 视频」次数

---



## 6. A3：反馈与产品建议



### 6.1 目标

用户可向产品提交建议、问题或需求；管理员可查看、分类、关闭循环。

### 6.2 数据模型

```
feedback
  id            UUID PK
  user_id       UUID FK NULL   -- 允许未登录反馈需留邮箱
  email         VARCHAR NULL
  category      ENUM('bug', 'feature', 'billing', 'other')
  title         VARCHAR(200)
  body          TEXT
  status        ENUM('open', 'triaged', 'planned', 'done', 'closed')
  admin_note    TEXT NULL
  created_at    TIMESTAMPTZ
  updated_at    TIMESTAMPTZ
```



### 6.3 用户端


| 入口        | 说明                        |
| --------- | ------------------------- |
| 页脚 / 账户菜单 | 「反馈与建议」                   |
| 表单        | 分类、标题、正文；已登录自动带 `user_id` |
| 我的反馈（可选）  | 查看自己提交的历史与状态              |




### 6.4 管理端

- 反馈列表：状态、分类、用户、时间
- 状态流转 + 内部备注（不对用户展示备注，或 A3+ 可选通知）



### 6.5 A3 验收标准

- [ ] 登录用户提交反馈后，管理员在后台可见
- [ ] 状态可从 `open` 更新为 `done`
- [ ] 防刷：同一用户每小时最多 N 条（如 5）

---



## 7. A4：订阅、积分与盈利模型



### 7.1 商业化原则

1. **成本对齐：** 积分单价应覆盖 GCP 直接成本 + 云基础设施摊销 + 目标毛利率
2. **视频单独计价：** Veo 不可与「一次设计」同价
3. **免费档培育习惯：** 有限额度让用户体验完整工作流，而非永久免费全功能
4. **B2B 友好：** 支持团队席位与发票（可 A4.1 / A4.2 迭代）



### 7.2 积分与操作映射（建议初版）

以 **1 积分 ≈ $0.01 用户侧价值** 为锚点（可调）：


| 操作             | 建议扣积分   | 对应粗估成本 | 毛利示意    |
| -------------- | ------- | ------ | ------- |
| 设计工坊（1 次完整会话）  | 25–35   | ~$0.20 | ~40–60% |
| 全景织造师（仅成图，2 张） | 15–20   | ~$0.12 | ~40%    |
| 服装三视图（1 次）     | 12–15   | ~$0.10 | ~40%    |
| 动态视频（8 秒）      | 350–450 | ~$3.20 | ~10–25% |
| 作品库视频（8 秒）     | 350–450 | ~$3.20 | 同上      |


视频毛利低，可通过：**更高积分单价**、**仅 Pro 套餐含视频额度**、或 **视频单独购买积分包** 改善。

### 7.3 套餐草案（参考市面 AI 设计 / SaaS 产品）


| 套餐             | 月费（USD） | 月赠积分                  | 权益摘要                |
| -------------- | ------- | --------------------- | ------------------- |
| **Free**       | $0      | 50（约 2 次设计工坊或 1 次织造师） | 无视频；作品库 30 天        |
| **Studio**     | $49     | 500                   | 全工作流；含 1 条视频额度/月    |
| **Team**       | $149    | 2000                  | 3 席位；含 5 条视频/月；优先支持 |
| **Enterprise** | 定制      | 定制                    | SSO、专属部署、合同发票       |


**年付：** 约 2 个月赠送（常见 SaaS 做法）。

**积分包（加油包）：** $20 = 200 积分，$80 = 1000 积分（Studio 用户可购，Free 不可购视频类操作）。

### 7.4 盈亏测算示例（Studio 档）

假设 Studio 用户月均消耗：**8 次设计工坊 + 4 次织造师 + 2 次三视图 + 1 条视频**

```
成图类成本 ≈ 8×0.20 + 4×0.12 + 2×0.10 = $2.08
视频成本   ≈ $3.20
基础设施摊销 ≈ $2–5/活跃用户（Cloud Run、GCS、BQ 检索）
合计成本   ≈ $7–10
收入       = $49
毛利       ≈ $39–42（约 80%）— 未计人力与支付手续费
```

若用户 **视频滥用**（如月 10 条视频）：成本 +$32，毛利骤降 → **必须在 A4 对视频单独限流或高价扣积分**。

### 7.5 数据模型（A4）

```
subscriptions
  id            UUID PK
  user_id       UUID FK
  plan_id       VARCHAR       -- free | studio | team | enterprise
  stripe_sub_id VARCHAR NULL
  status        ENUM('active', 'past_due', 'cancelled')
  current_period_start / end

credit_balances
  user_id       UUID PK
  balance       INT           -- 当前可用积分
  updated_at    TIMESTAMPTZ

credit_transactions
  id            UUID PK
  user_id       UUID FK
  delta         INT           -- 正为充值/赠送，负为消耗
  reason        VARCHAR       -- subscription_grant | pack_purchase | usage_charge | admin_adjust
  usage_id      UUID NULL FK → usage_records
  created_at    TIMESTAMPTZ

plan_limits（配置表）
  plan_id       VARCHAR PK
  monthly_credits INT
  video_allowed   BOOLEAN
  max_video_per_month INT
```



### 7.6 扣费流程（A4）

```mermaid
sequenceDiagram
  participant U as User
  participant API as REST API
  participant SSE as SSE stream
  participant CR as Credits Service
  participant G as genai_client
  participant DB as usage_records

  U->>API: POST /api/workflows/fabric-weaver/images
  API->>CR: estimate_charge(workflow)
  CR-->>API: required_credits
  alt balance sufficient
    API-->>U: 202 job_id + stream_url
    U->>SSE: GET /api/jobs/{id}/events
    API->>G: invoke agents
    loop Agent events
      G-->>SSE: emit log / artifact / ...
      SSE-->>U: SSE event
    end
    G-->>API: result + actual usage
    API->>DB: insert usage_records
    API->>CR: commit_charge(actual)
    SSE-->>U: event done + remaining_balance
  else insufficient
    API-->>U: 402 INSUFFICIENT_CREDITS
  end
```



**预扣 vs 后扣：** 视频类建议 **预扣上限**（按 8 秒），失败时部分退还；成图类可后扣按实际张数。

### 7.7 前端（A4）

- 账户页：当前套餐、积分余额、用量明细（本月各工作流次数）
- 升级 CTA：余额不足时 modal 引导升级或购买积分包
- Stripe Checkout / Customer Portal 集成



### 7.8 A4 验收标准

- [ ] Free 用户超额操作收到明确提示，不产生 GCP 调用
- [ ] Studio 订阅成功后自动发放月积分
- [ ] `usage_records.credits_charged` 与 `credit_transactions` 可追溯对账
- [ ] 管理员仪表盘可看到「收入 vs 估算 GCP 成本」趋势（粗算）

---



## 8. 安全、隐私与合规


| 项    | 要求                                 |
| ---- | ---------------------------------- |
| 认证   | HTTPS only；token 短期有效 + refresh    |
| 作品库  | 严格 `user_id` 隔离；对象存储路径不可猜测         |
| 日志   | Agent 日志含用户 prompt，后台默认不批量导出       |
| 个人信息 | 邮箱仅管理员可见；导出符合最小必要                  |
| 支付   | PCI 由 Stripe 承担；不存卡号               |
| 数据保留 | 作品库 30 天策略延续；注销账号 30 天内删除数据（政策文档化） |


---



## 9. 技术栈建议汇总


| 层级    | A1                      | A2                         | A3         | A4                      |
| ----- | ----------------------- | -------------------------- | ---------- | ----------------------- |
| 数据库   | PostgreSQL（或 Firestore） | 同上 + 聚合查询                  | feedback 表 | subscriptions + credits |
| 鉴权    | Firebase Auth / 自建 JWT  | admin role                 | 同 A1       | Stripe webhook          |
| 后台 UI | —                       | React `/admin` 或 Retool 初版 | 反馈模块       | 套餐配置页                   |
| 监控    | —                       | 仪表盘 + 可选 BigQuery 导出       | —          | 收入/成本看板                 |


---



## 10. 与现有代码的衔接点


| 模块        | 文件/位置                                                               | 改造阶段                            |
| --------- | ------------------------------------------------------------------- | ------------------------------- |
| 作品库 API   | `src/ai_fashion_house/web/api.py`、`utils/library.py`                | A1 加 `user_id`                  |
| 工作流 REST  | `api.py` — `POST /api/workflows/*`                                  | A1 鉴权；A2 审计；A4 扣费预检             |
| Job / SSE | `web/jobs.py`、`web/sse.py`、`web/workflows.py`                       | A1 job 绑定 `user_id`；A2 审计；A4 扣费 |
| GCP 调用    | `genai_client.py`                                                   | A2 统一 `usage` hook              |
| 前端流式      | `ui/src/contexts/AgentStreamContext/`、`lib/agentStream.js`Firestore | A1 请求带 token；A4 余额不足处理          |
| 前端路由      | `ui/src/main.jsx`                                                   | A1 登录页；A2 `/admin`              |
| 环境变量      | 新增 `DATABASE_URL`、`STRIPE_*`、`JWT_SECRET` 等                         | 分阶段                             |


---

Firestore

## 11. 开放问题（实施前需产品确认）

1. **未登录是否允许「试用 1 次」？** 若允许，需防刷（IP + 设备指纹）且成本可控
2. **历史匿名作品库数据归属策略？** 丢弃 vs 合并 vs 短期公开
3. **Team 席位是否共享积分池？** 建议共享，由 owner 管理
4. **中国区支付？** 若目标用户含国内工厂，Stripe 之外是否接入微信支付（A4.2）
5. **视频是否进入 Free 档？** 建议 **否**

---



## 12. 文档修订记录


| 版本  | 日期         | 说明                                                |
| --- | ---------- | ------------------------------------------------- |
| 0.1 | 2026-06-28 | 初稿：A1–A4 分阶段设计，对齐 GCP 成本与产品文档                     |
| 0.2 | 2026-06-28 | 实时通信由 WebSocket 改为 REST + SSE Job 模式，同步鉴权/审计/扣费触点 |


---

*下一步建议：评审 A1 身份方案（Firebase vs 自建）与数据库选型后，再启动 A1 工程任务拆分（Issue / Epic）。*