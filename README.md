# FastDH 团队上传技能

[技能入口](SKILL.md) · [维护约定](MAINTAINING.md) · [版本号](VERSION)

与 `fastdh-live-package` 端到端配合：对内容包执行离线预检、确定性编译 FastDH Schema v2 全量配置、复用成员已登录浏览器会话批量上传模板知识并提交 `config-save` 分组保存，最终完成列表回读逐字段验收。

## 核心能力

- **端到端直传编译与溯源校验（`scripts/preflight.py` + `scripts/compile_package.py`）**：
  - 校验 6 列虚拟弹幕（`Trigger keyword`、`Expected rule`、`userId` 无空格无 `&` 的 `_触发词`（空格替为 `_`）/`_LLM` 格式与 64 字符上限、按规则表顺序和关键词顺序先命中匹配），拦截重复弹幕与并发连发误配 `Per session` 冷却冲突；
  - 强制仅配置 `Comments` 弹幕规则，拦截 `max_performances=1` 搭配 `performance_limit` 后端缺陷；
  - 编译出 `live_script_md`、`live_script_entries`（含逐行情感与基线 UUID 复用）、精确 `source_hash`、`live_programme`（`live` 默认勾选 `background_loop = true`、`max_performances = null`）、`interaction_workflows`（含 `audience_wait_seconds`）、`context_routing`（`memory=hybrid` + 动态 `knowledge_limit`）与 `live_audience`。
- **四级兼容通道**：优先同源登录态 REST API 批量写入（免扩展、兼容 Ego Lite `page.fetch` 等宿主），降级支持页面 `JSON` 弹窗与语义 DOM 表单，可选支持外部极简纯伴聊快速建号接口。
- **基线重合并与精确验收（`scripts/batch_config.py`）**：合并线上基线时自动升级 `user_id`/`user_info` 为可写驼峰字段并保护未改 ID 与未知字段；回读使用列表接口执行精确比对并主动提示 `live_audience` 回归验证。

## 本地离线工具与测试

```bash
python scripts/preflight.py "/absolute/path/package"
python scripts/compile_package.py "/absolute/path/package" --scenario-id "scn_xxx" --collection-id "kb-xxx" --domain "general"
python -m unittest discover -s tests -v
```


`live_audience_only` is always compiled and saved as `true` for this workflow.
