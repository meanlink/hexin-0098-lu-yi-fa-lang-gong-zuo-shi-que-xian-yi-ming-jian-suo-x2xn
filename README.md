# 炉译 · 珐琅工作室缺陷译名检索

南埠工作室用显微照片比对练习样板和退件，英文、法文、中文图录对凹坑的写法常有重叠。炉译保存缺陷分类、术语证据和照片说明，在来源修订或译名撤回后立刻收回失去证据的检索结果。示例资料来自虚构工作室，来源标识可在同一 SQLite 档案内追溯。

## 本地启动

在工程目录使用 Python 3.11.2，无需安装依赖。

```sh
python3 -m unittest
python3 -m app demo
python3 -m app seed
python3 -m app call cross-language-search --body '{"query":"needle hole","source_locale":"en","target_locale":"fr","material":"copper"}'
docker compose up --build --wait
```

`python3 -m app api` 默认监听 8000。Docker 端口可在 [.env.example](.env.example) 所列变量中修改。HTTP 登录走 `POST /session`，业务调用走 `POST /commands/操作名`。样例账号 viewer / viewer-demo、operator / operator-demo、admin / admin-demo。本地运行之外应换成站点自己的密码与签名密钥。

| 使用者 | 可执行动作 |
|---|---|
| 工作室学员 | 查缺陷区分点、跨语言找标本、查看签版 |
| 图录编校 | 录入标本及说明，提交译名候选，登记来源和页码，复核证据与词典清单 |
| 负责人 | 修订缺陷分类，批准照片说明及译名，撤回不当来源或译名，发布有效词典 |

同一个 `pit` 可以指铜胎针孔或钢胎深凹坑。检索既接受单词目，也接受一整句显微说明：当基材和缺陷写在同一句里（“铜胎 42 微米的 pit，孔缘无隆起”、“钢胎深坑…”），系统从句中提取基材并落到当前目标语译名；只有单独的 `pit` 这类没写清对象的请求才返回 `context_required` 请使用者补情境。带上基材后得出相应缺陷分类、目标语言术语和通过复核的照片说明。单条图录只有同一机构的多本册子重复提及，证据仍可能不足。批准后的释义在签版后进入查询。来源撤回、译名隔离、分类换代和照片重编在查询时重新检查，并把每一次对失效译名或旧图说的拒绝写入只增不删的复核账本。

`cross-language-batch` 在一次请求里对最多 120 条说明共享同一只读快照，第九十五百分位返回耗时不超过 800 毫秒。返回标本带 `lexicon_generation` 与 `caption_signed_revision`，让库房在词典换版、照片仍停在上一版时仍能按签审版本核对照片。

`domain/` 负责分类、标本、术语、证据、发布和在线检索。样本数据在 `fixtures/`，共同的运行入口在 `app.py` 和 `runtime/`。

- [图录证据与签发](docs/curation.md)
- [检索返回值](docs/alignment.md)
- [HTTP](docs/http.md)
- [本地运行](docs/operating.md)
- [SQLite 状态](docs/persistence.md)
- [备份与恢复](docs/recovery.md)
- [权限](docs/roles.md)

MIT 许可，见 [LICENSE](LICENSE)。
