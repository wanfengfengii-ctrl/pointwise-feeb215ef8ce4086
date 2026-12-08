# 双台移章联办

在现有中心、东台 `east` 和西台 `west` 的 JSON HTTP 服务上增加以下办理入口。原接口、素材版本、移章后追加至目标父章末尾的规则及出版格式见 README。沿用各自的 SQLite 库和馆内安装密钥。

## 签单与装单

中心 `POST /paired-orders` 收 `book_id`、`request_id`、`east`、`west`。后两项各为一个对象，字段为 `chapter_id`、`preferred_parent`、`fallback_parent`。例如：

```json
{"book_id":"river","request_id":"joint-morning","east":{"chapter_id":"A","preferred_parent":"B","fallback_parent":"C"},"west":{"chapter_id":"B","preferred_parent":"A","fallback_parent":"R"}}
```

成功返回 `pair_id` 和 `permits`。`permits.east`、`permits.west` 是分别发给两台的完整原件，各包含 `pair_id`、`order_id`、`book_id`、`desk_id`、`chapter_id`、`preferred_parent` 和 `fallback_parent`。附带的资格数据由客户端原样传递。中心 `GET /paired-orders/{pair_id}` 读取原发行响应。已签成功的 `request_id` 同参复领，异参冲突。一组从签出起在办，直到中心核回两执。

工作台 `POST /paired-intakes` 收 `{"permit": 完整原件}`，返回含 `permit` 的对象。工作台 `GET /paired-intakes/{pair_id}` 返回 `permit` 和 `receipt`。本台未首办时 `receipt` 为 `null`。装单只受理本台的真原件，重复装原件可复领。

## 现场确认与中心核回

工作台 `POST /paired-confirmations` 收 `pair_id`、`parent_id`。办理人持有对台原首执时可附 `peer_receipt`，值为对台完整响应。两台交换时可附 `peer_port`，值为对台当前的环回 HTTP 端口，范围 1 至 65535。省略 `peer_port` 时本次按无对台连接办理。停机重开可能换端口，重复领取可重新提供传输字段，也可省略它们。

确认成功直接返回本台原首执。可查字段为 `confirmation_id`、`pair_id`、`order_id`、`book_id`、`desk_id`、`chapter_id` 和 `parent_id`，其余核验数据随完整原执传递。已首办后按同一联办号及同一落点重投，返回原执。只查单或资格未明的请求不产生首执。相容优先落点的联网办理只需要两台可交换，中心可以停机。已持有效对台兼容原执时，两台无需再在线交换就能办理本台优先落点。

中心 `POST /paired-returns` 收 `pair_id` 和工作台响应中的完整 `receipt`。成功返回 `revision`、`receipt`。每次首次核回只兑现对应一章，重投返回首次兑现修订。中心沿 `/editions` 出版。欠执时沿用 `409 PENDING_RETURNS`。新版 `sources` 逐笔包含原工作号、台、章、实选父章、首执号及兑现修订，与原出版接口的出处字段一致。

新增入口成功返 200。格式错误返 400，未知引用返 404。在办冲突、组合失格、首执改参、串组、错台或原件核验失败返 409。优先资格未明返 202，同一台仍可改选兼容。拒绝不推进目录或产生首执。联办件通过普通 `/intakes`、`/confirmations` 或 `/returns` 首办时返 409，普通同册新单在联办未核齐时也返 409。原号复领取到的是对应的旧成功结果。查询路径中的标识使用与原接口相同的百分号编码。

## 样册试办

样册初始读序为 A、B、C。按上例签出两份原件后停中心。只开东台确认 C，弃掉回包正文，重开东台按原参复领。再关东台，西台凭东执确认 A。先核回西执时 B 在 A 下且读序仍为 A、B、C，新册待办。东执核回后读序为 C、A、B，新册列实际两执，早班册仍按原号查读。另开一组，同时争办两个优先落点，重开后按首执查询并复领，最多一方有优先首执，另一方可首办兼容。

`python3 -B paired_workday.py baseline` 演示普通单为何裁去西台 A。联办可试办后，用同一入口运行 `offline`、`both-fallback`、`east-first`、`west-first`、`contest`。`fault-east` 和 `fault-west` 记录实际被截断的对台回复，并用原台库重开办理。回复列表为空时该次调用未触发对台截断。
