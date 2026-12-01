# 批量编译、差异校验与恢复工具

本技能通过三个纯 Python 标准库离线工具打通生成包与线上配置（均不发网络请求、不读写凭证、不修改源包目录）：

1. `scripts/preflight.py`：只读结构、触发词顺位归因与平台边界预检。
2. `scripts/compile_package.py`：把 `fastdh-live-package` 产物确定性编译成 `config-save` 载荷。
3. `scripts/batch_config.py`：基线对比、保留未知字段/已有 ID 的递归合并、合法性校验、回读比较与恢复决策。

---

## 标准离线管线用法

先用 `GET /api/fastdh/bot-profiles/{agent_id}/scenario-profiles` 读取线上当前目标 Scenario JSON 保存到包外工作目录（如 `current_scenario.json`），然后执行：

```bash
# 1. 预检配置包
python scripts/preflight.py "/absolute/path/package"

# 2. 编译配置包（结合真实 target 与上传数动态算 knowledge_limit）
python scripts/compile_package.py "/absolute/path/package" \
  --scenario-id "scn_xxx" \
  --collection-id "kb-xxx" \
  --domain "general" \
  --uploaded-md-count 5 \
  --baseline "/work/current_scenario.json" > "/work/compiled.json"

# 3. 构造 batch_config prepare 输入并校验合并结果
python scripts/batch_config.py prepare "/work/prepare_input.json" > "/work/prepared.json"
```

提交 `prepared.json` 中 **`config`** 字段给 `POST /api/fastdh/scenario-profiles/{scenario_id}/config-save`（或填入 L2 页面 JSON 弹窗），然后再从列表接口回读保存后的完整对象，写入 `/work/readback.json` 执行全量比较：

```bash
python scripts/batch_config.py compare "/work/expected.json" "/work/readback.json"
```

---

## 核心校验规则

1. **Schema v2 与上限**：
   - `live_programme.schema_version == "2"`，元素数量 ≤ `500`，序列化 JSON ≤ `1,000,000` UTF-8 字节；`live` 项默认 `background_loop = true`、`max_performances = null`。
   - 元素类型仅限 `live`、`template_video`、`simulated_comment`；拒绝非法字段键。
   - 循环范围 `[loop_start, loop_end)` 为 0-based 半开区间，必须满足 `0 <= loop_start < loop_end <= len(elements)`（或同为 `null`）。
2. **`source_hash` 与逐行情感**：
   - `compile_package.py` 按控制台精确算法 `sha256('\n'.join(stripped nonempty lines))` 计算 `source_hash`，避免保存报错 `Programme script section is stale`。
   - `live_script_entries` 文本序列必须与 `live_script_md` 全部非空行逐行相等，情感值必须属于 9 个平台合法标签；已有文本未改的行自动沿用原 `speech_*` UUID。
3. **虚拟弹幕 6 列溯源与读写归一**：
   - `text` 1–500 字符且严禁 `\r`、`\n` 或控制字符；全表无重复 `Text`。
   - `userId` 1–64 字符、全文严禁空格与 `&`（触发词中的空格统一替换为 `_`），且统一用 `_` 拼接为 `_<触发词(空格替为_)>` 或 `_LLM` 结尾；`preflight.py` 交叉核验第一匹配规则（按表序优先）和第一匹配关键词（按列表先后）一致。
   - `userInfo` 必须是含 `nickname` 与 `imgurl` 的合法 JSON 字符串；`prepare` 自动剥离服务端基线自带的 `user_id`/`user_info` 确保提交可写格式，`compare` 自动执行双端归一化。
4. **弹幕互动规则与连续对话**：
   - 仅允许 `Comments` 类型；`interaction_workflows` 最多 50 条规则，每条 1–8 步；每步 `audience_wait_seconds` 整数 `0–300`，单规则之和 ≤ `1200`。
   - 阻断拦截：`max_performances == 1` 且 `end_condition == "performance_limit"`。
   - `compare` 自动忽略服务器下发的 `revision` / `schema_version` 派生键及脚本正文的 `CRLF/LF` 差异。
5. **显式数组替换与删除保护**：
   - 更新已有配置时，只有明列在 `replace_arrays` 中的数组才允许替换，被删的既有元素/规则 ID 必须明列在 `delete_ids` 中，未授权更改直接中止。

---

## 异步恢复决策

```bash
python scripts/batch_config.py recover "/work/evidence.json"
```

- `processing` → `wait_existing_job`（继续轮询现有知识处理任务，不重复提交）。
- `saved` → 比较预期与回读一致则 `skip`，不一致则 `rebase`。
- `confirmed_absent` → `retry_in_authorized_scope`。
- `timeout` / `failed` / 未知 → `readback_required`（严禁盲目重试非幂等创建动作）。
