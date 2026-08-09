# 产品安全记录

建议以JSON、YAML或受控表格维护。关键字段示例：

```json
{
  "release_status": "draft",
  "product": {"chinese_name": "", "english_name": "", "kind": "substance|mixture", "cas": "", "package_spec": ""},
  "supplier": {"name": "", "address": "", "phone": "", "emergency_phone": ""},
  "classification": {"categories": [], "pictograms": [], "signal_word": "", "hazard_statements": [], "precautionary_statements": [], "basis": []},
  "sds": {"number": "", "version": "", "revision_date": "", "change_summary": "", "sections": {"1": "complete"}},
  "label": {"template": "", "template_mode": "stable_grid", "package_spec": "", "size_mm": {"width": 0, "height": 0}, "actual_size_pdf": ""},
  "artifacts": {
    "sds_docx": {"path": "", "sha256": ""}, "sds_pdf": {"path": "", "sha256": ""},
    "label_docx": {"path": "", "sha256": ""}, "label_pdf": {"path": "", "sha256": ""}
  },
  "review": {"classification_reviewer": "", "release_approver": "", "output_content_reviewer": "", "visual_reviewer": "", "print_reviewer": "", "print_date": ""},
  "template_carryover_check": {"result": "passed", "reviewer": "", "checked_date": "", "excluded_values": []},
  "sources": [{"fields": [""], "source": "", "date": "", "status": "confirmed"}],
  "regulatory_snapshot": {
    "checked_date": "",
    "classification_standard": {"identifier": "", "source": "", "status": "current"},
    "sds_standard": {"identifier": "", "source": "", "status": "current"},
    "label_standard": {"identifier": "", "source": "", "status": "current"}
  },
  "print_check": {"result": "passed", "package_spec": "", "checked_width_mm": 0, "checked_height_mm": 0}
}
```

`kind=mixture` 时不要强制填写产品CAS。危险组分及其CAS、浓度范围应在SDS第三部分另行维护。

发布版必须列出四个成品的本地路径和 SHA-256；`label.actual_size_pdf` 与 `artifacts.label_pdf.path` 必须完全相同。审计会检查两个 DOCX 是否包含当前的产品、供应商、SDS 编号/版本、警示词及首条 H/P 短语，扫描“暂无资料”和旧 GB 30000:2013 残留，并检查 PDF 可读、标签仅一页且页面尺寸与 `size_mm` 相符。`template_mode` 默认使用 `stable_grid`；如客户强制使用旧模板，填写 `legacy_approved`，在 `review` 中增加 `legacy_template_reviewer` 和 `legacy_template_reason`，并在 `template_carryover_check.excluded_values` 填写该旧模板中的旧公司、地址、电话、产品名或其他不得带入的原始值。

来源按字段覆盖，发布版至少覆盖：`product.chinese_name`、`product.kind`、`supplier`、`classification`、`sds`、`label.package_spec`。可在一条来源中用 `fields` 同时声明多个已确认字段。

每次发布重新填写 `regulatory_snapshot`：分类、SDS、标签三类标准均需有本次核验日期、标准标识、官方或受控来源和“现行”状态；不得沿用 GB 30000 系列的 2013 版标识。`print_check` 记录与包装规格一致、且与 `size_mm` 相符的实际检查尺寸和通过结果；复核人及日期写在 `review`。
