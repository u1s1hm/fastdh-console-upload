---
name: fastdh-console-upload
description: 将 fastdh-live-package 配置包预检、编译并批量应用到 FastDH Native 控制台。优先基于已登录浏览器同源会话 REST API 批量写入（兼容 JSON 弹窗与语义 DOM 表单兜底），上传模板知识并动态同步 knowledge_limit，支持三态节目编排（live 默认勾选循环播放背景模板 background_loop = true 且无次数上限，兼容 1:N 弹幕主驱动波次与 Per viewer 并发校验）、6 列虚拟弹幕溯源与无空格无 & 符号 _触发词/_LLM 格式校验、仅 Comments 多步规则（默认冷却 1s、过期留空、按需即时反馈与等待窗）、config-save 保存回读与中断恢复；不负责 FaceMarket 原视频上传或开播。
---

# FastDH 配置包自动上传

入口固定为 `https://www.vivalive.ai/fastdh-front/ops/fastdh` 。技能通过离线预检与编译器将 `fastdh-live-package` 配置包直接编译为 FastDH Schema v2 结构化载荷并批量写入控制台，不将 `Soul.md`/`Agents.md`/`LiveScript.md` 当作知识库附件上传；播出语种与专有名词白名单固化在 `Agents.md`。

## 1. 先登录，再选通道与追问

先读取 [登录与引导](references/login.md) 和 [能力选择](references/transport.md)，发现当前宿主浏览器与上传能力。通道采用**四级兼容顺序**（高效优先、跨成员环境兼容）：

1. **L1 首选 — 同源浏览器会话 REST API 批量通道**（如 Ego Lite `page.fetch` / 页面 `window.fetch`）：复用成员本人的登录 Cookie，直接调用 `/viva-live-fastdh/api/fastdh/...` 建 Agent/场景、建库、上传文档、轮询入库、`config-save` 与列表回读（无需额外浏览器扩展）。
2. **L2 次选 — 页面 JSON 弹窗通道**：当宿主不支持页面脚本执行时，打开 `JSON` 弹窗提交编译器生成的 `config` JSON 并 Save，再用基础控件改 `Category`/`Status`/`Name`。
3. **L3 兜底 — 语义化 DOM 表单**：仅对 JSON 未覆盖项或局部修复项操作表单控件。
4. **L4 独立通道 — 外部快速建号接口（仅适用极简纯伴聊场景）**：Basic Auth 调用 `POST /viva-live-fastdh/api/fastdh/agents`（仅 `name` + `soul_text`，非幂等）；需要 `Agents.md`、模板或编排/互动规则的正式直播间不走此通道。

打开固定入口。首次或身份不明时调用宿主接管功能请使用者在页面输入自己的账号/卡密；不要在聊天中索取或保存卡密与 Cookie。已登录且确认属于本人时复用当前会话。

登录后只追问缺失信息：配置包绝对路径、使用者本次第一意见、新建还是更新、目标中文 Agent/场景名或真实 ID、最终 `active` 还是 `draft`、FaceMarket 媒体别名是否已人工配好或计划后配。

## 2. 预检、编译与可执行变更单

读取 [包到控制台映射](references/mapping.md) 与 [批量准备与校验](references/batch.md)，完整阅读正式英文稿及 `中文译本/`（控制台写入读取包根目录正式文件，`中文译本/` 供团队审核对照）。

先依次运行只读预检与包编译（`scripts` 路径解析为绝对路径，源包目录严格只读）：

```bash
python scripts/preflight.py "/absolute/path/package"
python scripts/compile_package.py "/absolute/path/package" --scenario-id "<actual_or_pending>" --collection-id "<col>" --domain "<dom>"
```

- `preflight.py` 拦截缺文件、非 `Comments` 事件、非法别名、500/8步/1200s 越界、`max_performances=1` + `performance_limit` 后端缺陷、单行换行违规、重复虚拟弹幕、相邻连发波次误用 `Per session` 冷却或队列容量不足，以及**虚拟弹幕 6 列表格的 `Trigger keyword` / `Expected rule` / `userId` 无空格无 `&` 的 `_触发词`/`_LLM` 规则顺位交叉校验**与未处理 `PENDING:`。
- `compile_package.py` 自动从包编译：`bot_profile`、`knowledge_upload_files`、动态 `knowledge_limit = clamp(N, 1, 50)`（0 文档时回退 `disabled`）、`live_script_md`、`live_script_entries`（保留基线 UUID 并对齐逐行情感）、精确 `source_hash`、`live_programme`（Schema v2，`live` 默认 `background_loop = true`、`max_performances = null`、循环闭区间转 0-based `[start-1, end)`，虚拟弹幕转 `userId`/`userInfo` 字符串）、`interaction_workflows`（仅 `Comments`、含 `audience_wait_seconds`）和 `live_audience`。

向用户简要汇报变更单（目标 ID、新建/修改范围、待上传 OpenFM MD 列表及动态 `knowledge_limit`、元素/规则/步骤数量、`live_audience` 默认配置、`draft`/`active` 目标），获批后立刻执行。

## 3. 执行上传、分组保存与回读

按 [控制台执行与恢复](references/workflow.md) 顺序执行：

1. **定位/创建 Agent Profile**：写入 `name`、`display_name`、`agents_md`、`soul_md`（`PATCH` 带 `expected_updated_at`）。
2. **定位/创建 Scenario**：新建为 `conversation/draft`，记录真实 `agent_id` 与 `scenario_id`（回读必须使用 `GET /bot-profiles/{agent_id}/scenario-profiles` 列表接口，勿单独请求 `GET /scenario-profiles/{id}`）。
3. **知识库与文档上传**：建库/选库及域（默认 `general`），上传全部 `video_template_*.md`、`multimedia_*.md` 及声明的知识 MD（绝不上传 `Soul`/`Agents`/`LiveScript`/索引/映射），轮询 `/knowledge/jobs` 至全部 `succeeded` 并校验 `video_template_category` / `media_key` 元数据，拿到实际上传数 `N` 与 `collection_id`/`domain` 更新编译器输入。
4. **基线合并与分组提交**：运行 `batch_config.py prepare` 将编译载荷与最新线上基线合并（自动清洗基线回读自带的 `user_id`/`user_info` 蛇形键，确保提交合法 `userId`/`userInfo`），通过 `POST /scenario-profiles/{id}/config-save`（或 L2/L3 降级通道）提交。必须解析返回的 `saved_groups`、`rejected_groups` 与 `errors`；遇到 `partial` 只修正失败组并重算基线重提。

## 4. 验收、选评回归提醒与交付

按 [验收](references/verification.md) 通过列表接口重新读取完整 Scenario 配置，运行 `batch_config.py compare`（自动归一化虚拟弹幕 `user_id`/`user_info` 与服务端规则 `revision`）。确认 `status = active` 与 `active_revision_id`（或按需保持 `draft`）。**严禁擅自开播或重启生产会话。**

交付时必须分开报告：**本地预检与编译结果 / 知识库入库与元数据 / 分组保存与回读比对 / 待实播验证项（如 `_触发词`/`_LLM` 后缀 `userId` 在 Brain 侧多轮透传、`media.play` 与 FaceMarket 媒体落地）**；并**主动汇报当前 `live_audience` 配置及推荐回归测试用例**，提醒用户在后续回归测试中确认其行为符合预期。


`live_audience_only` is always compiled and saved as `true` for this workflow.
