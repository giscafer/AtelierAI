# 大陆网络访问与双模式鉴权设计

> 状态：已实现（`AUTH_CLIENT_MODE` / `VITE_AUTH_CLIENT_MODE`）  
> 关联：`DEPLOY.md`、`docs/USER_SYSTEM_DESIGN.md`、`docs/BILLING_CREDITS_OPS.md`

## 1. 背景与目标

Atelier AI 部署在 GCP Cloud Run，身份与用户在 **Firebase Auth + Firestore**。大陆用户浏览器若直接加载 Firebase Web SDK，会访问 `identitytoolkit.googleapis.com`、`securetoken.googleapis.com`、`accounts.google.com` 等域名，常被 GFW 拦截或极不稳定。

**目标：**

1. **大陆版（`proxy`）**：浏览器只访问自有主站域名；注册/登录/刷新 Token 由 **Cloud Run 后端代调 Firebase Identity Toolkit REST**；会话用 **HttpOnly Cookie**。
2. **海外版（`sdk`）**：保留现有 **Firebase Web SDK**（Google OAuth + Magic Link + Bearer Token）。
3. **混合版（`hybrid`，大陆推荐）**：邮箱密码走 proxy（Cookie），**同时**保留 Google 登录（Firebase SDK + Bearer）；有 VPN 的用户可选 Google，无 VPN 用户用邮箱密码。
4. **同一套代码**，通过环境变量切换，便于国内/海外分别构建或同镜像不同 env 部署。
5. **系统性处理**大陆访问链路：入口、媒体、字体、SSE、鉴权。

---

## 2. 大陆网络访问全景

### 2.1 浏览器必须可达的资源

| 资源 | 默认实现 | 大陆风险 | 缓解方案 |
|------|----------|----------|----------|
| 主站 HTML/JS/CSS | Cloud Run 或自定义域名 | `*.run.app` 常被墙 | 自定义域名 + Cloudflare/CDN 反代 |
| REST API | 同域 `/api/*` | 依赖主站可达 | 同上 |
| SSE 工作流 | 同域 `POST /api/workflows/*` | 长连接易断/慢 | 同域 + `session-affinity`；已有单连接 SSE |
| 作品库媒体 | 默认 GCS 签名 URL | `storage.googleapis.com` 被墙 | **`LIBRARY_USE_API_PROXY=1`**（同域代理） |
| 鉴权（SDK 模式） | Firebase Web SDK | Google API 被墙 | **`AUTH_CLIENT_MODE=proxy`** |
| 字体 | Google Fonts CDN | `fonts.googleapis.com` 慢/失败 | **@fontsource 自托管**（构建进 bundle） |
| Google 登录 | `signInWithPopup` | 不可用 | hybrid 模式保留（需 VPN）；proxy 隐藏 |
| Magic Link | 邮件内链 + SDK | 邮件可达但完成登录仍调 Google API | proxy/hybrid 改用邮箱密码 |

### 2.2 仅服务端访问（用户无感）

以下由 Cloud Run 通过 ADC 访问，**不经过用户浏览器**，大陆用户无需翻墙：

- Vertex AI（Gemini / Imagen / Veo）
- BigQuery（MET RAG）
- GCS 读写
- Firestore
- Firebase Admin（验 Token、用户同步）
- Firebase Identity Toolkit REST（**仅 proxy 模式后端**）

### 2.3 推荐大陆生产配置清单

```env
# 后端
AUTH_CLIENT_MODE=hybrid
FIREBASE_WEB_API_KEY=<Firebase Console Web API Key>
LIBRARY_USE_API_PROXY=1
AUTH_COOKIE_SECURE=1
# AUTH_SESSION_SECRET=<随机长串，生产务必设置>

# 前端构建（Docker ARG / ui/.env）
VITE_AUTH_CLIENT_MODE=hybrid
# hybrid 需配置 VITE_FIREBASE_*（Google 登录）；邮箱密码不依赖客户端 Firebase

# 入口：用户访问 https://atelier.example.com，勿暴露 *.run.app
```

纯 proxy（无 Google 登录）可设 `AUTH_CLIENT_MODE=proxy` / `VITE_AUTH_CLIENT_MODE=proxy`，无需 `VITE_FIREBASE_*`。

---

## 3. 鉴权模式架构

### 3.1 模式对比

| 项 | `sdk`（海外默认） | `proxy`（大陆纯邮箱） | `hybrid`（大陆推荐） |
|----|-------------------|----------------------|----------------------|
| 前端 env | `VITE_AUTH_CLIENT_MODE=sdk` | `VITE_AUTH_CLIENT_MODE=proxy` | `VITE_AUTH_CLIENT_MODE=hybrid` |
| 后端 env | `AUTH_CLIENT_MODE=sdk` | `AUTH_CLIENT_MODE=proxy` | `AUTH_CLIENT_MODE=hybrid` |
| 登录 UI | Google + Magic Link | 邮箱 + 密码 | **Google + 邮箱密码** |
| Token 载体 | Bearer | HttpOnly Cookie | Cookie（邮箱）或 Bearer（Google） |
| Firebase 客户端 | 初始化 | 不初始化 | 初始化（仅 OAuth） |
| 后端验权 | Admin SDK `verify_id_token` | 同上（Cookie 中取 idToken 或 refresh 换新） | 同上，自动识别 Bearer / Cookie |
| Firestore 用户同步 | `sync_user_from_token` | 相同 | 相同 |

### 3.2 proxy 模式请求流

```
浏览器                         Cloud Run                           Google
  │ POST /api/auth/login          │                                    │
  │ { email, password }           │ POST identitytoolkit.../signInWithPassword
  │──────────────────────────────>│───────────────────────────────────>│
  │                               │<── idToken, refreshToken, expiresIn
  │ Set-Cookie: atelier_id_token  │ verify_id_token + sync_user Firestore
  │ Set-Cookie: atelier_refresh   │                                    │
  │<──────────────────────────────│                                    │
  │ GET /api/auth/me (Cookie)     │ verify_id_token                    │
  │ POST /api/workflows/... (Cookie + SSE)                              │
```

### 3.3 API 端点（proxy 模式新增）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/auth/config` | 公开；返回 `client_mode`、可用登录方式 |
| POST | `/api/auth/register` | 邮箱密码注册 |
| POST | `/api/auth/login` | 邮箱密码登录，写 Cookie |
| POST | `/api/auth/logout` | 清 Cookie |
| POST | `/api/auth/session/refresh` | 用 refresh Cookie 换新 idToken Cookie |
| POST | `/api/auth/password-reset` | 发送 Firebase 密码重置邮件 |

`sdk` 模式下上述 POST 端点返回 **404**（或 `403` + 明确文案），避免误用。

### 3.4 Cookie 策略

| Cookie | 路径 | HttpOnly | 说明 |
|--------|------|----------|------|
| `atelier_id_token` | `/` | 是 | Firebase ID Token，寿命 ≈ `expiresIn`（通常 3600s） |
| `atelier_refresh` | `/api/auth` | 是 | Refresh Token，约 30 天 |

环境变量：

- `AUTH_COOKIE_SECURE=1`：仅 HTTPS 发送（生产必须）
- `AUTH_COOKIE_SAMESITE=lax`：默认，同站 SSE/表单友好

### 3.5 现有 `get_optional_user` 行为

优先级不变，扩展 Cookie 支持：

1. `Authorization: Bearer`（sdk 模式主路径，proxy 也兼容）
2. `atelier_id_token` Cookie（proxy）
3. Cookie 中 idToken 过期时，用 `atelier_refresh` 调 `securetoken.googleapis.com` 换新（仅当次请求验权；前端应定期调 `/session/refresh` 写回 Cookie）

`AUTH_DISABLED=1` 时两种模式均走 dev 用户（测试用）。

---

## 4. Firebase REST 集成（后端）

实现：`src/ai_fashion_house/web/firebase_rest.py`

使用 Firebase **Web API Key**（与 `VITE_FIREBASE_API_KEY` 相同），环境变量 **`FIREBASE_WEB_API_KEY`**（后端专用，避免与 AI Studio `GOOGLE_API_KEY` 混淆）。

| REST 端点 | 用途 |
|-----------|------|
| `accounts:signUp` | 注册 |
| `accounts:signInWithPassword` | 登录 |
| `securetoken.googleapis.com/v1/token` | refresh_token 换新 |
| `accounts:sendOobCode` (`PASSWORD_RESET`) | 忘记密码邮件 |

错误码映射为用户可读文案（`EMAIL_EXISTS`、`INVALID_PASSWORD` 等）。

**安全注意：**

- Web API Key 可暴露给客户端；在 proxy 模式仅存在于服务端 env。
- 生产务必设置 `AUTH_SESSION_SECRET`（可选，用于未来扩展签名会话）。
- 限流：可后续在 `/auth/login` 加 IP 限速（当前依赖 Firebase 自带 `TOO_MANY_ATTEMPTS`）。

---

## 5. 前端改动摘要

| 文件 | 改动 |
|------|------|
| `ui/src/lib/authConfig.js` | 读取 `VITE_AUTH_CLIENT_MODE` |
| `ui/src/lib/authProxy.js` | register/login/logout/refresh/reset |
| `ui/src/lib/firebase.js` | `sdk`/`hybrid` 初始化 SDK（OAuth） |
| `ui/src/lib/apiClient.js` | hybrid：有 Bearer 则带 Token，否则 Cookie |
| `ui/src/contexts/AuthContext` | 分支挂载与登出 |
| `ui/src/pages/Login` | proxy：邮箱密码；sdk：Google + Magic Link；hybrid：Google + 邮箱密码 |
| `ui/index.html` | 移除 Google Fonts 外链 |
| `ui/src/index.css` | `@fontsource` 自托管字体 |

构建时 `VITE_AUTH_CLIENT_MODE=proxy` 可不配置 `VITE_FIREBASE_*`；`hybrid` 需配置 `VITE_FIREBASE_*`。

---

## 6. 字体自托管

**原因：** `fonts.googleapis.com` / `fonts.gstatic.com` 在大陆慢或失败，仅影响排版，但会造成 FOIT/FOUT 与品牌感下降。

**方案：** npm 包 `@fontsource/dm-sans`、`@fontsource/cormorant-garamond`，在 `index.css` import，Vite 打包为静态资源，**零外网字体请求**。

---

## 7. 部署与构建矩阵

### 7.1 大陆生产（推荐 hybrid）

```bash
# ui 构建
VITE_AUTH_CLIENT_MODE=hybrid yarn build
VITE_FIREBASE_API_KEY=...
# ... 其他 VITE_FIREBASE_*

# Cloud Run env（deploy-gcp.sh 从 .env 转发）
AUTH_CLIENT_MODE=hybrid
FIREBASE_WEB_API_KEY=...
LIBRARY_USE_API_PROXY=1
AUTH_COOKIE_SECURE=1
```

### 7.2 海外生产

```bash
VITE_AUTH_CLIENT_MODE=sdk
VITE_FIREBASE_API_KEY=...
# ... 其他 VITE_FIREBASE_*

AUTH_CLIENT_MODE=sdk
# LIBRARY_USE_API_PROXY=0  # 可选，直连 GCS 签名 URL 更省带宽
```

### 7.3 Docker 多阶段

`Dockerfile` 增加 `ARG VITE_AUTH_CLIENT_MODE`、`ENV`；后端变量由 Cloud Run `--set-env-vars` 注入。

### 7.4 Firebase Console

proxy 模式需在 Authentication → Sign-in method 启用 **Email/Password**。

---

## 8. 测试策略

| 用例 | 文件 |
|------|------|
| proxy 注册/登录 mock REST | `tests/test_auth_proxy.py` |
| Cookie 验权、`get_optional_user` | 同上 |
| sdk 模式 proxy 端点 404 | 同上 |
| 既有 `test_user_system.py` | `AUTH_DISABLED=1` 不变 |

---

## 9. 后续可选增强

- [ ] `/auth/login` IP 速率限制（Redis / Firestore 计数）
- [ ] 邮箱验证强制（Firebase `sendOobCode` VERIFY_EMAIL）
- [ ] 大陆支付（微信）与 Stripe 分流 — 见 `USER_SYSTEM_DESIGN.md` A4.2
- [ ] proxy 模式完全动态 `import('firebase/auth')` 以减小大陆构建体积
- [ ] 健康检查接口返回 `auth_client_mode` 供运维探测

---

## 10. 环境变量速查

| 变量 | 默认 | 说明 |
|------|------|------|
| `AUTH_CLIENT_MODE` | `sdk` | 后端：`sdk` \| `proxy` \| `hybrid` |
| `VITE_AUTH_CLIENT_MODE` | `sdk` | 前端构建 |
| `FIREBASE_WEB_API_KEY` | — | proxy 必填；Firebase Console Web API Key |
| `AUTH_COOKIE_SECURE` | `0` | 生产 HTTPS 设 `1` |
| `AUTH_COOKIE_SAMESITE` | `lax` | Cookie SameSite |
| `AUTH_SESSION_SECRET` | 派生 | 可选会话签名密钥 |
| `LIBRARY_USE_API_PROXY` | `0` | 作品库同域媒体代理 |
| `AUTH_DISABLED` | `0` | 本地/测试跳过鉴权 |
| `FIREBASE_AUTH_CONTINUE_URL` | — | 密码重置完成后跳转（须在 Firebase 授权域名内） |
| `FIREBASE_AUTH_ACTION_URL` | — | 与 Firebase 模板「自定义操作 URL」一致，供运维核对 |

### 密码重置：自有域名落地页 + 中文邮件（大陆必配）

默认 Firebase 发信：`noreply@*.firebaseapp.com`、英文模板、链接指向 `firebaseapp.com`，大陆不可用且易进垃圾箱。

**proxy 模式（`AUTH_CLIENT_MODE=proxy`）：**

1. 配置 **Resend**（推荐）或 SMTP：

   **Resend 步骤：**
   1. [Resend Dashboard](https://resend.com/domains) → **Domains** → Add `leekhub.com`（或子域）
   2. 按提示在 DNS 添加 **SPF / DKIM** 记录，等待 Verified
   3. **API Keys** → Create API Key → 写入 `RESEND_API_KEY`
   4. `AUTH_EMAIL_FROM` 必须使用已验证域名，例如 `noreply@atelier.leekhub.com`

   ```env
   AUTH_CLIENT_MODE=proxy
   AUTH_EMAIL_PROVIDER=resend
   RESEND_API_KEY=re_xxxxxxxx
   APP_PUBLIC_URL=https://atelier.leekhub.com
   FIREBASE_AUTH_ACTION_URL=https://atelier.leekhub.com/reset-password
   AUTH_EMAIL_FROM=Atelier AI <noreply@atelier.leekhub.com>
   AUTH_EMAIL_REPLY_TO=support@atelier.leekhub.com
   ```

   **SMTP**（备选）：企业邮箱 / 阿里云邮件推送等，见 `.env.example`

2. 部署时确保 `deploy-gcp.sh` 转发的 env 含 `RESEND_API_KEY`（已加入 `RUNTIME_ENV_KEYS`）；敏感项也可用 Secret Manager。

3. 流程：Firebase Admin SDK 生成 `oobCode`（**不用 Web API Key / returnOobLink**）→ Resend 发中文邮件 → 链接指向本站 `/reset-password`

4. **本地开发**：需 `GOOGLE_APPLICATION_CREDENTIALS` 指向 Firebase Admin 服务账号 JSON，或执行：
   ```bash
   gcloud auth application-default login --project=ai-fashion-500709
   ```
   服务账号需 **Firebase Authentication Admin** 权限。若仍见 `INSUFFICIENT_PERMISSION`，说明误走了受限 Web API Key，现已改为 Admin SDK。

**sdk 模式（海外）：** 仍由 Firebase 发英文/多语言邮件，`X-Firebase-Locale` 随浏览器语言。

---

*文档版本：2026-06-29*
