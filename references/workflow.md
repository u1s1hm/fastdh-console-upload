# 控制台执行与中断恢复流程

环境通道先按 [transport.md](transport.md) 确定，离线编译与校验按 [batch.md](batch.md) 执行。

---

## 标准端到端执行顺序（L1 API 通道为主，L2/L3 兼容降级）

1. **核对登录态与目标身份**
   - 通过同源请求确认当前本人控制台会话可访问 `GET /viva-live-fastdh/api/fastdh/bot-profiles`。
   - 新建：按名称先检索确认无意外重名；调用 `POST /api/fastdh/bot-profiles` 创建 Agent（记下 `agt_...`）。
   - 更新：按实际 `agent_id` 与 `scenario_id` 定位，禁止仅凭同名判断为同一个对象。
2. **保存 Agent Profile（`Soul.md` / `Agents.md`）**
   - 读取正式英文 `Agents.md` 与 `Soul.md`（来自 `compile_package.py` 输出），使用 `PATCH /api/fastdh/bot-profiles/{agent_id}`（带 `expected_updated_at`）保存并重新 `GET` 回读比对。
3. **创建或定位 Scenario（先保持 `draft`）**
   - 若新建：调用 `POST /api/fastdh/bot-profiles/{agent_id}/scenario-profiles` 创建初始场景并记录 `scn_...`。
   - **重要回读路径**：使用 `GET /api/fastdh/bot-profiles/{agent_id}/scenario-profiles` 读取完整场景基线与 `updated_at`（不单独请求 `/scenario-profiles/{id}`）。
4. **知识库绑定与 MD 文档批量上传**
   - 检查/创建 Agent 所属库与域（`GET /api/fastdh/knowledge/inventory?profile_id=...` → 需要时 `POST /api/fastdh/bot-profiles/{agent_id}/knowledge/libraries`）。
   - 仅上传 `knowledge_upload_files` 清单中的文件（`video_template_*.md`、`multimedia_*.md` 及声明的知识文档），**绝不上传** `Soul.md`/`Agents.md`/`LiveScript.md`/索引/映射。
   - 首份文件同时验证当前宿主的上传方式（`setInputFiles` / `FormData`）。已有同名同类别文档先比较，一致则跳过。
   - 每上传一批后轮询 `GET /api/fastdh/bot-profiles/{agent_id}/knowledge/jobs?collection_id=...&domain=...`，确认全部任务进入 `succeeded`，再读取 `documents` 与 `preview` 核验 `video_template_category` / `media_key` 元数据，并记下真实成功入库文档数 `N`。
5. **动态重算并编译完整 Scenario 载荷**
   - 将真实 `scenario_id`、`collection_id`、`domain`、实际入库数 `N`（决定 `knowledge_limit = clamp(N, 1, 50)`）及线上最新 `baseline` 传给 `compile_package.py` 与 `batch_config.py prepare`。
6. **分组原子提交与冲突/局部失败恢复**
   - 通过 `POST /api/fastdh/scenario-profiles/{scenario_id}/config-save` 提交 `{ category: "live", status: <target>, name: <title>, config: <prepared.config>, expected_updated_at: <updated_at> }`。
   - **必须检查返回体 `save_result`**：
     - `saved_groups` 与 `rejected_groups` 及 `errors` 详情。
     - **`outcome == "partial"`**：部分组已落地生效、被拒组未生效且仅保留在前端候选态；记录成功组，根据 `errors` 修正失败组并从最新 `scenario_profile.updated_at` 重算差异再提交。
     - **HTTP 409 版本冲突**：重新调用列表接口拉取最新基线与 `updated_at`，运行 `batch_config.py prepare` 检查是否被他人改到相同字段；未冲突时自动合并重提，冲突语义时交用户确认。
   - 若因宿主无脚本权限走 L2（`JSON` 弹窗），则粘入 `prepared.config`、点 `Save`、再设基础下拉项保存。
7. **外部能力（仅在需要时）**
   - 若规则包含 `Performance deployment` (`media.play`) 或自定义 `External capability`，通过 `/tool-bindings` 注册绑定并调用 `/capabilities/external/validate` 校验样例。
8. **最终列表回读与发布状态确认**
   - 调用 `GET /api/fastdh/bot-profiles/{agent_id}/scenario-profiles` 重新读取服务端最终保存对象，运行 `batch_config.py compare` 校验全量一致，并查 `GET /api/fastdh/scenario-profiles/{scenario_id}/revisions` 记录 `active_revision_id`。

---

## 可选 L4：外部快速建号通道（仅限纯伴聊极简场景）

仅当用户明确要求“**只需纯 Soul 弹幕陪聊默认直播间、不需要 `Agents.md`、模板知识、节目编排或互动规则**”且提供目标账号 Basic Auth 时：
- 调用 `POST /viva-live-fastdh/api/fastdh/agents`，Payload `{"name": "...", "soul_text": "..."}`。
- 成功（HTTP 201, `code=0`）直接返回组合 `agent_id`。
- **幂等警报**：禁止在超时或不确定成功时盲目重调！必须先以控制台登录态在 `GET /bot-profiles` 按名称核查是否已创建成功，避免生成重复 Agent。

---

## 中断恢复记录规范（包外工作目录）

如需跨会话断点续传，**禁止写入源包目录**，仅在包外工作目录记录脱敏状态摘要：
- 源包文件路径及各文件 SHA-256；
- 目标 `agent_id`、`scenario_id`、`collection_id`、`domain`、最新 `updated_at` 与 `active_revision_id`；
- 知识库待传清单与各文件名对应 `job_id` / `document_id` / 状态；
- `config-save` 各保存组与回读比对结果。

绝不在任何恢复记录、日志或对话中保存卡密、密码、Basic Auth 字符串或 Cookie。
