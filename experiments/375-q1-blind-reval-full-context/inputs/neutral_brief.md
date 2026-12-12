# 单部署场景的路径建模简报

从 `task.md` 读取入口、分支范围与输出文件名。`src/` 是生产源码，`build.json` 按编译组登记版本、设置及每份源码按 import 出现顺序排列的依赖路径，`state.json` 登记场景。可用 `compile_input.py GROUP` 生成标准编译输入。`field_contract.json` 给出本次声明式接口的逐字段契约。只读所给材料。用中性的路径标识，一条路径对应一次可提交执行。依据互斥的源码分支分别建模，不把另一条路径的守卫或效果带进本路径。

## 执行路径

顶层输出 `{"cases":[...]}`。每个对象包含中性唯一的 `case_id`、入口主体 `caller`、`users`、`contracts`、`execution_context`、`path_constraints`、`facts` 与 `extraction_status`。匿名化保留地址相等与可别名关系，不把每个可变地址参数登记成互异的已部署合约。位置均为包内相对路径和行号。

- 在 `execution_context.frames` 按实际执行顺序记录 `id,kind,target,source_ref`。首帧为 `ENTRY`。子帧的 `parent` 指向仍活跃的父帧，`args` 在父帧解释。普通 `CALL` 令子帧 sender 为父帧 this，代码与存储属于目标；`DELEGATECALL` 只切换代码，保留父帧 sender、this 与存储。内部调用与 modifier 在当前帧展开。代理转发的业务身份须另有封装、解包和信任关系证据。
- `execution_context.deployment` 下的 `addresses/flags/lists` 描述读取点适用的 σ，各项附 `source_ref`。地址为已登记地址或 `null`；布尔与成员读数为真、假或 `null`。开放名单缺项保持未知，仅有完整枚举证据时设 `closed:true`。不同部署、阶段或路径中途被改写的槽分别核对。
- `execution_context.origins.facts/constraints` 与事实、全局条件分别等长同序；每项填写帧和源码位置。局部引用以 `@sender/@this/@形参` 表示，部署读取以 `$实例.字段` 表示。凭据的 origin 绑定目标资金边 `帧ID.边ID`；签名与承诺另标验证或存储域 `domain`。同名局部变量、不同帧的消费须分别绑定。
- Φ 收入成功提交所必经的条件，保留析取、否定和 revert 语义。若选定一支，例如“本次有正额退款”，把**选择该支所依赖的条件**写进 Φ，并保留相应事实的局部 guard。若意在描述两种情况，则条件只守卫对应事实，不强迫全路径成立。金额不等式在接口仅支持布尔符号时引用同一有来源的谓词；该符号不能证明其他算术关系。

## 资金流转事实

对每个实际提交的正额效果，记操作前权益人、实际出资人、实际受领人、资产及实例/存储键、数量、本地边 ID 与位置。ERC-20 绑定代币实例；ERC-721 绑定集合与单件 ID；ERC-1155 另绑定数量，批次逐项核对。外部资产划转、内部配对扣增、个人托管权益减少、销毁、铸造和原生币入金/转出分开声明。单边扣账的合约终点只是记账记号。事件、时间戳和读数本身不形成出边。

**先确定减少的是哪一方的哪项权益。** 债务人欠款减少是负债核销，保留账本含义和位置。另查谁以何种资产实际付款，债权人收到资产还是获得可提款权益；借款人可提款余额减少仍是个人资产扣减。债务人、付款人与债权人的地址只按证据合并。

**托管交割保留两腿。** 分别输出原主的 `custody_deduct` 和托管实例向实际收方的 `nft_transfer_from`、转账或受益权益增记；二者共享同一场景、存储实例、完整业务键及轮次、资产、数量和路径。记录实际中间实例、原主与最终收方的来源及同一提交的依赖。由下游配对，不能凭两个合约记号相同拼接。差额、余款、费用、权重变化与独立扣款分别取证。同额、同资产线索无法唯一配对时说明歧义。

## 授权事实

资金流与授权独立取证，按具体效果记录持有人、决定者、资产、操作、字段及作用域。把外部入口 U、当前帧 sender、实际 spender/operator 区分开。

| 依据 | 需要的源码事实 |
|---|---|
| R0 / A1 | 本人处分自己的出边保留身份等式。个人委托须绑定权利人、获准人、对象或数量、成功路径强制的检查及本次消费，区别无限额度足额放行与未检查。NFT 单件批准及全量操作员保留各自范围。spender/operator 为合约 S 的批准只说明 S 可以操作，严禁将其登记为授给 U 的个人 A1。外部 permit 调用单列。 |
| A2 链下签单 | 记录本地实际执行且制约提交的验签、非零身份、验证域、持有人、摘要真实绑定的字段和该次消费的有效性条件。绑定调用者、固定收方或对价分别填条款。对价须核对谁获准动用付款、币种、数量、收款人及支付腿。 |
| A3 链上承诺 | 分开取证建立者的授权、适用业务键/轮次、当前生效状态、绑定的收方或对价、取消与消费条件。按存储域和具体出边绑定。区分“读到地址”与“持有人曾授予此项条款”。适用写端证明作为有来源、有范围的前提登记。 |

**公开触发的单一命题。** 对记录 K、条件 G 和效果 E，权利人先前接受的安排，是否允许任意提交者在 G 成立后启动 E？用建仓、竞价履约、赎回/撤销和仍保留的权益裁决；列出支持或反驳该命题的读写位置。持有人可以延后自愿领取并继续保有权重，与到期已归属对手方的交付，可能具有相同的收款地址和时间守卫。函数公开或检查了时间，均不能单独肯定该命题。逐项核对最终受领、数量及附带的其他权益变化。语义先行模式只采用该命题对应的有效回执；否定终止该解释，未知保留缺口。

本版支持 `custody_receipts`，单件 ERC-721 出库使用路径级映射：分别以承诺的证据 ID、扣减边 ID、实际交付边 ID 为键（跨帧用完整 ID），值含 `role, source_ref, occurrence`。三个角色依次为 `public_trigger`、`erc721_custody_debit`、`erc721_delivery`。每个位置对回自身事实；同一个 `occurrence` 表示有证据指向同一笔交割，不能凭名称复用。按真实执行顺序保留扣减、交付、可能竞争的同件流转及各自的 guard。给出事实，供下游在扣减可提交的每个分支核验唯一交付。该回执支持单件转出。池内记账和多件操作分别记录其真实效果及表示边界。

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

事实示例字段：`allowance_spend(owner,spender,asset,amount,enforced,consumed)`、`nft_approval(owner,operator,collection,token_id/is_for_all)`、`signature(signer,signed_assets,...)`、`onchain_commitment(creator,creator_authentic,active_checked,committed_assets,...)`。金额和 ID 在跨帧后仍使用对应操作数的符号。条件可用 `eq/neq(lhs,rhs)`、`flag(name,expected)`、`member(list,key)`、`and/or(clauses)`、`not(clause)`。仅有与本次价格条款对应的付款路径才能写入凭据 origin 的 `counter_edge_paths`。

按随包字段契约选用 `transfer_from`、`custody_deduct`、`nft_transfer_from`、`balance_credit` 等资金事实和 `allowance_spend`、`nft_approval`、`signature`、`onchain_commitment` 等授权事实。固定收方、支付腿或多腿交付各自绑定证据；支付路径字段仅用于对价。接口未支持的负债类型、跨腿绑定或 trigger 回执，保留原始腿及证据于 `notes`，不要发明可被消费者忽略的事实字段。不以 API 的默认真值替代证据。必需的源码、实例绑定、语义回执或表示能力有缺口时，写 `extraction_status: "incomplete"` 和具体缺口；其他已证事实照录。

输出仅一个模型 JSON。用随包的独立结构检查器（`uv run --offline --no-project python -B validate_model.py INPUT_DIR MODEL_JSON`）检查路径身份、帧栈、逐项来源与文件范围，再用给定版本的字段契约做字段与引用类型校验。只读检查不运行求解，不对样本计分。

## 本次接口口径

D 描述外层决定者 U 在一条可提交路径上触发的实际处分。B 逐笔核对本人身份、该次消费的个人委托或有范围的签单及承诺。固定受领人和按对价交割分别检查。合约间信任只约束可提交路径，个人委托不随换帧扩散。共享 Φ 只合取选定路径每次成功均成立的条件，其他条件放在具体效果的 guard。

资产表达式为 ETH、ERC20(实例)、LEDGER(存储实例, 键)、NFT(集合实例, 单件ID)；整集合批准可用 NFT_ALL(集合实例)。使用已登记实例和无空格标识符。逐项填明实际的资产与金额符号，对单件托管扣减使用字符串 `"1"`。订单、数量和写端承诺要有源码依据。逻辑可有多个互斥交付分支，每个可提交扣减都须对应同次且唯一的单件交割。凭据本身用 evidence_id，资金与个人委托用 edge_id，两者在事实内均填局部名。在 origins 与 custody_receipts 里使用 帧名.局部名。事实来源用 `src/U001.sol:12` 这样的包内位置，部署读取引用 `state.json#/键/子键`。作用域内数字比较用来自源码的谓词名；正额和零额分支分别核对。

负债增加记录债务人承担的新义务；纯减债保留核销事实与来源，另查实际付款人损失、抵押品流出及债权人收到的对价。无对价减债时核对债权人减少的应收权益。未支持的效果写入 notes，并注明对应事实缺口。读到记录与可由任意人现在触发是两个独立命题，后者需要写端授权和当前阶段共同支持。

在隔离环境内分别运行下列检查，其中 MODEL 是 task.md 指定的输出文件。
```sh
uv run --offline --no-project python -B /input/validate_model.py /input "$MODEL"
uv run --offline --no-project python -B /input/field_check.py /input "$MODEL"
```
