# 产品安全记录

建议以JSON、YAML或受控表格维护。关键字段示例：

```json
{
  "release_status": "draft",
  "product": {"chinese_name": "", "english_name": "", "kind": "substance|mixture", "cas": "", "package_spec": ""},
  "supplier": {"name": "", "address": "", "phone": "", "emergency_phone": ""},
  "classification": {"categories": [], "pictograms": [], "signal_word": "", "hazard_statements": [], "precautionary_statements": [], "basis": []},
  "sds": {"number": "", "version": "", "revision_date": "", "change_summary": "", "sections": {"1": "complete"}},
  "label": {"template": "", "actual_size_pdf": "", "package_spec": ""},
  "review": {"classification_reviewer": "", "release_approver": ""},
  "sources": [{"field": "", "source": "", "date": "", "status": "confirmed"}]
}
```

`kind=mixture` 时不要强制填写产品CAS。危险组分及其CAS、浓度范围应在SDS第三部分另行维护。每个字段应能追溯到来源和确认状态。
