# 构建状态

- 阶段：C 运行时模型真实参与完成，第 1 轮退回整改完成
- 版本：0.4.1
- 最终自检：静态自检 + 远端 CI；不声明整仓通过
- 当前可运行：CLI 13 命令（含 `agent`、`settings`）、Web 7 页 + API、SQLite 多版本
- 阶段 C 能力：7 个只读工具、tool-or-final 5 步、至少两个不同工具、确认时重建 case/facts/draft/gate/plan/edit_log 并逐工具重放观察与 SHA、BYOK
- 样例结果：7 条待修订、阻断 4 条、合规等级 C、折算面积 89.2 平方米、20 门禁全过
- 整改证据：双合法 base、5 步失败恢复 Agent、编辑/确认、17 文件×2 manifest/tamper 与 live BYOK，由 CI 生成并上传
- 下一步：随批次第 25/40 仓送 Codex 统一审核，40 仓齐备前不开放单仓审核
- 边界：未在本机运行项目 pytest/E2E；只使用合成 HTTP，不使用真实 Key 或真实房源。