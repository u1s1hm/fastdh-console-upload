# 包到控制台字段映射

正式上传内容严格读取包根目录的 **正式文件**；`中文译本/` 仅作团队审核对照（其界面字段与选项名使用 FastDH 官方中文界面术语），不上传控制台。

## 一、包文件到控制台对象映射

| 包内来源 | 控制台位置 / API 目标 | 编译与核对规则 |
|---|---|---|
| `Soul.md` / `Agents.md` | `bot_profile.soul_md` / `agents_md` | 原文 LF 标准化后完整保存；勿把本场临时编排塞入 `Soul.md` |
| `video_template_*.md`、`multimedia_*.md` 及声明知识 MD | `OpenFM` Knowledge 库/域 (`files`) | 仅此范围上传知识库；统计实际成功上传数 `N`，动态计算 `knowledge_limit = clamp(N, 1, 50)` |
| `LiveScript.md` | `config.live_script_md` | 保存后与回读正文（统一换行符）逐字一致 |
| `Prologue.md` / `LiveMat.md`（若存在） | `config.live_prologue_md` / `live_mat_md` | 仅存在时写入；手写正式正文不点击 Prepare content |
| `LiveScript_Nonempty_Line_Index.md` `## Scenario Settings` | `config` 各运行/情感/检索开关 | 新场用推荐默认、更新场保留未改基线 |
| `LiveScript_Nonempty_Line_Index.md` `## Line Speech Emotions` | `config.live_script_entries` | 按非空口播行对齐文本与 9 类合法情感，笔记行补 `natural`，保留基线匹配行的 `speech_*` UUID |
| `LiveScript_Nonempty_Line_Index.md` `## Programme Orchestration` + 6 列 `## Simulated Comments` | `config.live_programme` (Schema v2) | 13 列映射至 `elements[]`；自动算 `source_hash`；1-based 循环转 JSON `[start-1, end)`；虚拟弹幕 `userId` 统一用 `_` 连接（无空格无 `&` 的 `_<触发词(空格替为_)>`/`_LLM`）、`nickName` 组装成 `userInfo` JSON 字符串 |
| `Media_Resources_and_Pending_Checks.md` `## Audience Comment Selection` | `config.live_audience` | 记录筛选规则（关键词用观众输入语种，语义过滤规则中文优先）与防指令碰撞条款 |
| `Media_Resources_and_Pending_Checks.md` 17 列规则表 + 13 列动作表 | `config.interaction_workflows` | 按顺序映射 **Comments** 规则与 1–8 步动作（含 `audience_wait_seconds`） |

---

## 二、关键配置规则与默认映射

1. **语音情感**：默认 `speech_emotion_enabled = true`。若对已有场景仅局部改文案，须用 `compile_package.py --baseline <current.json>` 匹配未改行的 `speech_*` UUID。
2. **播报语言约束**：
   - `live_script_language = "English"`（生成文稿语言配置）。
   - 真实播出语种与专有名词白名单直接写死在 `Agents.md`，编译器默认不生成 `config.speech_language` 字段。
3. **记忆与知识检索（默认开启 + 动态条数）**：
   - `context_routing.memory = "hybrid"`，`memory_limit = 6`（或包中指定的 `1–50`）。
   - `context_routing.knowledge = "hybrid"`，`knowledge_limit = clamp(实际上传OpenFM的MD总数, 1, 50)`；若 `0` 份知识/模板文件上传，自动回退为 `knowledge = "disabled"`。
4. **节目编排 Schema v2**：
   - 仅支持 `live` / `template_video` / `simulated_comment` 三种类型，上限 **500** 项、JSON ≤ 1,000,000 UTF-8 字节。
   - **实时口播与三态协同**：`live` 默认 `end_condition = "video_ended"`（无稿接话窗可用 `"duration"`）、`template_switch_mode = "GRACEFUL"`、**`background_loop = true`（默认勾选循环播放背景模板）**、**`max_performances = null`（每轮表演次数上限留空）**、`live_end_mode = "graceful"`。真实与虚拟弹幕均直接在 `live` 口播句末触发回复或切换离线视频并自动续播。
   - **虚拟弹幕编译映射与并发校验**：`preflight.py` 校验 6 列虚拟弹幕全表文案无重复（推荐 `2–7` 词真实短口语/短词拼接）、`Trigger keyword` / `Expected rule` 与规则顺位一致、`userId` 为无空格无 `&` 的 `<短前缀>_<触发词(空格替为_)>` 或 `<短前缀>_LLM`（1–64 字符），并在出现相邻连发波次时拦截 `Per session` 冷却与低队列容量风险。编译器输出 `userId` + `userInfo: '{"nickname":"...","imgurl":""}'`；`batch_config.py prepare` 在重合并线上回读基线时会自动剥离旧 `user_id`/`user_info` 蛇形键并升级为可写驼峰字段，`compare` 自动完成读写两侧归一化。
   - **缺陷拦截**：严禁提交 `max_performances == 1` + `end_condition == "performance_limit"`（后端已知缺陷）。
5. **互动规则与步骤（仅弹幕）**：
   - 当前统一只配 **`Comments`（弹幕）规则**（不配置 `Gifts` / `Buttons` / `Cards`）。
   - **默认参数**：常规规则 **`cooldown_seconds = 1`**（明确需要少触发的稀有彩蛋或重型视频动作可设更高冷却）、**`expiry_seconds = null`（留空）**、`timing = "after_current_speech"`、`return_policy = "resume"`、`failure_policy = "abort"`。
   - **即时反馈（`feedback`）**：长推理 / 趣测 / 塔罗等多步复杂规则必配目标播出语种（英语）简短提示；短平快问答和直切原声离线片留空（`""`）。
   - **`audience_wait_seconds`**：`0–300`，单规则全步之和 ≤ `1200s`；单轮问答 / 纯切视频 / 最终收尾步设 `0`；多步交互中每个发问等观众回复的步骤设 `15–30`。
   - **中英文分工**：`LLM condition`（`semantic`）、选评 `reject_rules`/`accept_rules`、规则名 `name`、`Generate reply` 指令默认中文优先；`Keywords`、`feedback`、`Speak text` 使用目标播出语种。
   - 规则语义预览通过 `Chat Playground` 进行。
6. **选评队列（`live_audience`）回归提醒**：
   - 按包内配置写入并在每次交付后主动提醒用户在后续回归测试中确认其过滤行为符合预期。


`live_audience_only` is always compiled and saved as `true` for this workflow.
