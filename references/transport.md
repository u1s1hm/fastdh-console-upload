# 能力选择、跨环境兼容与 API 通道清单

本技能会在不同成员的电脑、不同 Agent 宿主与不同浏览器中运行。每次上传先确认两件事：**在哪个已登录浏览器会话执行**、**采用哪一级提交与上传通道**。效率第一，同时保证在缺失特定浏览器扩展时平滑降级。

## 四级兼容通道优先级

| 优先级 | 通道 | 适用宿主条件 | 效率与兼容性说明 |
|---|---|---|---|
| **L1（首选）** | **同源浏览器会话 REST API + 原生文件选择器** | 宿主支持 `page.fetch()`（如 Ego Lite）或在当前已登录页面执行同源 `window.fetch`；支持 `<input type="file">` `setInputFiles` 或页面内 `FormData` | **最高效**：零额外浏览器扩展依赖、不导出 Cookie/密码、免除长文本框粘贴丢事件风险、直接获取 `config-save` 分组结构化回执 |
| **L2（次选）** | **页面 `JSON` 弹窗批量导入** | 宿主可操作页面元素但限制脚本 `fetch` 执行 | 通过 `#open-scenario-json` 打开 JSON 弹窗写入编译后的完整 `config`，再通过 `#scenario-category`/`#scenario-status`/`#scenario-name` 保存回读 |
| **L3（兜底）** | **语义化 DOM 表单操作** | 仅某板块弹窗未覆盖或局部错误修复 | 先验证代表性字段持久化，再填其余控件并触发 `input`/`change` 事件 |
| **L4（独立）** | **外部快速建号接口** | 明确仅需“极简纯 Soul 伴聊、无 `Agents.md`/无脚本/无编排”且持有目标账号 Basic Auth | `POST /viva-live-fastdh/api/fastdh/agents`；非幂等，不用于正式直播包 |

---

## 线上 REST API 清单（同源路径前缀 `/viva-live-fastdh`）

以下接口基于 `https://www.vivalive.ai/fastdh-front/ops/fastdh` 控制台与只读请求核实：

| 阶段 | 方法与路径（相对 `/viva-live-fastdh`） | 关键说明与注意点 |
|---|---|---|
| 鉴权与状态 | `GET /api/public/status`、`GET /api/fastdh/bot-profiles` | 判断服务就绪与当前会话鉴权状态 |
| Agent 管理 | `GET /api/fastdh/bot-profiles`、`POST /api/fastdh/bot-profiles`、`PATCH /api/fastdh/bot-profiles/{profile_id}` | `PATCH` 传 `{name, display_name, agents_md, soul_md, expected_updated_at}` |
| 场景列表与创建 | `GET /api/fastdh/bot-profiles/{profile_id}/scenario-profiles`、`POST /api/fastdh/bot-profiles/{profile_id}/scenario-profiles` | ⚠️ **关键注意点**：**必须通过列表接口按 `id` 查找完整 Scenario 对象**，勿单独调 `/scenario-profiles/{id}` |
| 场景分组保存 | `POST /api/fastdh/scenario-profiles/{scenario_id}/config-save` | 请求体 `{category, status, name, config, expected_updated_at}`；返回 `scenario_profile` 与 `save_result`（含 `outcome: saved/partial/rejected`、`saved_groups`、`rejected_groups`、`errors`、`active_revision_id`） |
| 版本与能力目录 | `GET /api/fastdh/scenario-profiles/{scenario_id}/revisions`、`GET /api/fastdh/scenario-profiles/{scenario_id}/interaction-catalogue` | 检查发布版本、当前库内可用模板类别与能力 schema |
| 知识库与上传 | `GET /api/fastdh/knowledge/inventory?profile_id=...`、`POST /api/fastdh/bot-profiles/{profile_id}/knowledge/libraries`、`POST .../knowledge/files?collection_id=...&domain=...`、`GET .../knowledge/jobs?...`、`GET .../knowledge/documents?...`、`GET .../documents/{doc_id}/preview?...` | 上传支持 `FormData` 或操作 `#knowledge-file` `setInputFiles`；必须轮询 `jobs` 至 `succeeded`，不可仅凭上传请求返回判断入库完成 |
| 外部能力绑定 | `GET/POST /api/fastdh/bot-profiles/{profile_id}/tool-bindings`、`PATCH/DELETE /api/fastdh/tool-bindings/{binding_id}`、`POST .../capabilities/external/validate` | 仅在使用 `performance`/`media.play` 或自定义外部能力时操作 |
| 内容语言/来源 | `GET /api/fastdh/live-content/languages`、`GET /api/fastdh/live-content/sources` | 返回支持语种与自动内容来源 |
| 文本测试 | `POST /api/fastdh/playground/sessions`、`POST .../turns?compact=true` | 用于授权后的规则与多轮对话文本模拟验证 |
| 外部建号 | `POST /api/fastdh/agents`（**Basic Auth**） | 请求体仅 `{"name": "...", "soul_text": "..."}`；创建并发布默认空闲伴聊 Live 场景，**非幂等** |

---

## 跨浏览器文件上传兼容指引

1. **优先原生文件选择器**：若宿主支持 `setInputFiles`（如 Ego Lite / Playwright / 内置浏览器），定位 `#knowledge-file` 直接设置绝对路径并点击 `#upload-knowledge-document`，或用 `waitForFileChooser` 接管选择，不依赖额外扩展。
2. **备选页面同源 `FormData`**：若宿主不支持 `setInputFiles` 但支持在页面执行脚本，可将本地小体积 MD 文本内容传入 `page.evaluate`，构造 `new Blob([content], { type: 'text/markdown' })` 填入 `new FormData()` 直接 `POST /api/fastdh/bot-profiles/{pid}/knowledge/files?...`。
3. **能力缺失停顿提示**：若二者皆不可用，暂停模板文件上传并给出具体原因与最小补充条件，config 配置本身仍可先按 L2/L3 推进或等待文件入库后继续。

---

## 本地 Python 预检与编译探测

执行任何写入动作前，先确认 Python 3 可用并运行预检：

```bash
python -c "import sys; print(sys.executable); print(sys.version)"
python scripts/preflight.py "/absolute/path/package"
```

Windows 下若 `python` 命中应用商店占位符，改用 `py -3` 或宿主提供的 Python 绝对路径。读取 `preflight.py` 退出码与 JSON：
- `status: OK`（退出码 `0`）：继续运行 `compile_package.py` 与后续上传。
- `status: REVIEW` 且 `errors` 非空（退出码 `1`）：停止写入，返回生成侧修复具体错误。
- `status: REVIEW` 且仅 `pending` 非空：核实已有业务/平台依据并在变更单显式记录；未解决项阻止依赖该项的配置和发布。
