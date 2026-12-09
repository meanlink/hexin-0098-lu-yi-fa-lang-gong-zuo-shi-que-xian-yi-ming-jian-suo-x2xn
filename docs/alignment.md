# 跨语种查找

传 `query`、`source_locale`、`target_locale`。有基材或工序时填写 `material`、`phase`。已缓存结果的客户端可同时发送 `expected_generation`，词典已变化时重新查找。语言支持中文 zh、法文 fr、英文 en。大小写、全角和弯直引号归一，法语重音仍区分词形。

## 整句图说检索

`query` 可以是单个词目，也可以是一整句显微说明。连续汉字合并为一个词块，已签发的中文术语（如“针孔”）可以在更长的句子（如“蓝釉中的针孔需要复核”）内部命中。基材与工序词在同一句中出现时自动补全情境，无需另传 `material`：

- “铜胎 42 微米的 pit，孔缘无隆起”与“a pit on copper …”按铜胎解析为针孔（PIN）。
- “钢胎深坑 …”或 “deep pit in the steel …”按钢胎解析为深凹坑（BLOW）。
- 只有单独的 “pit” 且句中、参数里都没有基材时，仍返回 `context_required`，请使用者补基材。
- 显式传入的 `material`、`phase` 优先于句内推断；每条命中带 `context_inferred` 标记哪些情境来自句子本身。

## 批量入口

`cross-language-batch` 在一次请求里对最多 120 条说明共享同一份只读快照（词格、证据核验、标本只装载一次），返回 `results` 数组，顺序与提交一致，全部盖同一个 `generation`。120 条批次的第九十五百分位返回耗时不超过 800 毫秒。单条仍用 `cross-language-search`，两条入口在相同输入下结论一致。

## 返回状态

- `matched` 返回目标术语、双方来源与同语说明，经批准的说明会注明标本版本和编校人。每条标本附 `lexicon_generation`（取自当次签审词典）与 `caption_signed_revision`（图说签审草稿版本），库房据此把照片与签审版本逐项核对；译名词典换版不影响仍在签审有效期内的照片说明。
- `caption_unavailable` 表示两边术语可对应，最近标本缺少该语言签审后的说明。
- `context_required` 表示当前短语同时对应不同缺陷，需补充基材或工序。
- `translation_quarantined` 表示短语的翻译关联已撤回，命中的整段保留隔离状态。
- `translation_evidence_changed` 表示已签发条目失去当前证明，需重新复核。
- `aligned_term_unavailable` 表示源表达有效，目标语言未获得同义证明。
- `no_terms` 表示所请求语种没有认出的词组。

## 失效拒绝与复核账本

来源撤回、译名撤回、缺陷换代、图说重编待签或照片撤下时，旧译名与旧图说都不会再进入结果。每次拒绝都向只增不删的 `reconciliation_ledger` 追加一条记录（主体、语种、原因、细节、摘要），同一拒绝在重试下保持同一条。编校用 `reconciliation-ledger` 按代次、档号或原因筛选；底层译名、图说与撤回原因始终保留，复核记录不发生数据丢失。

