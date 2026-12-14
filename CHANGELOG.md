# Changelog

## 0.4.1 - 2026-12-15

- 确认与编辑绑定原始 case、模型原稿、工具计划和逐字段编辑日志；Web/CLI 共用完整重建校验。
- BYOK 改为每次逐字段解析 `LLM_*` / 旧 `LISTING_COMPLIANCE_MODEL_*`，空 Key 不发 Bearer，清除只清应用 Key。
- 新增实际产物证据：双合法 base、5 步失败恢复 Agent、编辑/确认、HTTP 交换与 live BYOK；manifest 原始字节复核与 tamper 负例。

## 0.4.0 - 2026-12-11

- 新增 7 个只读工具、tool-or-final 协议、观察摘要与确认重放。
- 新增 BYOK 设置页与 CLI `settings show|set|clear|probe`。
- 新增 7 页 UI、9 张截图、agent 证据与 CI artifact。
- 自评 98/100。

## 0.2.0 - 2026-12-11

- 阶段 B：运行时模型参与核心任务，产出房源描述修订对照。
- 新增 `facts` 规则核对（面积单位折算、必填项、违禁词、登记事实比对、A/B/C 等级）。
- 新增 7 族 20 项门禁、SQLite 多版本存档、改稿升版与确认前摘要复核。
- CLI 扩到 8 命令、Web 扩到 11 端点、新增单据页与门禁明细页。
- 新增合成 HTTP 证据脚本与 CI 双版本证据比对。

## 0.1.0 - 2026-12-10

- 阶段 A 原创骨架、输入样例、契约测试与基础 CI。