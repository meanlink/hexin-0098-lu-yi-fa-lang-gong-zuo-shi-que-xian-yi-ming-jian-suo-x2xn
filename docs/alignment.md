# 跨语种查找

传 `query`、`source_locale`、`target_locale`。有基材或工序时填写 `material`、`phase`。已缓存结果的客户端可同时发送 `expected_generation`，词典已变化时重新查找。语言支持中文 zh、法文 fr、英文 en。大小写、全角和弯直引号归一，法语重音仍区分词形。

- `matched` 返回目标术语、双方来源与同语说明，经批准的说明会注明标本版本和编校人。
- `caption_unavailable` 表示两边术语可对应，最近标本缺少该语言签审后的说明。
- `context_required` 表示当前短语同时对应不同缺陷，需补充基材或工序。
- `translation_quarantined` 表示短语的翻译关联已撤回，命中的整段保留隔离状态。
- `translation_evidence_changed` 表示已签发条目失去当前证明，需重新复核。
- `aligned_term_unavailable` 表示源表达有效，目标语言未获得同义证明。
- `no_terms` 表示所请求语种没有认出的词组。
