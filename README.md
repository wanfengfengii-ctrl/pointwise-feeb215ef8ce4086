# 青河口述史馆离线编册服务

馆藏员冻结录音摘要版本。编务将章稿排成导览树并为展间编册台签发移章工作单。工作台收单后可以独立校样、确认和复领原执。编务交回原执，齐件后领讲人可以按发布原号领取固定目录。

## 运行

需要 Python 3.11 及其标准库。项目根目录下的正常回归入口由控制台提供。

```text
python3 -B check_project.py
python3 -B demo.py
```

演示使用临时目录、独立中心和工作台数据库及环回 HTTP。它登记示例素材、发布早班版、让两台在中心停止后各自确认、重开原库复领，并走到齐件发布。回归另核对反向交回、版本引用、失答重投和历史读取。

手动启动时，在项目运行目录生成安装密钥，再在不同终端启动中心和两台。首次使用项目内独立数据库路径。各服务重开时沿用原数据库和安装密钥。

```sh
python3 -B -c 'import secrets; print(secrets.token_hex(32))' > installation.key
python3 -B -m dispatch.office_http --db office.sqlite --key-file installation.key --port 8000 --sample
python3 -B -m desk.local_http --db east.sqlite --desk east --key-file installation.key --port 8001
python3 -B -m desk.local_http --db west.sqlite --desk west --key-file installation.key --port 8002
```

安装密钥只交给这一馆的受信服务，用于校验中心签发的原单和台端首执。HTTP 请求由调用方在中心和工作台之间传递原单和首执。服务只监听 `127.0.0.1`。`--sample` 与 `POST /sample` 使用同一初始化逻辑，首次事务写入样例，已有样册时返回当前修订。

## JSON HTTP

成功操作统一返回 HTTP 200 及 JSON。标识和具名文本为非空白字符串，按原值比较或保存。路径中的标识使用 URL 百分号编码。输入对象严格按所列字段提交。普通坏输入为 400，未知资源为 404，原号冲突和待交回为 409。错误响应有 `error`、`message`，可附相关资源标识。

| 接口 | 服务与请求 | 成功结果与失败边界 |
| --- | --- | --- |
| 示例初始化 | 中心 `POST /sample`，对象 `{}` | `river` 的当前完整目录。重复初始化保留已提交的修订及读序。 |
| I1 | 中心 `POST /materials`，`material_id`、`version`、`name`、`summary` | 冻结原字段。同参复领，空摘要和同版本改参返回 `INVALID_MATERIAL`。`GET /materials/{material_id}/{version}` 查精确版本。 |
| I2 | 中心 `POST /catalogs`，`book_id`、`root`、`chapters`、`edges`。`GET /catalogs/{book_id}` 查当前目录 | 返回根、修订、有序父边、章稿和 `reading_order`。缺精确素材、重章和非法树拒绝，重复提交首版返回 `CATALOG_EXISTS`。 |
| I3 | 中心 `POST /orders`，`book_id`、`request_id`、`desk_id`、`chapter_id`、`parents` | 返回原工作单及 `requested` 和 `approved`，包括册、台、原章、发单修订和原发父边。无相容项返回 `NO_COMPATIBLE_OPTIONS`，同号改参返回 `REQUEST_CONFLICT`。 |
| I4 | 工作台 `POST /intakes`，`permit` 为 I3 的完整响应。`GET /intakes/{order_id}` 读原收单 | 返回原单与 `proof`，含发单修订、被移章、原父章、许可项和读序。错台、无效签记或同号异件返回 `INTAKE_CONFLICT`。 |
| I5 | 工作台 `POST /confirmations`，`order_id`、`parent_id` | 返回唯一首执、实际父章、原出处和签记。未授权父章返回 `UNPERMITTED_CHOICE`，成功首执后的改参返回 `CHOICE_CONFLICT`。 |
| I6 | 中心 `POST /returns`，`permit` 为 I3 完整响应，`receipt` 为 I5 完整响应 | 返回兑现修订和原首执。同执重投返回首次记录，身份或实际许可不符时返回 `RECEIPT_MISMATCH`。 |
| I7 | 中心 `POST /editions`，`book_id`、`request_id` | 返回发布原号、修订、根、读序、冻结章条及办理出处。待交回时只返回 `PENDING_RETURNS` 和 `pending_order_ids`，齐件后可重投同一请求。成功请求原号绑定原册。 |
| I8 | 中心 `GET /editions/{edition_id}` | 查相同的冻结发布响应。未知原号返回 `EDITION_NOT_FOUND`。 |

I2 的每个章稿含 `chapter_id`、`title` 和 `material`。素材引用由 `material_id` 与 `version` 组成，结构根可用 `null`。`edges` 为 `[子章号, 父章号]` 数组，输入的同父边次序决定兄弟次序。样册及合法组册请求可参照 `samples/workday.json`。两张典型领单请求如下。

```json
{"book_id":"river","request_id":"room-a","desk_id":"east","chapter_id":"A","parents":["B","C"]}
```

```json
{"book_id":"river","request_id":"room-b","desk_id":"west","chapter_id":"B","parents":["A","C"]}
```

## 目录与办理口径

`catalog/trees.py` 核对唯一根、父边完备及可达性。读序采用省略根的深度优先先序，兄弟按保存次序遍历。移位保留原章号、后代及素材引用，从原位置移除整枝并追加到目标父章子序列末尾。目标等于当前父章时仍执行末尾追加。

`dispatch/eligibility.py` 检查任意兑现前缀。对每个新候选，将当前父边、在办单仍可产生的父边及该候选并入可能父边关系。在办单分别移动不同章，一个环至多选取每章的一条父边，因此环中的边可以同时出现在某个兑现前缀。关系无环时，所有前缀仍是原根单树。许可按原申请次序去重。中心收到原执并交回之前，该工作单的全部批准项仍参与签发裁决。

台端只用本地原单落实首次确认。同单同参重开复领原首执，异参保留第一次选择。中心的发单检查和写入处在同一事务，目录推进与交回记录也在同一事务。交回仍使用原章号，发单出处可随原单查验。发布用一个中心事务核齐及冻结，出处按签发顺序保存并记录各自实际交回修订。历史响应只使用保存的出版件。
