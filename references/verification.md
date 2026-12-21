# 验收、选评回归提醒与团队交接

验收严格基于本场配置包，不套用其他直播间的历史数量或案例别名。

## 六维回读检查清单

1. **身份与范围**：本人会话正确；目标 `agent_id`、`scenario_id`、中文管理名、一个 Agent 一个 Live 场景目标清楚。
2. **原文、语言与情感对齐**：`Soul.md`、`Agents.md`（含锁定播出语种与专有名词白名单）、`LiveScript.md`（及可选 `Prologue.md`/`LiveMat.md`）保存后列表回读一致；`speech_emotion_enabled` 与 `live_script_entries` 行数、文本、9 类情感标签 100% 对齐；`live_script_language` 正确落地。
3. **知识库与动态条数**：全部 `video_template_*.md`、`multimedia_*.md` 与知识文档在 OpenFM 处理状态为 `succeeded`，`video_template_category` / `media_key` 元数据预览无误；`context_routing.memory = hybrid`、`context_routing.knowledge = hybrid`（0 文档时 `disabled`）且 `knowledge_limit` 与实际入库 MD 数量一致（`1–50`）。注意：**知识入库不等于 FaceMarket 原视频已上传**。
4. **节目编排（Schema v2）**：通过 `batch_config.py compare` 确认元素顺序、`type`（仅 `live`/`template_video`/`simulated_comment`）、`source`、非空口播行范围、精准 `source_hash`、`GRACEFUL`/`HARD`、**`live` 默认 `background_loop = true` 与 `max_performances = null`**、`video_ended`/`duration`、0-based 半开循环 `[loop_start, loop_end)` 及虚拟弹幕 `user_id`/`user_info`（统一 `_` 拼接无空格无 `&` 的 `_<触发词(空格替为_)>`/`_LLM`）均一致，无 `max_performances=1` 风险组合。
5. **互动规则（仅弹幕）与趣测/塔罗**：`interaction_workflows` 的顺序、启用状态、`trigger == "comment"`、`any_keywords`、`semantic`（中文）、`feedback`（播出语种，复杂长步骤必配）、`steps`（1–8 步，含 `audience_wait_seconds` 单轮/结尾为 0、多步问询 15–30s）、`timing`（默认 `after_current_speech`）、`return_policy`（默认 `resume`）、`failure_policy`、`cooldown_seconds`（常规 1s、少触发抬高）、`expiry_seconds`（`null` 表示留空禁用）全部回读一致；塔罗确认按 Step 1 固定 `Switch template` + 多步 `reply` 落库。
6. **分组保存与发布**：记录 `config-save` 返回的各分组状态，记录最终 `status`（`active` / `draft`）及 `active_revision_id`。切记：**保存为 `active` 不会自动开播，已运行生产会话使用冻结配置不会热更新**。

---

## 四层证据分开报告（禁止越层替代）

每次交付必须将结论明确拆分为以下 4 栏：

1. **本地预检与编译**：`preflight.py` + `compile_package.py` + `batch_config.py prepare` 结果与源文件 SHA-256。
2. **线上保存与列表回读**：`GET /bot-profiles/{agent_id}/scenario-profiles` 回读后执行 `batch_config.py compare` 结果与 `active_revision_id`。
3. **Chat Playground 文本/规则模拟（仅在用户授权后执行）**：记录实测输入与决策命中路径。
4. **Brain 实播验收（不作为上传默认动作）**：真实 TTS 语音/情感、模板切换 `template.sent`、离线视频 `programme.video.ended`、`_触发词`/`_LLM` 后缀 `userId` 的连续对话与冷却追踪、FaceMarket 资产播放与真实弹幕表现。

---

## 选评队列（`live_audience`）与虚拟弹幕 `userId` 回归测试主动提醒（必含交付项）

每次完成配置上传并向用户交付结果时，**必须在回复中专门单列提醒用户执行回归测试**：

- 展示本次实际写入线上的 `live_audience` 全量值（`enabled`、`llm_enabled`、`reject_keywords`、`accept_keywords`、`reject_rules`、`accept_rules`、`capacity`、`expiry_seconds`）。
- 给出 **3 类推荐回归测试用例** 供用户通过 Chat Playground 或可控测试会话验证：
  1. **正常聊天/夸奖短口语弹幕**（含 `2–6` 词短口语及 `pls`/`rn`/`lol`/`omg` 等缩写，确认正常进入队列并获得人设回复，不被 `live_audience` 误杀）；
  2. **命中指令关键词或触发词的虚拟/真实弹幕**（确认按表序和关键词顺序准确命中预期规则、且 `_触发词`/`_LLM` 拼接 `userId` 被 Brain 正常接收）；
  3. **多轮等待/离线播放/长冷却期间的弹幕**（确认带 `Wait seconds` 的问询步支持提前回复直通下一步、普通弹幕在离线期间按 180 秒排队，且高冷却彩蛋命中冷却时按预期回落）。


`live_audience_only` is always compiled and saved as `true` for this workflow.
