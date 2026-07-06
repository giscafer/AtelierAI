"""Python 后端环境变量说明（与根目录 .env / .env.example 同步）。

供文档、IDE 跳转与 onboarding 参考；运行时仍通过 os.getenv 读取，本模块不强制校验。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EnvVarSpec:
    name: str
    description: str
    required: bool = False
    default: str | None = None
    module: str = ""


ENV_VAR_SPECS: tuple[EnvVarSpec, ...] = (
    # GCP / Vertex
    EnvVarSpec(
        "GOOGLE_GENAI_USE_VERTEXAI",
        "是否使用 Vertex AI：1=Vertex，0=AI Studio + GOOGLE_API_KEY",
        default="1",
        module="utils/genai_client.py",
    ),
    EnvVarSpec(
        "GOOGLE_API_KEY",
        "Google AI Studio API Key；Vertex 生产环境通常可不配",
        module="utils/genai_client.py",
    ),
    EnvVarSpec(
        "GOOGLE_CLOUD_PROJECT",
        "GCP 项目 ID",
        required=True,
        module="utils/genai_client.py",
    ),
    EnvVarSpec(
        "GOOGLE_CLOUD_LOCATION",
        "Vertex 默认区域",
        default="us-central1",
        module="utils/genai_client.py",
    ),
    EnvVarSpec(
        "GOOGLE_CLOUD_IMAGE_LOCATION",
        "图片生成区域；未设则使用 GOOGLE_CLOUD_LOCATION",
        module="utils/genai_client.py",
    ),
    EnvVarSpec(
        "GOOGLE_APPLICATION_CREDENTIALS",
        "本地服务账号 JSON 路径；Cloud Run 使用 ADC",
        module="web/auth.py",
    ),
    # BigQuery RAG
    EnvVarSpec("BIGQUERY_DATASET_ID", "MET RAG BigQuery 数据集", module="create_rag.py"),
    EnvVarSpec("BIGQUERY_CONNECTION_ID", "BigQuery 连接 ID", module="create_rag.py"),
    EnvVarSpec("BIGQUERY_REGION", "BigQuery 区域", default="US", module="create_rag.py"),
    EnvVarSpec(
        "BIGQUERY_EMBEDDINGS_MODEL_ID",
        "BigQuery 远程 embedding 模型资源 ID",
        module="create_rag.py",
    ),
    EnvVarSpec(
        "BIGQUERY_EMBEDDINGS_MODEL",
        "Embedding 模型名，如 text-embedding-005",
        module="create_rag.py",
    ),
    EnvVarSpec(
        "BIGQUERY_CAPTIONING_MODEL_ID",
        "BigQuery 远程 caption 模型资源 ID",
        module="create_rag.py",
    ),
    EnvVarSpec(
        "BIGQUERY_CAPTIONING_MODEL",
        "Caption 模型名，如 gemini-2.5-flash",
        module="create_rag.py",
    ),
    EnvVarSpec("BIGQUERY_TABLE_ID", "向量表 ID", module="create_rag.py"),
    EnvVarSpec("BIGQUERY_VECTOR_INDEX_ID", "向量索引 ID", module="create_rag.py"),
    # fal.ai media generation
    EnvVarSpec(
        "FAL_KEY",
        "fal.ai API Key（出图/出视频必填）",
        module="utils/fal_client.py",
    ),
    EnvVarSpec(
        "DEFAULT_IMAGE_MODEL",
        "默认出图模型 key（flux-2-pro 等）",
        default="flux-2-pro",
        module="config/media_models.py",
    ),
    EnvVarSpec(
        "DEFAULT_VIDEO_MODEL",
        "默认出视频模型 key（seedance-2-fast 等）",
        default="seedance-2-fast",
        module="config/media_models.py",
    ),
    EnvVarSpec(
        "FAL_SIGNED_URL_MINUTES",
        "传给 fal 的 GCS 签名 URL 有效期（分钟）",
        default="60",
        module="utils/fal_client.py",
    ),
    EnvVarSpec(
        "FAL_CLIENT_TIMEOUT_SEC",
        "fal subscribe 客户端超时（秒）",
        default="600",
        module="utils/fal_client.py",
    ),
    EnvVarSpec(
        "IMAGEN_MODEL_ID",
        "已废弃：请改用 DEFAULT_IMAGE_MODEL 与 UI 模型选择",
        default="gemini-2.5-flash-image",
        module="deprecated",
    ),
    EnvVarSpec(
        "VEO2_MODEL_ID",
        "已废弃：请改用 DEFAULT_VIDEO_MODEL 与 UI 模型选择",
        default="veo-3.0-generate-preview",
        module="deprecated",
    ),
    EnvVarSpec(
        "IMAGE_GEN_MAX_RETRIES",
        "图片生成失败重试次数",
        default="3",
        module="utils/fal_client.py",
    ),
    EnvVarSpec(
        "IMAGE_GEN_RETRY_DELAY_SEC",
        "图片生成重试间隔（秒）",
        default="5",
        module="utils/fal_client.py",
    ),
    # Library
    EnvVarSpec(
        "MEDIA_FILES_BUCKET_GCS_URI",
        "GCS 媒体桶 URI，如 gs://bucket-name",
        required=True,
        module="utils/library.py",
    ),
    EnvVarSpec(
        "LIBRARY_RETENTION_DAYS",
        "作品库列表默认保留天数",
        default="30",
        module="utils/library.py",
    ),
    EnvVarSpec(
        "LIBRARY_SIGNED_URL_MINUTES",
        "GCS 签名 URL / API access token 有效期（分钟）",
        default="60",
        module="utils/library.py",
    ),
    EnvVarSpec(
        "LIBRARY_USE_API_PROXY",
        "1/true=作品库 url 固定走 /api/library/.../content（方案 A：Cloudflare 主站同域代理）",
        default="0",
        module="utils/library.py",
    ),
    EnvVarSpec(
        "LIBRARY_SIGNED_URL_HOST",
        "方案 B：GCS 签名 URL 自定义 CDN 域名（与 LIBRARY_USE_API_PROXY 互斥）",
        module="utils/gcp_utils.py",
    ),
    EnvVarSpec(
        "OUTPUT_FOLDER",
        "Agent 本地输出目录（无 GCS 时回退）",
        default="outputs",
        module="agents/*",
    ),
    EnvVarSpec(
        "REPLICATE_API_TOKEN",
        "Replicate API Token（模特换装 IDM-VTON 必填）",
        module="utils/replicate_client.py",
    ),
    EnvVarSpec(
        "REPLICATE_IDM_VTON_MODEL",
        "Replicate IDM-VTON 模型 ID（含 version hash）",
        module="utils/replicate_client.py",
    ),
    EnvVarSpec(
        "REPLICATE_IDM_VTON_STEPS",
        "IDM-VTON 推理步数（1–40）",
        default="30",
        module="agents/fabric_weaver_agent/tools.py",
    ),
    EnvVarSpec(
        "REPLICATE_IDM_VTON_SEED",
        "IDM-VTON 随机种子",
        default="42",
        module="agents/fabric_weaver_agent/tools.py",
    ),
    EnvVarSpec(
        "REPLICATE_SIGNED_URL_MINUTES",
        "传给 Replicate 的 GCS 签名 URL 有效期（分钟）",
        module="agents/fabric_weaver_agent/tools.py",
    ),
    EnvVarSpec(
        "REPLICATE_HTTP_TIMEOUT_SECONDS",
        "Replicate 轮询与结果下载 HTTP 读超时（秒，默认 600）",
        default="600",
        module="utils/replicate_client.py",
    ),
    # User system
    EnvVarSpec(
        "FIREBASE_PROJECT_ID",
        "Firebase / Firestore 项目 ID；未设则回退 GOOGLE_CLOUD_PROJECT",
        module="web/auth.py",
    ),
    EnvVarSpec(
        "FIRESTORE_DATABASE_ID",
        "Firestore 数据库 ID",
        default="(default)",
        module="db/store.py",
    ),
    EnvVarSpec(
        "AUTH_DISABLED",
        "1/true=跳过 Firebase，使用内存 Store（仅本地/测试）",
        module="web/auth.py",
    ),
    EnvVarSpec(
        "AUTH_CLIENT_MODE",
        "鉴权客户端模式：sdk=浏览器 Firebase SDK；proxy=后端 REST + Cookie（大陆）",
        default="sdk",
        module="web/auth.py",
    ),
    EnvVarSpec(
        "FIREBASE_WEB_API_KEY",
        "Firebase Web API Key（proxy 模式后端调 Identity Toolkit REST）",
        module="web/firebase_rest.py",
    ),
    EnvVarSpec(
        "AUTH_COOKIE_SECURE",
        "1/true=Cookie 仅 HTTPS（生产推荐）",
        default="0",
        module="web/auth_session.py",
    ),
    EnvVarSpec(
        "AUTH_COOKIE_SAMESITE",
        "Cookie SameSite 属性",
        default="lax",
        module="web/auth_session.py",
    ),
    EnvVarSpec(
        "FIREBASE_AUTH_ACTION_URL",
        "密码重置邮件自定义操作 URL（与 Firebase Console 模板一致）",
        module="web/auth_routes.py",
    ),
    EnvVarSpec(
        "FIREBASE_AUTH_CONTINUE_URL",
        "Firebase 密码重置完成后的 continueUrl（可选）",
        module="web/auth_routes.py",
    ),
    EnvVarSpec(
        "APP_PUBLIC_URL",
        "站点公网 URL（用于邮件重置链接，如 https://example.com）",
        module="web/password_reset.py",
    ),
    EnvVarSpec(
        "AUTH_EMAIL_FROM",
        "发件人，如 Atelier AI <noreply@example.com>（proxy 密码重置必填）",
        module="web/auth_email.py",
    ),
    EnvVarSpec(
        "AUTH_EMAIL_PROVIDER",
        "发信方式：smtp | resend",
        default="smtp",
        module="web/auth_email.py",
    ),
    EnvVarSpec(
        "AUTH_EMAIL_SMTP_HOST",
        "SMTP 主机（AUTH_EMAIL_PROVIDER=smtp）",
        module="web/auth_email.py",
    ),
    EnvVarSpec(
        "RESEND_API_KEY",
        "Resend API Key（AUTH_EMAIL_PROVIDER=resend）",
        module="web/auth_email.py",
    ),
    EnvVarSpec(
        "DEV_USER_ROLE",
        "AUTH_DISABLED 时 dev 用户角色：user | admin",
        default="admin",
        module="web/auth.py",
    ),
    EnvVarSpec(
        "CREDITS_ENABLED",
        "1/true=启用积分与套餐（A4）；0/未设=关闭，工作流不扣费",
        default="0",
        module="services/billing.py",
    ),
    EnvVarSpec(
        "BILLING_SIGNUP_CREDITS",
        "新用户注册赠送积分",
        default="50",
        module="services/billing.py",
    ),
    EnvVarSpec(
        "BILLING_CONTACT_EMAIL",
        "套餐升级 / 积分调整联系邮箱",
        default="support@example.com",
        module="services/billing.py",
    ),
    EnvVarSpec(
        "BILLING_CREDITS_START_DESIGN",
        "设计工坊每次扣积分",
        default="35",
        module="services/billing.py",
    ),
    EnvVarSpec(
        "BILLING_CREDITS_FABRIC_WEAVER_IMAGES",
        "全景织造师（成图）每次扣积分",
        default="20",
        module="services/billing.py",
    ),
    EnvVarSpec(
        "BILLING_CREDITS_FABRIC_WEAVER_TRY_ON",
        "全景织造师（模特换装 · 成衣图）每次扣积分",
        default="35",
        module="services/billing.py",
    ),
    EnvVarSpec(
        "BILLING_CREDITS_FABRIC_WEAVER_TRY_ON_FROM_FABRIC",
        "全景织造师（模特换装 · 布料生成图）每次扣积分",
        default="50",
        module="services/billing.py",
    ),
    EnvVarSpec(
        "BILLING_CREDITS_FABRIC_WEAVER_PATTERN_VARIATIONS",
        "全景织造师（花纹变体）每次扣积分",
        default="15",
        module="services/billing.py",
    ),
    EnvVarSpec(
        "BILLING_CREDITS_FABRIC_WEAVER_GARMENT_CAD",
        "全景织造师（服装美工图）每次扣积分",
        default="30",
        module="services/billing.py",
    ),
    EnvVarSpec(
        "BILLING_CREDITS_GARMENT_THREE_VIEW",
        "服装三视图每次扣积分",
        default="15",
        module="services/billing.py",
    ),
    EnvVarSpec(
        "BILLING_CREDITS_VIDEO",
        "秀场视频每次扣积分（全景织造师 / 作品库统一）",
        default="450",
        module="services/billing.py",
    ),
    # ADK
    EnvVarSpec(
        "APP_NAME",
        "ADK InMemoryRunner 应用名",
        module="web/settings.py",
    ),
)


def format_env_docs() -> str:
    """Plain-text env reference for CLI or docs."""
    lines = ["Atelier AI — Python 环境变量", ""]
    for spec in ENV_VAR_SPECS:
        req = "必填" if spec.required else "可选"
        default = f"，默认 {spec.default}" if spec.default else ""
        mod = f" ({spec.module})" if spec.module else ""
        lines.append(f"{spec.name} [{req}{default}]{mod}")
        lines.append(f"  {spec.description}")
        lines.append("")
    return "\n".join(lines)
