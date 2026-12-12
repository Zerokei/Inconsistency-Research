# 单部署场景的路径建模简报

**派发时填写**：入口及允许的分支范围、包内源码目录、编译设置、部署读数 σ、接口版本与字段契约、结构校验命令、模型输出位置。只读所给材料。用中性的路径标识，一条路径对应一次可提交执行。依据互斥的源码分支分别建模，不把另一条路径的守卫或效果带进本路径。

## 执行路径

顶层输出 `{"cases":[...]}`。每个对象包含中性唯一的 `case_id`、入口主体 `caller`、`users`、`contracts`、`execution_context`、`path_constraints`、`facts` 与 `extraction_status`。匿名化保留地址相等与可别名关系，不把每个可变地址参数登记成互异的已部署合约。位置均为包内相对路径和行号。

- 在 `execution_context.frames` 按实际执行顺序记录 `id,kind,target,source_ref`。首帧为 `ENTRY`。子帧的 `parent` 指向仍活跃的父帧，`args` 在父帧解释。普通 `CALL` 令子帧 sender 为父帧 this，代码与存储属于目标；`DELEGATECALL` 只切换代码，保留父帧 sender、this 与存储。内部调用与 modifier 在当前帧展开。代理转发的业务身份须另有封装、解包和信任关系证据。
- 源码读取 `tx.origin` 时，在 `users` 登记一次交易级符号 `Origin`，在所有帧的相应用途直接引用 `"Origin"`。只有当前路径的源码证据支持时，才用 `eq/neq` 约束它与入口 U 或直接 sender 的关系。
- `args` 只绑定地址。先在 `caller/users/contracts` 登记各主体；实参可用已登记地址、父帧的 `@sender/@this/@形参` 或已登记地址读数 `$实例.字段`。首帧没有父帧可引用。`target` 采用同一解析规则，结果必须是已登记的合约；操作效果的端点也须解析为已登记主体。数量、单件编号、期限等标量写入对应字段、条件或注记。
- `execution_context.deployment` 下的 `addresses/flags/lists` 描述读取点适用的 σ，各项附 `source_ref`。地址为已登记地址或 `null`；布尔与成员读数为真、假或 `null`。开放名单缺项保持未知，仅有完整枚举证据时设 `closed:true`。不同部署、阶段或路径中途被改写的槽分别核对。
- 若已证资产效果的端点来自未知地址读数，在部署项保留 `"value":null`。按存储实例、槽键和读时版本登记符号主体，在 `facts` 的对应端点填写符号名，并用 `source_ref` 和 `notes` 标明读数与使用处。例如源码已知收方为个人时，可在 `users` 声明 `"Payee"`，在资金事实填写 `"dst":"Payee"`。同一单元同一版本的读数复用符号，不同符号允许同址。主体类型也未知并会影响结论时，保留各有依据的解释或注明表示缺口。具体地址未知本身不影响符号建边；影响结论的缺口记为 `incomplete`，已证事实照录。
- `execution_context.origins.facts/constraints` 与事实、全局条件分别等长同序；每项填写帧和源码位置。局部引用以 `@sender/@this/@形参` 表示，部署读取以 `$实例.字段` 表示。凭据的 origin 绑定目标资金边 `帧ID.边ID`；签名与承诺另标验证或存储域 `domain`。同名局部变量、不同帧的消费须分别绑定。
- Φ 收入成功提交所必经的条件，保留析取、否定和 revert 语义。若选定一支，例如“本次有正额退款”，把**选择该支所依赖的条件**写进 Φ，并保留相应事实的局部 guard。若意在描述两种情况，则条件只守卫对应事实，不强迫全路径成立。金额不等式在接口仅支持布尔符号时引用同一有来源的谓词；该符号不能证明其他算术关系。
- 同帧的 `flag.name` 相同即共享一个布尔值。分别为手续费非零和退款非零命名，例如 `FeePositive` 与 `RefundPositive`。同一谓词的相反分支则复用原名并改变 `expected`。保留各自操作数和位置。

新路径填写 `caller_code_domain`。可为 `either`（入口调用者可有或无代码）、`code`、`no_code`。仅用当前执行证据收窄。父帧调用其 sender 的代码时，记录 CALL 和该位置的地址约束。地址同一性本身只说明身份。

## 资金流转事实

对每个实际提交的正额效果，记操作前权益人、实际出资人、实际受领人、资产及实例/存储键、数量、本地边 ID 与位置。ERC-20 绑定代币实例；ERC-721 绑定集合与单件 ID；ERC-1155 另绑定数量，批次逐项核对。外部资产划转、内部配对扣增、个人托管权益减少、销毁、铸造和原生币入金/转出分开声明。单边扣账的合约终点只是记账记号。事件、时间戳和读数本身不形成出边。

资产键采用 `ETH`、`ERC20(Coin)`、`LEDGER(Vault, Shares)`、`NFT(Collection, ItemKey)`。括号内实例直接取 `contracts` 中的名字，账本所属实例须等于当前帧的存储实例。`NFT_ALL(Collection)` 可表示条款的集合范围；逐笔资金事实绑定具体资产。对 `nft_transfer_from/nft_approval` 分字段写 `"collection":"Collection", "token_id":"ItemKey"`，也可写具体编号 `7`。单件键使用字母、数字或下划线；`@this` 不能充当 collection，`@item/@tokenId` 不能充当 token_id。集合级批准用 `is_for_all:true`，可省略单件键。

**先确定减少的是哪一方的哪项权益。** 债务人欠款减少是负债核销，保留账本含义和位置。另查谁以何种资产实际付款，债权人收到资产还是获得可提款权益；借款人可提款余额减少仍是个人资产扣减。债务人、付款人与债权人的地址只按证据合并。

**托管交割保留两腿。** 分别输出原主的 `custody_deduct` 和托管实例向实际收方的 `nft_transfer_from`、转账或受益权益增记；二者共享同一场景、存储实例、完整业务键及轮次、资产、数量和路径。记录实际中间实例、原主与最终收方的来源及同一提交的依赖。由下游配对，不能凭两个合约记号相同拼接。差额、余款、费用、权重变化与独立扣款分别取证。同额、同资产线索无法唯一配对时说明歧义。

## 同一操作使用已有授予

使用 `delegation(owner,grantee,scope,use_proof,amount?,guard,source_ref,edge_id)`。原有 `allowance_spend` 与 `nft_approval` 仍可表示原有额度消费及直接单件或集合批准。每个新事实绑定一个 `origin.target`；在路径顶层的 `use_proofs` 中按 `use_proof` 标识登记下列对象，地址用解析后的节点名。每个 `source_ref` 指向相应源码行，`operation_ref` 使用该事实所在帧的调用位置（首帧取入口位置）。事实与目标扣减处于同一存储帧。作用范围填写具体资产键或有实例的集合范围。

| 对象 | 必填字段与来源 |
|---|---|
| `grant` | `form,write,issuer,owner,grantee,scope,cell,version,source_ref`。从持有人建立或授权写入的实际单元取证，`issuer` 填已证明的授予主体。四组对应 `allowance/set_quantity`、`manager/set_boolean`、`item/set_item_operator`、`collection/set_collection_operator`。 |
| `check` | `test,owner,grantee,cell,version,flag,operation_ref,source_ref`。必须是当前操作成功时强制采用的检查；事实位置与此位置一致。额度检查用 `ge_amount` 或 `eq_uint256_max`（同一读取足额或等于无符号最大值），布尔管理人用 `is_true`，单件和集合分别用 `approved_equals_actor`、`operator_is_true`。将检查的真值写入事实的正向 `flag` 守卫，只有该分支必经时才写入全路径条件。 |
| `use` | `target,asset,version,operation_ref,source_ref`。目标填完整的帧与边 ID，持有人、资产和位置取自该笔实际扣减。 |
| `consume` | 仅用于 `ge_amount`，填写 `update,cell,owner,grantee,version,amount,source_ref`，`update` 取 `subtract`，绑定本次受检减法的读版本；事实数量与目标数量均须对应。 |
| `item` | 单件或集合检查还需 `item,field,holder,operation_ref,source_ref`。证明本项操作确由该批准门控，当前权益属于同一持有人及单件。直接转移的 `field` 为 `token`；同一仓位字段扣减写具体字段名，资产键用 `LEDGER(实例, 单件键_字段键)`，这两个组成键均用不含下划线的字母数字标识。 |

`cell` 填“实例.单元”，每次检查核对同一持有人、获准人和状态版本；写端、检查、扣减均单独定位。额度分支未执行减法，不能据此推断它检查了最大值。名称相近、同一编号、旁支上存在检查、另一入口接受同一操作者，均不足以绑定本项操作。跨修改或外调后须重新取证。多笔扣减分别登记独立使用回执。证据不足时照录资金效果并记 `incomplete`。

## 授权事实

资金流与授权独立取证，按具体效果记录持有人、决定者、资产、操作、字段及作用域。把外部入口 U、当前帧 sender、实际 spender/operator 区分开。建模核对主体、操作、资产与实际流向的绑定。金额保留源码操作数和显式门槛，数值换算、舍入及算术等价性证明在建模范围外。

| 依据 | 需要的源码事实 |
|---|---|
| R0 / A1 | 本人处分自己的出边保留身份等式。个人委托须绑定权利人、获准人、对象或数量、成功路径强制的检查及本次消费，区别无限额度足额放行与未检查。NFT 单件批准及全量操作员保留各自范围。spender/operator 为合约 S 的批准只说明 S 可以操作，严禁将其登记为授给 U 的个人 A1。外部 permit 调用单列。 |
| A2 链下签单 | 记录本地实际执行且制约提交的验签、非零身份、验证域、持有人、摘要真实绑定的字段和该次消费的有效性条件。绑定调用者、固定收方或对价分别填条款。对价须核对谁获准动用付款、币种、数量、收款人及支付腿。 |
| A3 链上承诺 | 分开取证建立者的授权、适用业务键/轮次、当前生效状态、绑定的收方或对价、取消与消费条件。按存储域和具体出边绑定。区分“读到地址”与“持有人曾授予此项条款”。适用写端证明作为有来源、有范围的前提登记。 |

价格条款的 `signed_price_amount` 或 `committed_price_amount` 填约定金额符号（如 `Gross`）。若成功路径强制 `paid >= price`，且受检款项属于同单、同币种并实际付给约定收款人，在支持该字段的支付边填 `"satisfies_price":"Gross"`。等额与超额沿用同一门槛。若约定先扣费再付款，沿源码把足额毛款、约定费用和实际付给该收款人的剩余款对应起来；净款边同样填该字段，`amount` 保留实际符号（如 `Net`），费用另建边。直接按约定金额付款也可由同一金额符号匹配。引用门槛、拆分（如有）及实际付款位置，凭据 origin 的 `counter_edge_paths` 明列通往约定收方的一腿或两腿完整边 ID。只有入金门槛、缺少实际支付或结算绑定时，省略该断言并记录缺口。

**公开触发的单一命题。** 对记录 K、条件 G 和效果 E，权利人先前接受的安排，是否允许任意提交者在 G 成立后启动 E？用建仓、竞价履约、赎回/撤销和仍保留的权益裁决；列出支持或反驳该命题的读写位置。持有人可以延后自愿领取并继续保有权重，与到期已归属对手方的交付，可能具有相同的收款地址和时间守卫。函数公开或检查了时间，均不能单独肯定该命题。逐项核对最终受领、数量及附带的其他权益变化。语义先行模式只采用该命题对应的有效回执；否定终止该解释，未知保留缺口。

若本版接口提供 `custody_receipts`，单件 ERC-721 出库使用路径级映射：分别以承诺的证据 ID、扣减边 ID、实际交付边 ID 为键（跨帧用完整 ID），值含 `role, source_ref, occurrence`。三个角色依次为 `public_trigger`、`erc721_custody_debit`、`erc721_delivery`。每个位置对回自身事实；同一个 `occurrence` 表示有证据指向同一笔交割，不能凭名称复用。按真实执行顺序保留扣减、交付、可能竞争的同件流转及各自的 guard。给出事实，供下游在扣减可提交的每个分支核验唯一交付。若本版只支持单件转出，池内记账或多件交割按接口边界交付。

## 输出与检查

跨帧对象的形状如下。替换中性占位值和位置，按实际执行增减帧、资金边、凭据和条件。

```json
{
  "cases": [{
    "case_id": "path_a", "caller": "U", "users": [], "contracts": ["S"],
    "execution_context": {
      "deployment": {"addresses": {}, "flags": {}, "lists": {}},
      "frames": [{"id":"entry","kind":"ENTRY","target":"S","source_ref":"src/Unit.sol:1"}],
      "origins": {"facts":[],"constraints":[]}
    },
    "path_constraints": [], "facts": [], "extraction_status": "incomplete",
    "notes": "填写需要哪一处证据及其影响的操作。"
  }]
}
```

事实示例字段：`allowance_spend(owner,spender,asset,amount,enforced,consumed)`、`nft_approval(owner,operator,collection,token_id/is_for_all)`、`signature(signer,signed_assets,...)`、`onchain_commitment(creator,creator_authentic,active_checked,committed_assets,...)`。金额字段用非空字符串记录数值或操作数符号；金额和 ID 在跨帧后仍对应同一操作数。条件可用 `eq/neq(lhs,rhs)`、`flag(name,expected)`、`member(list,key)`、`and/or(clauses)`、`not(clause)`。仅有与本次价格条款对应的付款路径才能写入凭据 origin 的 `counter_edge_paths`。

按随包字段契约选用 `transfer_from`、`custody_deduct`、`nft_transfer_from`、`balance_credit` 等资金事实和 `allowance_spend`、`nft_approval`、`signature`、`onchain_commitment` 等授权事实。固定收方、支付腿或多腿交付各自绑定证据；支付路径字段仅用于对价。接口未支持的负债类型、跨腿绑定或 trigger 回执，保留原始腿及证据于 `notes`，不要发明可被消费者忽略的事实字段。不以 API 的默认真值替代证据。必需的源码、实例绑定、语义回执或表示能力有缺口时，写 `extraction_status: "incomplete"` 和具体缺口；其他已证事实照录。

输出仅一个模型 JSON。用随包的独立结构检查器（`uv run --offline --no-project python -B validate_model.py INPUT_DIR MODEL_JSON`）核对帧栈、地址与资产类型、条件、逐项来源、作用域和交叉引用。根据路径编号和字段位置修正后再次运行，只交付通过结构检查的模型。
