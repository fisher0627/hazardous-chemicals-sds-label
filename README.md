# chemical-one-book-one-label

为中国大陆市场危险化学品的 SDS（安全技术说明书）和安全标签提供一套可追溯的编制与质控工作流。它强调：同一事实来源、草案与发布版分离、分类依据可追溯，以及 1:1 标签打印检查。

![危险化学品一书一签：SDS、GHS 安全标签与发布质控](assets/social-preview.png)

> 这是编制和质控辅助工具，不是危险性鉴定、危险化学品登记结论，也不代替生产/进口企业的法定审核与批准。

## 为什么使用它

“一书一签”常见的风险不在于缺少模板，而在于上游资料、SDS、标签和实际打印件之间发生漂移。这个 Skill 用单一产品安全记录、草案/发布门禁、跨文件一致性和 1:1 打印检查，把这些环节变成可复核的工作流。

中文检索词：`一书一签`、`化学品安全技术说明书`、`中文 SDS`、`危险化学品安全标签`、`GHS 标签`、`GB/T 16483`、`GB 15258`。

English search terms: `China SDS`, `Chinese safety data sheet`, `GHS safety label`, `chemical safety workflow`, `hazardous chemicals`.

## 包含内容

- `SKILL.md`：面向 AI 的完整工作流与发布门禁。
- `references/`：中国合规基线、SDS 16 部分清单、标签打印检查与数据记录结构。
- `assets/templates/production_v2/`：可公开发布的稳定网格 SDS 与安全标签模板。旧模板仅为本地兼容保留，因含第三方作者元数据而被 Git 忽略。
- `scripts/audit_one_book_one_label.py`：发布前数据门禁。
- `evals/`：完全虚构的正反例测试数据。

## 安装与使用

将整个目录放入你的 Codex Skills 目录，或在支持该目录结构的工具中作为本地 Skill 引用。开始任务前，先建立一份不含客户秘密的 `product_safety_record.json`；字段示例见 [`references/product-safety-record.md`](references/product-safety-record.md)。

```bash
python3 scripts/audit_one_book_one_label.py product_safety_record.json
```

在交付目录中确认标签 1:1 PDF 已经输出时：

```bash
python3 scripts/audit_one_book_one_label.py product_safety_record.json --require-artifacts
```

审计通过只表示记录满足本仓库定义的最低门禁；仍须完成分类复核、跨文件一致性、版式渲染和实际打印检查。

## 开发与验证

不需要第三方 Python 依赖。运行内置回归检查：

```bash
python3 -m unittest discover -s tests -v
```

## 推广与共建

首发文案、建议投放位置和可收集的反馈问题见 [`PROMOTION.md`](PROMOTION.md)。一般交流请前往 [GitHub Discussions](https://github.com/fisher0627/hazardous-chemicals-sds-label/discussions)；可复现的问题、规则建议和脱敏案例请求请使用 Issue 模板，帮助补齐真实工作流中的边界条件。

## 公开发布前检查

1. 确认所有 DOCX 模板的作者、公司、修订记录、隐藏文本、Logo、电话和地址均已脱敏。
2. 确认模板、图标、字体均由维护者拥有或允许再分发；详情见 [`NOTICE.md`](NOTICE.md)。
3. 不上传真实配方、客户资料、检测报告、应急电话、成品 SDS/标签或登记材料。
4. 发布版任务始终重新核验适用法规、标准状态、运输方式、地区和客户要求。

## 许可证

本仓库的原创代码与文档采用 [MIT License](LICENSE)。模板的公开再分发以 `NOTICE.md` 中的权利确认前提为准。
