# 维护约定

## 文件分工

- `SKILL.md`：入口、四级通道选择、端到端流程与完成提醒约定。
- `references/login.md`：固定域名、个人卡密接管、会话复用与凭证隔离。
- `references/transport.md`：四级跨宿主兼容通道、已验证线上 REST API 列表与快速建号边界。
- `references/mapping.md`：生成包与后台 Schema v2 字段映射和推荐默认值。
- `references/batch.md`：包编译、离线递归合并、校验规则、归一化对比及恢复决策。
- `references/workflow.md`：API 批量执行顺序、分组冲突与部分成功恢复、L2/L3 降级及快速建号流程。
- `references/verification.md`：列表回读、四层证据边界与 `live_audience` 回归测试提醒约定。
- `scripts/preflight.py`、`scripts/compile_package.py`、`scripts/batch_config.py`、`tests/`：只读预检、包编译、离线校验合并与脱敏单测。

## 验证

在仓库根目录运行：

```bash
python -m unittest discover -s tests -v
git diff --check
```

## 本地工作区约定

改造与测试在独立工作区进行时，未经用户明确指示，不覆盖本机全局技能或插件目录。
