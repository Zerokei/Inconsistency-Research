# Scanner 1.0.0 形式化定义、设计原则与授权规则总表

<a id="scanner-授权规则总表"></a>

本文件是 Scanner 1.0.0 的唯一权威规范。当前包版本为 `1.0.0.dev28`。活动基准由 `datasets/cohorts/current.json` 指向 `datasets/cohorts/overgrant-r412-v5.json`（`registry_version 412`，`cohort_revision 5`），共 106 个正式独立根因。[包版本](pyproject.toml) · [活动清单入口](../datasets/cohorts/current.json) · [正式基准](../datasets/cohorts/overgrant-r412-v5.json)

Scanner 检查可提交路径上调用者能作出、却没有任何有效主责依据覆盖的权益决定。[权限过授定义](#权限过授定义) · [显式排除边界](#显式排除边界)

| 阅读顺序 | 本节回答的问题 |
|---|---|
| [一、问题形式化定义与目标范围](#一问题形式化定义与目标范围) | 什么决定涉及权益，谁有资格授权，哪些根因属于 1.0.0？ |
| [二、系统四阶段流程与研发设计原则](#二系统四阶段流程与研发设计原则) | 证据来自哪里，如何区分语义缺口、未覆盖决定和已确认根因？ |
| [三、图本体、角色与四层固定覆盖规则](#三图本体角色与四层固定覆盖规则) | 哪些关系可以推出授权，如何逐路径判定覆盖？ |
| [四、逐环节实现规则总表](#四逐环节实现规则总表) | dev28 各入口支持哪些决定、依据和启用模式，验证到了哪里？ |

| 本页的标记 | 应如何理解 |
|---|---|
| **默认** | 正常扫描使用这项规则。表中列的是已接入的证据形态，单项仍可能误判或漏判。 |
| **纯静态** | 显式使用 `--static-only` 可检查编译证据、已知语义及其形成的图。未能解释的账户写入另记为抽取缺口。 |
| **可选** | 需显式选择相应 Detector 或模式。验证范围随具体条目标明。 |
| **设计口径** | 我们用来判断结果对错的原则。凡是已知只能识别一部分的，下表列出已支持的情形和缺口。 |

## 一、问题形式化定义与目标范围

固定一次协议审计场景 $\mathcal S$，其中给定生产组件、部署绑定及其可达前态 $\mathrm{Reach}(\mathcal S)$。在前态 $s$ 下，$u$ 是调用者，$p$ 是一次完整提交路径，$e=(r,x,k,v)$ 表示对资源 $r$ 执行操作 $x$、在坐标 $k$ 上采用值 $v$。$\pi(r)$ 是对此项权益负主责的个体 $h$ 或协议治理主体 $G_S$。

### 哪些决定进入实现集合

$e\in\mathcal C_{\mathrm{impl}}(s,p,u)$ 要求以下三项同时成立。

$$
\mathrm{RightsBearing}(r,x)\ \land\ \mathrm{Discretion}(u,k,s,p)\ \land\ \mathrm{Commits}(e,s,p)
$$

1. **权益承载性。** $x$ 对有明确主责根的 $r$ 造成持久或外部可见的实质权益变化。局部缓存、统计计数、无处分效力的账本镜像均不满足此项。
2. **调用者裁量性。** 对值选择，固定前态与调用者，必须存在两组能提交的输入，使同一坐标上的 $v_1\ne v_2$。dev28 在受托外呼的指令和目标上使用 `choice_may_vary` 构造双输入约束，其他决定按相应抽取器恢复影响证据。对 `trigger`，即使操作数固定，调用者仍可通过触发跃迁实质收缩或切换权利边界。依既定公式自动结算给固定受益人、业务附带的内部记账，自身不足以产生受保护触发。[影响取证](scanner/authorization/extract.py) · [双输入约束](scanner/authorization/graph.py)
3. **有效提交性。** 路径从可达前态出发，效果能随整笔执行提交。后续必经的 `revert` 会撤销此前写入。一次性锁 `require(!initialized)` 约束左侧的前态与路径可行性。已初始化且锁不可复位时，再次初始化没有提交路径。缺锁或锁可复位时，若其余条件允许提交，该决定仍进入左侧集合。锁限制次数，首位配置者的身份或原子创建资格须另取右侧依据。

| 动作面 | 决定坐标 $k$ |
|---|---|
| 价值与权益流向 | `source` 来源账户，`recipient` 受益或交付对象 |
| 授权、代理与信任外呼 | `operator` 获准主体，`target` 调用目标，`instruction` 指令，`verifier` 证明来源 |
| 控制面配置与阶段跃迁 | `resource` 资源或配置选择，`trigger` 受保护的执行或状态切换 |

### 什么依据授权这一决定

$\mathcal A_{\mathrm{auth}}(s,p,u)$ 收录至少有一项合法主责依据覆盖的决定，即 $\mathrm{Permit}_{1.0}(e,u,s,p)\iff\bigvee_{B\in\mathrm{Bases}(e)}\mathrm{Covers}(B,e,u,s,p)$。按权限取得方式与约束内容，可区分四类依据。

| 依据从何而来 | 主体轴 · 谁有裁量权（`chooser`） | 客体与对价轴 · 凭何执行、能执行哪件事（`object / FLOW`） |
|---|---|---|
| 即时自主 | **① 直接主权。** $u=\pi(r)$，例如持有人处分自己的余额，或已通过写闭包证明的 owner 处分 S 域资源。 | **③ 定性原子对价。** 同一提交路径消耗归属出资人或获准动用的本金、旧份额。每笔扣减须绑定约定的币种或份额、实际收款方、本次响应及获准指定的受益人。 |
| 主责根事前授出 | **② 受限委托。** 持有人或协议事先授出在指定范围内选择的资格，例如 `allowance`、维护有效的角色表或指定 operator。 | **④ 内容与现态绑定的公开转递。** 主责根预先确定具体内容与可执行现态，例如已批准且仍可执行的提案，或按有效记录支付给固定受益人。任何人可提交该项既定操作。 |

链下签名的位置由签入的条款决定。指定 spender 并授予裁量归入②，锁定具体指令、允许任意人转交归入④。③与①或②可以组合：先证明出资人有权动用被扣本金，再证明这笔对价允许指定本次受益人。表中 `FLOW` 描述依据的事实来源。图的 `axis` 仅有 `chooser` 与 `object`，例如付款事实也可推出付款人作为获准 chooser。

### 权限过授定义

**权限过授（Authorization Overgrant）**指在一条可达且能成功提交的路径上，调用者能处分或修改他人或协议的资产、权益或控制权限，但没有任何来自相应权利人或协议治理主体的有效依据覆盖这项决定。凭据可能缺失、失效、未被执行，也可能绑定了错误的主体、操作、资源、收方或消费事件。若主责安排允许以付款触发交付，只核对约定付款是否在同一笔操作中实际履行。价值换算和算术等价性证明在范围外。抽取材料不足时记录证据缺口，不能据此确认过授。$\mathcal A$ 表示场景中考虑的调用主体。

$$
\exists\,s\in\mathrm{Reach}(\mathcal S),\ p\in\mathrm{CommitPaths}(s,u),\ u\in\mathcal A:\quad
\mathcal C_{\mathrm{impl}}(s,p,u)\setminus\mathcal A_{\mathrm{auth}}(s,p,u)\ne\emptyset .
$$

### 双轴分类与基准

**失效机理轴。** 固定同一个受损决定和主责义务，对可相互替代的每条候选凭据链依次检验 `Exists → Anchor → Scope → (Enforced ∧ Live)`，取满足条件的最长前缀。完整链已覆盖该决定。对已确认过授的决定，空候选计 0，按首个未满足的条件分类。

| 分类 | 首断处 | 裁定条件 |
|---|---|---|
| Class I | Exists | 没有与该义务相关的主责门禁、凭据或对价。缺锁或锁可复位使公开重设能提交时，仍须检查是否另有主责依据。 |
| Class II | Anchor | 有候选凭据，但其来源无法追到 $\pi(r)$ 对实际决定者的授权，例如由调用者自选的证明方自报资格。 |
| Class III | Scope | 来源可信，但凭据绑定的资源、复合键、操作数、角色或字段与实际决定错位。 |
| Class IV-a · Unenforced | Enforced | 来源和条款均匹配，拒绝逻辑未约束提交路径，例如忽略检查结果。 |
| Class IV-b · Inactive / Unchecked State | Live | 凭据已锚定且条款匹配，却仍允许使用已消费的 nonce、已失效的批准或未进入可执行状态的提案。 |

**客体平面轴。** `Q1–Q4` 直接对应“【他人 / 协议】×【资产 / 控制权】”的 2×2 划分：Q1 是他人的资产（个体数据面：余额、份额、NFT、应计收益），Q2 是他人的控制权（个体控制面：个人批准、自动委托/订单规则及专属钱包外呼权），Q3 是协议的资产（协议数据面：公共储备、发行和费用分配），Q4 是协议的控制权（协议控制面：角色、可信实例、DAO 提案参数、受托外呼及协议配置）。归类时采用三条硬消歧规则。

1. **按既有权利归属定域。** 可归到特定持有人的既有权益属于个体域，包括托管在合约中的个人仓位和专属钱包。尚未归属的发行、公共库存、DAO 提案与协议级授权属于协议域。地址是合约、资产由合约保管，均不能单独决定象限。
2. **按直接受保护的决定定平面。** 建立、改变、撤销或行使授权、自动委托规则、外呼与治理参数属于控制面，直接处分具体资产或应计收益属于数据面。写入名单、订单规则或价格源与执行受其约束的一笔支付分别编码。选择证明方或代理指令时按该项权限归类，后续可能发生的支付单独记录。
3. **同根因按首个独立成立的受损决定计一次。** 一条路径有多项决定时，以能独立说明登记机制的直接效果取主码，其余记录为连带效果。若先改身份根、后动用资产，根的改写可独立构成控制面过授。每个决定的候选链只在其本身的义务内比较，不能借另一项决定的最长前缀提高分类。

| r412-v5 正式独立根因 | Q1 | Q2 | Q3 | Q4 | 合计 |
|---|---:|---:|---:|---:|---:|
| Class I | 7 | 2 | 9 | 35 | 53 |
| Class II | 3 | 0 | 2 | 8 | 13 |
| Class III | 16 | 3 | 5 | 7 | 31 |
| Class IV-a | 0 | 1 | 3 | 3 | 7 |
| Class IV-b | 0 | 0 | 2 | 0 | 2 |
| **合计** | **26** | **6** | **21** | **53** | **106** |

此矩阵按 `registry_version 412`、`cohort_revision 5` 的 `included` 每个根因计一次。它描述目标范围；检测覆盖率须在相应版本和冻结输入上独立测量。[逐根因清单](../datasets/cohorts/overgrant-r412-v5.json)

修订 5 将两项个人控制面根因由 Q1 移入 Q2。Gondi `mergeTranches` 改写出借人的贷款分层、编号与 APR 条款。Spartan `depositLPForMember` 改写既有成员的奖励计时起点，代存还会刷新该池提款锁；该根因的分类依据是第三方决定成员奖励结算时点。

### 显式排除边界

- **OOS-1 · 叠加独立协议政策。** 主责授权已经成立，仅缺并列的白名单、暂停、资产启用等政策，须从其他函数推断该政策同样约束此操作。直接改写该政策的权限仍可作为控制面决定审查。
- **OOS-2 · 精细数值与线性对价。** 合法管理员写值的业务上界、同一本金跨响应拆分或重复分配、净额守恒、多签加权计数、价格公允、滑点、数值换算、精度舍入及算术等价性证明均在范围外。满足约定门槛后，超额付款本身不构成过授。源码强制的局部足额检查、资产键与同笔付款的绑定仍可作为授权依据。谁能改写价格源、重入是否使受保护效果在约定付款未履行时仍能提交，均按同一授权规则审查。
- **OOS-3 · 跨交易历史、黑盒语义及阻断/DoS。** 需要重建多笔交易的撤销史、推断黑盒外部实现或底层 EVM 行为，以及规范允许而实现拒绝的对偶差集与提现阻断/纯续锁 Griefing（花调用者自有资金拖延他人解锁时间，未处分受害者既有资产或控制权），均在范围外。已绑定的离散现态可在本路径检验。

从 r412-v2 的 123 个正式根因筛入 r412-v3（108 根因）时，上述三类分别排除 5、2、8 个；r412-v4（106 根因）进一步将 `Behodler M-13` 改归 Q4、`INIT Capital H-01` 改归 Q2，并将 2 项纯续锁提现阻断 Griefing（`Munchables H-01`、`Spartan AC-THIRD-PARTY-RELOCK-01`）移入 OOS-3。[r412-v2](../datasets/cohorts/overgrant-r412-v2.json) · [r412-v3](../datasets/cohorts/overgrant-r412-v3.json) · [r412-v4 排除记录](../datasets/cohorts/overgrant-r412-v4.json)

## 二、系统四阶段流程与研发设计原则

| 阶段 | 输入、职责与 dev28 边界 |
|---|---|
| **Stage 1 · 项目级静态取证与局部封闭语义锚定** | 以同一审计场景的生产组件、编译设置和有来源的实例信息为输入。静态层恢复读写、操作数、调用帧与成功条件，歧义用途以局部源码提交给相应 Decider。已委托命题的有效否定终止该解释，缺上下文或有效回执记抽取未完成。[语义怎样进入图](#语义怎样进入图) |
| **Stage 2 · 合约级信任根与凭据维护闭环证明** | `owner_admission` 检查具体宿主中标量身份根的初值与所有可达写入，`identity_policy` 追踪角色表的维护者及守卫对效果的支配，`instance_state` 在给定场景和阶段绑定实例、证据指纹与已知读取。对凭据变量自身的写入做跨入口闭包，是为了证明当前读取可用作授权来源。OOS-1 涉及另行推断“即使主责依据已成立，这次调用还应遵守哪项独立政策”。[身份根](scanner/authorization/owner_admission.py) · [角色维护](scanner/authorization/identity_policy.py) · [实例状态](scanner/instance_state.py) |
| **Stage 3 · 单路径匿名授权图与 Z3** | 把具体决定及独立抽取的依据投影到同一成功路径。求解器逐个决定检查 $\mathrm{SAT}(\Phi_p\land\neg\bigvee B)$，其中每一项 $B$ 均须通过下文的固定覆盖规则。五个默认图家族和显式选择的 T4 共用此规则。[统一图规则](#统一图规则) |
| **Stage 4 · 凭据失信级联归并与证据分级报告** | **设计口径。** 同一凭据失信若导致多个入口报警，应把连带入口折叠到根因报警下，同时保留各决定、证据位置与证据完备性。**实际支持。** dev28 已在 Stage 2 为 owner 证明拒发输出 `owner_rejections`。报告可区分逐决定风险、终审结果与抽取缺口。自动识别同根因并级联折叠仍待报告层实现。拒发本身仅说明这项证明未闭合。[管线输出](scanner/authorization/pipeline.py) |

### 检测目标与报警门槛

先确定实际受保护的效果，再从入口追到 U 影响的那个决定位。仅发现对地址索引的写入还不足以建立 D。独立抽取所有权、委托、付款、身份守卫等事实，再据此建立 B。推导 B 要能说明授权来自谁、及于什么资源和操作、约束哪个选择。caller 提供一个地址让该地址自报有权，仍缺少可信授权来源。

```text
报警(D) ⇔ 存在可行的成功路径及取值，使 D 生效，且没有任何 B 覆盖 D。
覆盖要求同一受保护决定位、相符的操作及资源范围、所约束角色或值匹配，且 B 的条件成立。
```

同一依据的必要条件取 AND，例如授权记录有效、涵盖该 NFT、操作员等于当前 caller。可替代的依据取 OR，例如本人、单件批准、持有人授予的全系列批准。每条能成功执行该 D 的分支都须有依据。一项授权事实可以支持多个 D，逐一导出相应的 B。已撤销的批准或其他分支上的守卫不能参与推导。对象之间的关联只证明其标注的关系，不能沿任意路径传递授权。

### 从误报中选择可复用的语义

- **以代码事实建立合法基线。** 禁止用字符串、函数名、修饰器名或项目名启发式白名单过滤。编译器确认的语言内建、声明关系、执行条件及真实数据流可以作为语义证据。同一操作在单开、合开 Detector 时共用一份源码事实。
- 静态层恢复地址、对象键、操作数、调用帧与成功路径。业务含义有歧义时，Decider 用案例无关的局部问题及必要的定义、使用片段裁决。对已委托命题，有效否定终止该解释，缺少有效回执记为抽取未完成。
- 分别取证 caller 对具体决定的影响和授权来源。求解器只读去除项目名、源码及 Pattern 标签的匿名图。未知实例、缺失回执、未生成 D 分别记录完成状态。风险位只评价实际生成的 D。
- 修复 FN 或 FP 前，先说明谁能作出哪项决定 D、动用谁的哪项权益、应由哪项主责依据 B 覆盖，以及证据缺在语义、维护、抽取还是求解层。修改对应层并同步本总表。用不同写法的真实正例、真实合法操作、同形而授权结论相反的语义反例双向验收，并回归既有 TP。冻结规则后，另用实现血缘隔离的留出项目验证泛化。
- 调整目标范围时，给出在允许输入下不可区分而授权结论不同的情形，或明确结论依赖哪项范围外信息。GT 只用于事后评分。项目名、变量名和报警数量均不能单独决定是否建边。

## 三、图本体、角色与四层固定覆盖规则

[角色与受保护决定](#角色与受保护决定) · [节点](#节点) · [有向边集合](#有向边集合) · [统一图规则](#统一图规则) · [Solidity 映射附录](AUTHORIZATION-GRAPH.md#solidity-语义如何映射到图)

## 角色与受保护决定

| 角色来源 | 记号 | 在一次调用里的含义 |
|---|---|---|
| 入口调用者 | U | 能提交这次调用，可能决定参数、调用目标或是否触发操作。代交签名时，U 可以和签名人不同。 |
| 当前执行合约 | S | 持有或管理本次操作涉及的资产、账本或权限。跨合约时要重新绑定当前合约和直接 caller。 |
| 传入的地址 | Aᵢ | 其值可能由 U 选择。该地址可以是持有人、收款人、spender 或外部实例；传入一个地址本身没有授权含义。 |
| 协议指定的地址 | R | 可来自不可变配置、受维护的角色表、工厂登记或有来源的部署绑定。须检验 U 是否也能改写这个来源。 |

**资金来源、收款人、签名人、代理提交者都是操作中的职责。** 同一地址可以兼任多项职责。下文用 P 表示实际出资方、Rₚ 表示本次操作约定的收款方、T 表示受益人。Rₚ 可以是 S，也可以是本次出资实际应到达的另一组件。进入下游合约时，直接 caller 可能已是上游合约；原始 U、当前帧的 caller 和 `tx.origin` 分别追踪。

付款、收方、出资与本次增记的对应关系，各自所需的源码证据见[合约语义映射](AUTHORIZATION-GRAPH.md#solidity-语义如何映射到图)。

**默认 · 生成受保护决定 D 的门槛。** 先确定一个实际效果，再指出 U 影响它的具体方式。可以是实参选择来源账户、目标或收款人，可以是 U 自身的身份决定受益对象，也可以是 U 能触发一次受保护的发行、消费或跨组件操作。跨效果推导还要给出连在一起的调用和读写位置。若无法说明这种影响，该候选不进入图求解。单次操作可生成多个 D，例如代扣中的付款来源、实际 spender 和收款人。[决定生成与源码见证](../experiments/358-decision-influence/REPORT.md)

## 节点

| 类型 | 表示什么 | 怎样认定是同一个点 |
|---|---|---|
| 地址 A | 一个地址身份。入口 caller U、当前执行合约 S、地址实参、协议指定地址是地址的来源。同一地址可以同时是持有人、付款人或收款人。 | 在同一部署场景和路径上有证据表明地址相等。跨调用保留原始 U，并按调用语义重新绑定当前帧的 caller 和 S。 |
| 对象 O | 可被持有、授权或操作的资源，可核验的授权记录，以及一次具体操作。例子分别是 NFT 或账户仓位、permit 或链上额度、本次转账或发行。 | 资源按所属实例、资源种类和业务键标识。NFT 是“集合实例＋tokenId”，仓位可以是“账本实例＋币种＋账户”。签名指令按验证域和实际签入的消息标识。操作按入口中的调用帧和该次效果标识。 |

仅当一个值被用来指认资源、凭据或操作时，才将它建成对象。相同整数在两个 NFT 合约中可以指向不同对象。签名字节用来验证谁签发了哪份指令，传入签名的人和签发人分别绑定。金额、时间戳、数组下标和布尔条件通常只提供操作数或路径条件。

## 有向边集合

`A` 的 `kind` 为 `address`，只有一个地址项。`O` 的 `kind` 为 `resource`、`grant`、`instruction` 或 `operation`，各有非空对象键。固定以下七种边。前五种记录操作和授权来源的事实，后两种是用于求解的决定边 D 与授权依据边 B。表中的 x 表示一次操作，g 表示一份授权，r 表示一项资源，三者都是对象节点。

| 边 | 方向 | 成立条件和含义 |
|---|---|---|
| `FLOW` 流转 | A → A | 在指定操作中，某项资产或账内权益从来源地址流向接收地址。标明操作 x、资源 r 以及资产或权益。只有一侧效果的增记、扣减、发行或销毁用操作及其参与方表达。 |
| `HOLDS` 持有 | A → O | 在指定状态下，地址持有资源或管理权限。例如转移前后，分别由旧 owner 和新 owner 持有同一 NFT。以操作前的持有关系判断谁能授权本次转移。 |
| `ISSUES` 签发或授予 | A → O | 地址通过已验证的签名，或通过可归属到该地址的链上授权写入，建立了 g。使用 g 时还须核对签发人对相应资源的处分权及 g 当前是否有效。 |
| `PARTY` 指定角色 | O → A | 对象中的一个地址字段。角色枚举为来源、收方、操作员、调用目标、证明方。授权对象上的字段表示条款，操作对象上的字段表示实际采用的地址。两者可独立核对。 |
| `BIND` 对象关联 | O → O | 关系枚举为**作用于**（操作或授权 → 资源或指令）、**属于**（组成效果 → 整体操作、成员 → 集合）、**对价用于**（实际付款或权益消费 → 对应增记或兑付）。每条关系都需要对象键、调用或数据流证据。 |
| `DECIDES` 决定 D | A → O | 选择者能影响 x 的一个受保护决定位。记录该位、实际所选值、作用范围及影响来源。例如 U 选择转账的来源账户。 |
| `ALLOWS` 依据 B | A → O | 在所列条件下，已有依据允许该选择者作出 x 的这一项决定。记录相同决定位和作用范围、约束的是选择者还是所选值，以及推出此边的事实。任何人可代交固定指令时，B 可以约束所选值，提交者无需等于签发人。 |

决定位取**是否触发、来源、收方、操作员、目标、证明方、资源、指令**。一次操作可以有多条 D。例如“从谁扣”和“记给谁”分别检查。D、B 都从作选择的地址指向本次操作，签发人和资源持有人由事实边记录。边的属性描述角色、资源、操作、前后状态和守卫，源码位置另存供复核。图中不设金额权重。五类事实边的 `when` 记录生效条件。`FLOW.unit` 可取 `asset` 或 `claim`，`HOLDS.state` 可取 `before` 或 `after`，`PARTY.role` 可取 `source / recipient / operator / target / verifier`，`BIND.relation` 可取 `scope / part / consideration`。`DECIDES.value` 保存实际值，`ALLOWS.axis / bound / support` 保存受约束轴、候选值及引用的在先事实边。[字段与端点定义](scanner/authorization/relations.py)

## 统一图规则

**caller 可指定第三方账户时，保留对该选择的检查。** 已确认存在权益增记，且账户来自 U 的实参，就要查谁授权 U 选择它。本人身份、已获委托或实际出资人的选择权都可能形成 B。若当前图中缺少覆盖该选择的 B，就把它报给后续风险分析。Backd 的 `userCheckpoint(user)` 在 L95 生成这项 D，当前保留一条报警。[逐入口验证](../experiments/366-scoped-transfer-checks/REPORT.md)

**默认 · 适用 C1、C2、E1、E2、E3；可选 T4 共用此规则。** D 从选择者指向本次操作，标明决定位、效果字段、资源、作用域和所选值。B 指向同一次操作，列出适用决定位和字段、所约束的选择者或对象、应匹配的值，以及支持这项授权的事实边。

```text
在同一条成功路径 p 上，B 覆盖 D，当且仅当下列条件同时成立
  ① 选择者、操作、决定位、效果字段和资源对象相同
  ② 两者的资源范围长度相同，资产、账户、记录键等逐项相等
  ③ B 约束选择者时，D 的选择者等于获准角色
     B 约束对象时，D 的对象等于获准对象
  ④ B 引用的事实能按持有、委托、指定、付款或消费关系推出获准值，且这些事实的守卫在 p 上全部成立

报警(D) ⇔ 存在一种满足路径约束的取值，使 D 发生且无一项 B 覆盖 D
```

各项 B 是同一义务的可选依据，例如持有人本人或获其批准的操作员均可转账。各项独立义务逐个判断，例如签名只固定 spender 时，另外指定的收款人仍需依据。对同一签名对象和资源，签发者、指令来源和操作前持有人的地址等式参与路径求解。若存在三者不相等且没有其他依据的可行取值，相应 D 仍报警。一条分支有授权，另一条可行分支缺授权，后者就足以报警。单靠两个地址在图上连通、具有相同接口或同处一个函数，均不能建立上述覆盖关系。[图定义与配对示例](../experiments/323-decision-coverage-graph/REPORT.md) · [求解规则](scanner/authorization/rule.py)

**依据由谁建立也要检查。** 如果 U 可以自行指定证明人、改写角色，或给自己登记资格，就要继续查这项选择是否有独立依据。抽取器从角色维护、实例和登记的源码恢复事实。求解器沿 B 引用的事实检查授权对象、角色及生效条件。抽取器若认错业务角色，仍可能给出错误的事实，遗漏有效来源仍会产生误报。

报告中的图判断只有有风险、无风险两种。若没有生成 D、成功路径不可行、或可行路径上的 D 已被覆盖，三者都可能表现为零报警。缺源码、回执缺失、实例未绑定和提取达上限另记在完成状态里。一次零报警不能证明该函数没有其他受保护决定。

### 四层固定覆盖规则

记 D 为 `DECIDES`，B 为 `ALLOWS`。只有 B 的 `support` 显式引用的在先事实边能作证。层 1–3 为每个候选结论 $j$ 构造 $\mathrm{Covers}_j(B,D)$，层 4 作逐决定反证。[封闭推理](scanner/authorization/relations.py#L126-L176) · [等式与 Z3 查询](scanner/authorization/rule.py#L79-L98)

1. **离散坐标硬对齐。** 操作节点 `dst`、资源节点 `resource`、决定位 `slot`、效果字段 `field` 必须逐一相同，`scope` 两端长度必须相同。主体地址和作用域各项的值可在当前路径上相等，留到层 3 判断。
2. **从引用事实推出 `(permitted, joins)`。** `permitted` 是可填入受约束轴的值，`joins` 是推导所需的额外等式。仅允许下表五种推导。遇到含 `PARTY` 的指令对象时，函数只走签名指令分支。
3. **轴闭合与守卫合取。** `scope` 同位置各项相等，D、B 的源地址相等。`chooser` 轴要求 D 的选择者等于 `bound`，`object` 轴要求 D 的实际值等于 `bound`。再要求 `bound = permitted`、`joins` 全部成立，以及 B 引用的所有事实的 `when` 均为真。
4. **Z3 否定判定。** 先检查路径约束 $\Phi_p$ 的可行性，再逐 D 检查 $\mathrm{SAT}(\Phi_p\land\neg\bigvee_{B,j}\mathrm{Covers}_j(B,D))$。可满足时该路径上的 D 报风险。空析取为假，此时只要路径可行就报风险。路径不可行时无风险见证。

| 层 2 允许的推导 | 推出的值与约束 |
|---|---|
| 签名指令链 | 同一指令须作用于本资源，并有 `ISSUES`、来源 `PARTY`、相应角色 `PARTY` 和本资源的操作前 `HOLDS`。推出所需角色地址，并要求签发者同时等于来源和原持有人。`chooser` 取 `operator`，`object` 取 B 的 `field`。 |
| 事前持有 | `HOLDS(before)` 指向本资源、经 `scope` 指向本资源的资源，或本次对价操作的 `scope` 资源时，推出持有人地址。 |
| 链上授予 | 授权对象 `grant` 以 `scope` 绑定本资源，其 `PARTY` 字段与所需角色相符时，推出该字段地址。凭据的维护来源及有效条件由前端取证。 |
| 原子对价流 | 仅适用于 `chooser`。付款操作须以 `consideration` 绑定本操作并以 `scope` 绑定流资源，登记收方等于实际流收方。权益消费则须为 `claim` 流，操作是本操作或本操作由 `part` 指向的整体，资源相同或本资源由 `part` 指向流资源；登记来源等于流来源。两者均推出 `FLOW.src`。 |
| 对象轴资源选择 | 仅适用于 `axis=object` 且 `field=resource`。同一 `grant` 已作用于本资源，另以 `scope` 绑定不同的单键资源时，推出后者的唯一键。 |

**与 Class 的对应。** Class I 的决定无相关候选链。Class II 的候选来源不能形成可信的层 2 前提，须回查 Stage 2。Class III 的对象、字段或键在层 1 或层 3 失配，也可能无法在层 2 拼成同一指令。Class IV 的匹配链仍缺提交所强制的守卫或当前有效性，须核对前端取证和层 3 的守卫。层 4 对各类未覆盖情形使用同一判定。分类所需的首断证据来自源码与取证记录，单个 SAT 位无法区分四类。

### 跨合约正向执行流建模

**设计口径。** 同一外部入口执行流只有一个最外层决定者 U。对每个可提交的效果，用[统一图规则](#统一图规则)核对 U 的具体决定 D 与主责依据 B。守卫和效果可以位于不同合约。构图与判定分四步。

1. **固定源码和部署场景 σ。** 为同一部署阶段记录实例地址、代码与存储归属，以及每项读数的来源。地址指向按实例解析。布尔字段或名单查询按「实例、字段、键」记录真、假或未知。只有来源明确声明某一名单在该阶段完整时，才能把未列成员判为假；零散的成员记录只证明所列键。σ 描述路径起点，后续读取须考虑路径上已发生的写入。若源码已证实该分支发生资产效果，仅端点的具体地址未知（`null`），按存储实例、槽键及读取时的状态版本为该地址建立符号端点，照常保留资产边与来源。同一存储单元同一版本的读数复用符号；不同来源允许别名，等异关系由路径证据约束。
2. **按调用帧绑定身份和数据。** 从各可达外部入口分别展开，保留 U。同笔交易的所有帧共享交易来源符号 `Origin`（`tx.origin`）。仅按当前路径的源码证据约束它与 U、当前帧直接 caller 的等异关系；进入入口或换帧本身均不能推出 `Origin == U`。普通 `CALL` 的子帧使用目标实例的代码与存储，`this` 为目标实例，`msg.sender` 为父帧的 `this`。逐项绑定父帧实参与子帧形参，返回值绑定到实际使用处。`DELEGATECALL` 则取目标代码，沿用父帧的 `this`、存储和 `msg.sender`。每次调用使用独立的帧前缀标识局部符号与边 ID，即使同一函数在路径上出现两次也可区分。共享实例或账本单元按实际绑定保持同一身份。
3. **组合成功路径约束 Φ。** 将帧绑定、已知部署事实和这条提交路径必经的成功条件合取。守卫中的析取保留各分支；只控制某一条边或盾的条件留在对应 guard 内。下游的 caller 身份或名单检查可以排除路径。对协议操作，受维护的身份在相应职责内可支持 B；对个人资产，仍须核对权利人是否允许 U 作出这次决定。
4. **逐效果检查整条执行流。** 对每个 D，求是否存在满足 Φ、使 D 生效且所有候选 B 都未覆盖 D 的取值。存在可行见证即判该路径 `SUSPICIOUS`。在取证完整时，可行路径的每项 D 都被覆盖则判 `SAFE`；Φ 本身无解记 `PATH_INFEASIBLE`。未决实例、守卫或效果若影响结论，保留相应条件和取证缺口。若相关资产效果本身缺证或当前图无法表达它，记录抽取未完成及缺口；此时即使资金图为空，也不能据此判定入口安全。入口的安全结论须覆盖其所有可提交路径。

合图时，资产标识须指向具体代币实例或存储所属实例及账本键，NFT 另绑定 tokenId。`AuthEdge` 用权利人、实际 spender/operator、资产、适用额度或对象范围绑定本次受其放行的消费事件及目标效果。消费包括足额检查放行但额度保持不变的分支。持有人给合约的额度仅支持该合约代扣。`EdgeShield` 按凭据类型绑定签名验证域或链上承诺所属实例、实际受约束条款和带帧前缀的目标边。每次使用同一凭据都须核对当时的生效条件与对应效果。[Q1 两套语义](#q1-两套语义形式化口径与自动化抽取解耦架构)

| 受保护决定 | 规则在相应路径上的推导 |
|---|---|
| **个人资产**，谁为治理押金出资 | Behodler 原版的普通用户直达路径可从另一账户扣款；该账户只给仲裁器代扣额度时，U 缺少个人授权，故为 `SUSPICIOUS`。修复版在本地封闭名单场景中排除普通 U 的直达路径。经 Limbo 提交押金时，付款人实参等于 U，本人依据 R0 覆盖该扣款决定，故此项为 `SAFE`。若上游允许 U 任意指定付款人，则即使下游认可上游身份，该决定仍须取得相应个人授权。守卫另准 DAO，须独立展开能够经 DAO 到达该效果的入口。[源码与场景映射](AUTHORIZATION-GRAPH.md#behodler-跨合约调用映射) |
| **协议自有状态**，谁可选择参数或触发生效 | S2 仅接受受托 S1 时，沿 S1 的入口追踪 U 对写入的影响。若受维护的治理角色有权选择该参数，或公开入口仅能提交协议已批准、当前可执行且参数固定的操作，其相应 D 有 B 覆盖，为 `SAFE`。若普通 U 仍能自由选择受保护的值或生效时机且无主责依据，则为 `SUSPICIOUS`。[主责依据](#什么依据授权这一决定) |

**当前实际支持。** dev28 的五个默认图家族和可选 T4 对已生成的 D/B 求解；生产前端已有局部调用帧、成功守卫、角色维护证据及带指纹的地址读取。实验 372 在给定的单帧 Q1 路径事实上实现本人 R0、个人委托 R1、逐边盾及带 guard 的覆盖检查。[生产范围](README.md) · [实例状态接口](README.md#给审计提供部分实例状态) · [372 求解器](../experiments/372-q1-minimal-auth-graph/q1_graph/solver.py)

**验证边界。** Behodler 场景的地址关系经 `scanner state` 读回；布尔值与名单闭合性记录于本地场景说明。[实验 374 的接口试测](../experiments/374-q1-cross-contract-paths/README.md)支持显式给定的 ENTRY、CALL、DELEGATECALL 调用帧、带来源的三值读数及闭合名单，并将其编译到 372 的路径约束和边守卫；验证范围为手工声明的路径、Q1 逐边作用域、前端读回与既有套件回归。从 Solidity 自动发现并绑定跨帧路径、生产接入以及通用协议状态判定仍待端到端验证。上表的案例推导与独立上下文建模结果分别记录。[地址事实](../datasets/test_cases/behodler-h1/description/assets/audit-fixtures/flash-gov-fixed-r1.json) · [场景说明](../datasets/test_cases/behodler-h1/description/assets/audit-fixtures/flash-gov-fixed-setup-r1.json)

## 四、逐环节实现规则总表

[授权依据](#授权依据总表) · [业务操作证书与受托角色](#业务操作证书与受托角色) · [控制面声明](#控制面声明的局部语义) · [十一个 Detector](#十一个-detector-的检查范围) · [现行代码 D 与 B 类型清单](#现行代码实现的-d-与-b-完整类型清单) · [语义怎样进入图](#语义怎样进入图) · [Q1 两套语义与抽取解耦](#q1-两套语义形式化口径与自动化抽取解耦架构)

**实际运行范围。** 五个默认图家族及可选 T4 按入口、调用展开和成功路径构造 `authorization-operation/v1`。图内只有地址 A 和对象 O，五种事实边连同 `DECIDES`、`ALLOWS` 一起保存。一次操作的不同决定位可以在同一张图上分别求解。读报告时，从入口的 `decisions[].graph` 和 `edge` 找到路径及 D，再沿 B 的 `support` 核对事实边。路径的 `sources[边号]` 用 `role: effect` 记录操作位置，用 `role: evidence` 记录抽取器取得的守卫、扣账或授权写入位置。复核某项 B 时，先匹配同一操作、资源和决定位，再查看该 B 及其 `support` 的取证位置。[方向与属性定义](scanner/authorization/relations.py) · [图求解入口](scanner/authorization/rule.py)

## 授权依据总表

下表按“为什么有权作这次选择”归并。每行的结论都限定于相应决定、资源和成功路径。

| 依据 | 成立条件与能覆盖的决定 | 当前系统状态 |
|---|---|---|
| **本人处分** | 操作实际动用 U 自己的账户、份额或付款账户，U 可决定是否使用；自己付款时也可指示其去向。若资金属于第三方，必须另找该方的依据。 | **默认**。有本人余额、付款来源、行权条件和结算账户的匹配。多重索引中需要定位实际账户键。 |
| **协议角色或管理员** | 成功执行要求 caller 具有由协议有效维护的角色，且该角色有权支配此项资源。**设计口径**：对确由 S 支配的操作，已验证的 owner 可决定是否执行及其参数，包括发行对象；另一主体独立拥有的资产或签名权限仍须另验。 | **默认**。编译器可把入口前置的 Solidity 身份比较或 Yul 固定槽比较，经 modifier 和内部调用连到受支配操作。本地 owner 证明核对具体宿主、成功路径上的拒绝方向、原始身份根的初始化与全部可达写入。仅当决定的 `authority_domain.principal == S` 时发放 B。证书包含入口、守卫、身份声明或固定槽及初始化方式，拒发依据见下文。对于指定身份与受维护角色，静态层核验角色来源、操作前的必经检查和原资源主体。受托角色候选把非 S 主体及维护凭据一起送交操作级判断。单独的地址比较、成员检查、经助手或 modifier 展开的检查均可成为候选。Decider 针对这一次操作和决定位判断该身份是否有操作权限。肯定回执生成 B，优惠或缺少证据时保留 D 待求解。具备独立证明的 owner 仍按 owner 规则处理。角色 selector 可由编译器内建 `keccak256` 对字符串字面量的原始字节折叠。宿主所有可达写入共同证明 bool 初始化锁只会置真，并在任命前完成上锁时，可将该次任命作为维护来源。这项依据适用于初始化后的业务操作，首次配置者的资格仍需单独核验。直接析取和嵌套拒绝分支逐臂验证，每条成功分支都须有本地身份或名单依据。外部自报资格、开放分支或可复位初始化锁均不足以成立。 |
| **ERC20 代扣指令权** | 对 `from ≠ U` 的正额转账，成功执行若要求 `allowance[from][U]` 覆盖本次转账，就能覆盖来源扣账和 U 选择收款人。显式足额检查或受检减法都可以证明有限额度。无限额度分支须对应同一次读取。`allowed != max` 的比较本身只区分分支。 | **两种图模式，局部覆盖**。准许从先前的外部 hook 返回后重新读取额度并完成检查。旧值跨外部调用后才受检，不能充当新读数。同一提交内，余额写入前后及内部助手中的受检额度减法均可作为依据。SafeMath 须由实际减法及其足额条件证明。读取的额度版本、外部调用时点、授权人、spender 和数量均须匹配。只有额度消费路径覆盖该决定才可消警。单边销毁使用同一持有人、同量额度消费及同帧同分支的 `totalSupply` 减记，只给对应余额扣减建立委托依据。源账户扣减与收款人增记可分别引用同一次额度检查，授权边及其支持事实保留检查的字节位置。[配对验证](../experiments/366-scoped-transfer-checks/REPORT.md) |
| **NFT 所有权与批准** | 对同一项 NFT 转移，来源须绑定到该 token 的持有人。每条能放行普通 caller 的路径都要检查持有人、单项批准、持有人指定的 operator，或合约明文允许且由已验证管理员维护的操作员。 | **两种图模式，局部覆盖**。授权及两笔单位余额写入均有完整源码证据时，稍后调用的提取截断不妨碍当前转移。仅在入口调用者 U 是普通非零地址时，才可排除实际 U 等于零的分支。证明绑定到两笔余额写入，索引维护和后续发行各自判断。[配对验证](../experiments/366-scoped-transfer-checks/REPORT.md) |
| **签名、permit 与代交** | **设计口径。** 写额度、授予 spender 裁量、按固定条款代交各有独立的授权义务。Q1 的对人授权（A1）可扩展 U 对同资产的授权可达链。链下签名（A2）与链上承诺（A3）仅覆盖条款匹配的一条出边，同一持有人的其他出边逐条核验。A2 须在成功路径上强制验签、签名人非零，A3 须由持有人事前建立且当前有效。两者均须绑定实际资产与扣款人。记名签单须将签入的调用者绑定到 U。固定收款条款须将出边终点绑定到约定收款人。原子交换须锁定对价资产、价格与收款人，并在同一路径找到个人直付或个人入金后经合约同资产转付的结算。合约单独出款、跨资产中转、销毁均不得充当对价。 | **dev28 默认，局部覆盖。** 当前支持本地可核验的标准 ERC-2612 `permit` 额度写入，绑定验签域、签入字段、nonce 使用、有效期、签名人、实际被写入的 owner 及 spender。实际 owner 键可以取自恢复地址或局部别名，需有成功路径上的等式将其与签入的 owner 绑定。相同 owner 用于额度资源的持有人。动态域支持构造器经内部助手写入不可变缓存及初始链号，运行时按当前链号选择缓存或调用同一助手重算。核对域类型、链号、当前合约地址、nonce 自增、deadline 及非零恢复地址。该授权限于实际写入的额度单元。外部 permit 的调用实参可用于追踪实际 spender。**硬红线。** `allowance[b][S]`、`isApprovedForAll[b][S]` 及外部 `token.permit(b,S,…)` 只证明 S 的代扣前提，均不能推出授予入口 U 的权限或 A2 盾。U 向 b 付款也不授予 U 扣减 b 的权限。**实验 372。** 一般签名与三种逐边放行模式已在离线原型中形式化并经对抗用例核验，生产管线接入待验证。[实验 372](../experiments/372-q1-minimal-auth-graph/README.md) |
| **付款作为本次响应的依据（被动授权）** | **设计口径**：P 向正确的 Rₚ 支付本次本金或对价，响应将相应权益给 T，且有证据表明 T 由 P 指定或获准指定。于是这笔付款覆盖本次受益人选择，允许 T ≠ P。手续费只支持其对应的费用；同次调用的其他付款各自取证。 | **默认**。将本次原生币或有成功依据的 ERC20 转入连到具体入账，记录付款人与收款角色、本金来源、受益账户和写入位置。付款效果、守卫和返回表达式的引用须来自同一源码视图。低层调用解码后的 `wire` 视图单独取证，缺少该付款的引用记录时无法证明付款成功。对声明返回布尔值的转账，须在可提交的该分支证明本次调用返回真，检查可在写入前或写入后。忽略返回值、仅在返回假时入账、检查另一笔调用都无法提供本次付款依据。付款在前时支持直接传值、路径等值、可验证的份额折算、多币组合及同资产余额差。各条件与投影范围见下方业务操作证书。入账在前时须绑定 U 或 U 指定的账户、同一数量及随后 U→S 拉款的布尔成功返回。单账户账本要求支付资产取自不可变地址，双键账本核对币种键。当前可证明的重入隔离是所有可产生写入或外呼的宿主入口均先检查同一 bool 锁，入账和拉款在锁内完成，期间没有其他外部调用。单个入口声明了 modifier、未知 token 实现或可提前正常返回，均不能单独证明原子对价。现有外部收款证明和按币种区分的入金另按各自条件生效。独立收费、转付、重复入账、多种用途无法区分时保留相应决定。 |
| **同一转账的扣账与入账** | 同一账本、资产和成功分支上，从来源账户扣除并记给 T。来源人发起或已有代理授权时，可覆盖这次转记。无权扣减他人余额时，把余额记给 U 仍须报警。 | **默认，局部覆盖**。可配对直接增减、部分读旧值后写回、受批准的代扣和同账本收方写入。直接写入按调用帧、路径、账本及非账户键、数量来源与唯一对侧写入配对，并核对旧值写回。语义前端要求对侧扣账有肯定回执才能合并已确认的增记。[转记与代理分支](../experiments/351-ledger-transfer-instruction/REPORT.md) |
| **消费已有权益后兑付** | 同一账户已拥有可兑现权益，成功路径消费该权益，再从对应资源向获准对象交付。依据可以覆盖实际扣账或付款对象；时间戳、限流计数不自动产生领取权。 | **默认，局部覆盖**。识别账户额度检查与消费、同币种键兑付、用提款处反证账本用途、已绑定下游实例中的账户消费。若收款人可以另行指定，要核实指示权。[额度检查与消费](../experiments/346-account-quota-settlement/REPORT.md) |
| **收益结算与费用归属** | 本次收益来自既有仓位或已登记权益并记回同一持有人；或费用只记给协议约定的费用角色。推进已结算基准是辅助写入。若在收益入账前推进基准，可能影响原持有人的行权。 | **默认，局部覆盖**。能识别部分同账户累计和基准。费用角色需要独立来源或已有的受益人绑定。Backd 的结算基准已能排除，持仓对应的实际收益入账仍有误报。[结算基准回归](../experiments/356-account-claim-checkpoint/REPORT.md) |
| **登记资格、证明来源与实例身份** | 登记关系或独立身份校验将本次执行者、证明提供者、spender、市场或政策来源固定到有资格的角色。跨合约时要把实例、调用参数和下游实际用途绑定起来。 | **默认，局部覆盖**。包括已登记参与者及其维护者、受验证的外部实例、实际执行或登记的市场与观察者账本键。当外部实例有部署绑定，分别记录实际执行的市场和观察者登记的市场。提供一个地址或由该地址自报身份不足以建立资格。 |
| **同一记录或仓位决定交付对象** | 本次结算使用的记录与交付是同一业务对象，记录中的参与人已提供对价，或成功条件要求实际收方等于记录受益人。 | **默认，局部覆盖**。用于记录结算和交付，可结合受益人语义判断。调用者传入的另一地址仍需独立绑定。[登记与交付](../experiments/336-authority-source-and-use/REPORT.md) |
| **资产、储备或调用目标已固定** | 协议配置、成功分支上的相等条件，或实际计量的储备分区与兑付资产一致，因而 caller 无法把这次操作改指其他对象。 | **默认，局部覆盖**。可为托管资产及储备兑付的选择建立依据。普通固定值也可能直接消除 caller 对相应操作数的影响。[托管与储备来源](../experiments/335-unified-extraction/REPORT.md) |

### 业务操作证书与受托角色

每份 `operation_certificates[]` 记录宿主、入口、帧、路径条件、业务操作、出资人与受益人、币种或账本，以及参与的付款、扣账和决定投影。付款编号为 `null` 表示入口收到的 `msg.value`。各投影指定效果编号、决定、所选值和 scope。构图时逐项核对投影，并针对本次操作的具体 slot、field、resource 和 scope 建立 B。组成关系用 `BIND(part)` 记录。求解只使用对应 B 明确引用的事实。[证书定义](scanner/authorization/exchange.py) · [逐决定构图](scanner/authorization/graph.py)

| 业务依据 | 实际支持与验证边界 |
|---|---|
| 本金换权益 | 实付人 U 可指定本次权益的受益人。支持原生币、布尔返回经核验的 ERC20、按执行体核验的转账库、已有绑定的收款池。换算核对真实操作数，支持固定或协议费率、受支持的分支、双币本金之和以及同资产的净到账。反向按份额询价还需证明实际对价为正或可直接同量绑定。不同权益的付款分配须能区分。派生 issuance 与原始余额写共用证书，其他 mint 另行核对。[本金分配](scanner/authorization/principal_payment.py) · [付款回执与余额观察](scanner/authorization/exchange_payment.py) |
| 本人仓位指定收方 | U 的仓位须以同币种记账并实际扣减。支持先扣后付，也支持在同一代币两次对 S 的余额查询之间完成唯一转账，再从当前仓位做受检扣减。已配对的扣账支持本次付款的 chooser B。币种可由账本键或独立、同单位的入金历史绑定。[兑付取证](scanner/authorization/exchange_settlement.py) |
| 公开代领并付给同一账户 | 识别同一账户与资产的有界扣减，或对旧余额取快照后清零。同一路径必须从托管合约向被扣账户足额提交付款，失败回滚。付款端的 object B 绑定被扣人，扣账端的 object B 绑定实际收款人。开放代交不能单凭持有人身份覆盖扣账。当前处理直接托管与可验证的库封装付款。跨实例托管仍须恢复相应币种和账户绑定。[兑付取证](scanner/authorization/exchange_settlement.py) |
| 预付差额原路退款 | 从 U 的本次预付中做受检减法，限定同一资产的退款收方为 U。核对其余同币种付款与费用数量，已识别的货币性增记须单独分配。原生币可退本次 `msg.value` 的余款，ERC20 路径需验证入金并绑定稳定币种。当前支持可恢复的 Solidity 0.8 受检差额。复杂路由、未识别的支付包装和多段费用需另取证。[退款取证](scanner/authorization/exchange_settlement.py) |
| 本地 owner 的身份、维护与边界 | [owner_admission](scanner/authorization/owner_admission.py) 按具体宿主的 C3 顺序解析编译器给出的覆盖边。比较的两端须归约到当前调用者和同一地址声明；无参、无修饰器、单条返回或单条命名返回赋值的内部调用可以递归归约。按顺序扫描修饰器占位符之前及函数体的前缀。比较前可经过无副作用检查和对独立槽的直接赋值，外部调用、可绕过的分支、提前结束或改写受检身份会中止证明。拒绝路径必须回滚。固定槽 Yul 比较另核验槽布局。纯类型化根可与定长数组共存。 |
| owner 根的归纳与首次任命 | 根须有构造期写入、声明初值或经验证的一次性初始化。检查所有运行期入口和本地被调用体的写点。受当前根控制的移交主体按不动点扩展；当实际决定把受维护的根改为调用者自身时，候任人的必经身份证明可以覆盖这次移交。图中记录 `handover_to` 声明号，同入口的其他配置和其他资源逐项求解。未保护的身份初始化写入或可重置的初始化锁使宿主证明失败。首次入口必须先检查 bool 未设置或无符号版本为零，并在改写身份及可能重入前关锁。检查所有可达锁写点只产生同一个非初始值。此证明只覆盖随后通过身份检查的常规管理入口，证书标记 `constructor` 或 `monotonic_lock`。 |
| owner 的验证边界 | Yul 只读指令与存储引用赋值分别取证。未知槽写、可写库委托或不透明的内部调用只能由同一根的必经守卫保护。证书仅适用于 S 的决定，个人扣款、代扣额度及签名权限分别求解。输出 `owner_rejections` 按宿主记录原因、身份根以及可得的入口与源码位置。多分支 getter、被外部调用打断的前缀、开放的初始化中状态以及缺少分派或存储证据的写路径均保留拒发。 |
| 受托角色动用账户 | 保留 `authority_domain`。对必经且可证维护的身份或名单，`policy_guards[].delegated_role_domain` 给出原主体、所选值、作用域及角色维护证据。仅对该守卫和该决定的 `operation_authority=yes` 产生角色 B。优惠资格、否定或缺回执均不能从这条路径消警。已有独立授权仍分别求解。[候选](scanner/authorization/identity_policy.py) · [逐项回执](scanner/authorization/semantic_front.py) |

**数值边界。** 上述规则关注角色之间的资产、权益和权限流向。可以使用“来自同一笔付款”“消费前额度足够”“写回仍基于该账户旧值”等局部事实。设计上不求价格公允、滑点合理或两种资产金额等价。付款的业务关系成立时，允许发生单位或份额换算；现有实现为绑定两处操作，有些路径仍要求同一数量来源或显式相等。[作用域和出资绑定](../experiments/360-scoped-authorization-bases/REPORT.md)

#### 本地 owner 证书的六项结构证明

| 证明项 | 发证条件与拒发边界 |
|---|---|
| 1. 宿主分派与身份归约 | 由 solc 声明、覆盖边和具体宿主的 C3 顺序解析虚调用、显式基类及 `super`。有界、无环的单返回 getter、等值地址转换与局部别名可保留原身份。分支 getter、外部返回值、`tx.origin` 或歧义分派无法建立该等式。 |
| 2. 根与槽布局 | 类型化地址按声明号识别。涉及固定 Yul 槽时额外验证布局和别名；存在无法排除的自定义布局、定长数组占槽或固定槽别名时拒发。单纯类型化根可与定长数组共存。 |
| 3. 身份检查必经 | 顺序检查 modifier 占位符前、内部助手及函数体前缀。无副作用的检查和不影响身份的直接赋值可通过。可提前成功返回、可绕过的分支、外调打断或先改身份后比较均不足以证明入口受保护。 |
| 4. 写入闭包 | 分开核验 Yul 读取、存储别名、裸槽写入和可能改本地存储的委托调用。对不透明操作须在所有可达路径上证明同根守卫；纯函数和视图库调用可依编译器标注处理。可写外部库即使有可见函数体，目前仍缺按可见库函数体细分其写集的证明。 |
| 5. 初值与受控移交 | 构造或声明初值、共享的单调 bool／无符号零版本锁可建立来源。初始化须在改身份或可能重入前关锁。候任人的必经身份检查只覆盖把该根交给自己的决定。OZ 双标志嵌套初始化器可重入“初始化中”阶段，目前不能据此发证。宿主存在未受保护的身份初设时会整体拒发，尚未按独立根隔离该失败。 |
| 6. 拒绝方向与适用域 | 核验 `require`、`assert` 或带回滚的拒绝分支以及错误实参的副作用。只有 `authority_domain.principal == S` 的决定可获本地 owner 依据。证书给出身份根、守卫、入口和初始化方式，其他主体的独立资产或权限另行求解。 |

`owner_rejections` 按宿主保留原因与可取得的位置。`non_dominating_guard` 表示缺必经守卫；`unresolved_fixed_slot_layout`、`unresolved_fixed_slot_alias` 指布局或别名未证；`unguarded_opaque_op` 指有可绕过同根守卫的不透明操作；`missing_initial_value`、`missing_monotonic_init_lock`、`unprotected_root_write` 指初值或写点未闭合。`host_has_unprotected_identity_write` 记录宿主整体拒发，`unmaintained_root` 记录入口所依赖的根未获证。[实现](scanner/authorization/owner_admission.py) · [正反例与适用域测试](tests/test_owner_admission.py)

### 控制面声明的局部语义

声明分类器询问 `control_plane`。一个问题对应一份编译中的执行宿主、存储声明与结构字段路径。肯定回执表示该声明指定协议身份、受信依赖或影响多个用户的政策。否定回执终止该解释。缺上下文、缺有效回执分别保留 `missing_context` 与回执状态，均计为 `incomplete`。[分类器](scanner/authorization/control_plane.py)

分类器从入口 IR 汇总写入，按编译器声明编号绑定读取、构造初始化和字段定义。模型可见最多五处读取、五个写入入口的样例及三条初始赋值。配置治理者选择的奖励速率和每笔交易自动推进的累计积分是两种不同用途。声明是否用于治理、谁能选择新值、该选择有何授权，分别需要证据。一次性标志可以证明成功设置次数的上限；证明首位设置者获准，还需要把身份或原子创建过程绑定到同一实例。

**可选 · T4。** dev28 在 `OPTIONAL_DETECTORS` 注册 T4。显式使用 `--detectors T4` 后，前端把声明用途回执绑定到宿主、声明编号和字段路径；在支持的本地写入上另取 caller 影响，生成 `control plane write` 并进入同一图求解与 CLI 报告。`control_plane_declarations` 记录声明裁决。拒绝或缺回执不生成该解释的决定。已有 15 份历史配置的端到端离线诊断，范围为 r412-v2 开发面板；默认 11 项及 r412-v3 全库指标另计。[CLI 选择](scanner/__main__.py) · [图管线](scanner/authorization/pipeline.py) · [端到端测试](tests/test_t4_control_plane.py) · [面板配置与指纹](../experiments/371-control-plane-declarations/manifest.json)

## 十一个 Detector 的检查范围

下表给出每个家族的授权命题。**C1、C2、E1、E2、E3 用它选择应构造哪些 D，共用上面的报警公式。A1、A2、A3、B2、B3、D1 仍使用各自的候选提取与终审。** 对后六项，表中的条件是终审要判断的授权差异，静态命中候选本身不等于已确认缺陷。[当前选版与验收](MIGRATION.md)

| 家族 | 受保护决定与触发风险的条件 |
|---|---|
| **A1 · 同合约子步骤** | 父入口把某个授权或业务前提施加于效果，独立调用同合约的子入口仍可提交该效果，并跳过必要前提。若子入口本来就允许独立执行，或自己做了等价检查，则这项差异消失。 |
| **A2 · 跨合约子步骤** | 下游效果依赖获准上游或上游建立的业务凭据。独立调用下游可对同一对象提交该效果，且接收端和后续路径都未落实相应前提。比较的是两条路径上同一项效果。 |
| **A3 · 独立入口授权对照** | 两个可独立进入的操作涉及同一业务记录、资源或持有人策略。一处已验证的约束同样应适用于另一处，后者仍能绕过它提交效果。不同业务职责本身可以采用不同权限。 |
| **B2 · 鉴权地址写入** | U 能改写后续被实际读取、用于鉴别角色身份的地址，且未获设置该身份的资格。写入须与后续鉴权用途配对。 |
| **B3 · 业务调用目标配置** | U 能未经授权改写被后续业务调用采用的目标地址。只影响首次初始化的材料按当前范围筛选；守卫须能锁定同一状态，原子创建与初始化证明只及于能绑定的实例。可重复写入、可复位或不同实例须另验。原 B1 初始化抢跑已退出当前 11 项。[首设筛选](../experiments/308-b3-initialization-filter/REPORT.md) · [创建路径验证](../experiments/309-b3-atomic-initialization/REPORT.md) |
| **C1 · 受托调用** | U 可借执行合约的身份决定下游指令、目标或登记后才应能指定的业务实参；分别检查目标与指令。固定方法的普通 ABI 参数变化由相应操作语义处理。可变 selector 及不透明的指令字节各自取证。即使方法已解码，目标仍单独取证。 |
| **C2 · 外部身份** | U 可影响受权 spender、为权益提供证明的实例、市场或登记政策来源；检查所选对象是否确有本次资格。 |
| **D1 · 无效鉴权** | 某守卫按协议应能拒绝无资格身份，实际检查却恒放行或结果未参与拒绝，且有关效果可达、没有其他有效门禁。普通业务断言和合法公开操作不能独自成立此项缺陷。 |
| **E1 · 账户扣减和行权** | U 可消费、转移他人既有权益，或改变其可行权条件；检查来源账户、代理资格及对应权益。 |
| **E2 · 付款与代扣指令** | U 可决定从谁处付款、以谁的 spender 资格执行、给谁付款或付哪种托管资产；按具体决定位分别找依据。 |
| **E3 · 权益与权限增记** | U 可建立可兑现权益、触发发行、选择记录交付对象或改变授权额度；检查受益人、出资、登记关系或授权条款。 |

**可选 T4** 单独检查能改变协议身份、受信依赖或公共政策的控制面写入。`--detectors T4` 将其送入图管线；默认选择仍为上表 11 项。[控制面声明与启用边界](#控制面声明的局部语义)

### 现行代码实现的 D 与 B 完整类型清单

本节逐项盘点 `1.0.0.dev28` 代码实际产出的全部 `DECIDES`（`D`）与 `ALLOWS`（`B`）类型，用于核对“代码实际类型”与“形式化定义”之间的对齐与冗余。所有 `D` 均经 [graph.py](scanner/authorization/graph.py) 导出为 `DECIDES(src=U, dst=operation, slot, field, resource, scope, value)`；所有 `B` 均经 `Graph.permit_choice()` 导出为 `ALLOWS(src=U, dst=operation, slot, field, resource, scope, axis, bound, support)`，再由 [relations.py](scanner/authorization/relations.py) 的五条封闭规则求解。

#### 1. 现行代码中的全部 D 类型（25 个 `family + kind` 组合 / 24 种 `kind`）

`CHOICES` 将 24 种 `kind` 映射到 7 个 `field`（`source / recipient / operator / target / instruction / verifier / resource`）。[influence.py](scanner/authorization/influence.py) 记录四种影响模式：`operand`（入口参数）、`identity`（`msg.sender` / `tx.origin`）、`derived`（多效果推导）和 `execution`（操作数未变时回退为触发效果）。凡带 `execution` 回退的决定，在导出图时其 `slot` 动态置为 `trigger`，`field` 仍保留原值。默认五族产出 24 项，可选 `T4` 产出第 25 项；其中 `spender` 在 `C2` 与 `E2` 中同名复用。

| # | 家族 | `kind`（代码原名） | `field` | 可退化 `slot=trigger` | `scope` / `value` | 依赖 Decider 命题 | 生成位置 |
|---:|---|---|---|---|---|---|---|
| 1 | C1 | `instruction` | `instruction` | 否（`choice_may_vary`） | `[frame.sender, target]` / `calldata` | 无 | [extract.py](scanner/authorization/extract.py#L105-L112) |
| 2 | C1 | `registered instruction` | `instruction` | 否（`derived`） | `[R<slot>, target]` / `param` | 无 | [registered_roles.py](scanner/authorization/registered_roles.py#L182-L193) |
| 3 | C1 | `dispatch target` | `target` | 否（`choice_may_vary`） | `[frame.sender, calldata]` / `target` | 无 | [extract.py](scanner/authorization/extract.py#L113-L117) |
| 4 | C2 | `executed market` | `target` | 否（`derived`） | `[observer, acct, tokenA, tokenB]` / `trade.target` | 无（需实例绑定） | [observers.py](scanner/authorization/observers.py#L88-L96) |
| 5 | C2 | `registered market` | `target` | 否（`derived`） | `[observer, acct, tokenA, tokenB]` / `recorded.pair` | 无（需实例绑定） | [observers.py](scanner/authorization/observers.py#L88-L96) |
| 6 | C2 | `registered policy selection` | `verifier` | 否（`derived`） | `[R<slot>, R<table>]` / `U` | 无 | [registered_roles.py](scanner/authorization/registered_roles.py#L247-L254) |
| 7 | C2 | `attesting instance` | `verifier` | 否 | `[target]` / `target` | 复用目标写回执 | [extract.py](scanner/authorization/extract.py#L118-L134) |
| 8 | C2 | `spender` | `operator` | 否 | `[asset/target]` / `spender` | 无 | [extract.py](scanner/authorization/extract.py#L93-L96) |
| 9 | E2 | `spender` | `operator` | **是** | `[asset, payer]` / `operator`（`permit` 后拉款） | 无 | [extract.py](scanner/authorization/extract.py#L82-L91) |
| 10 | E3 | `allowance update` | `operator` | **是** | `[R<slot>, owner]` / `spender` | 无 | [extract.py](scanner/authorization/extract.py#L238-L267) |
| 11 | E1 | `debit` | `source` | **是** | `[R<slot>]` 或 `field_scope` / `holder` | 语义前端 `debit` | [extract.py](scanner/authorization/extract.py#L292-L310) |
| 12 | E1 | `redeemable debit` | `source` | **是** | `[R<slot>]` 或 `field_scope` / `holder` | 语义前端 `debit` | [extract.py](scanner/authorization/extract.py#L279-L310) |
| 13 | E1 | `relayed account debit` | `source` | 否（`derived`） | `[receiver, ...inner_scope]` / `holder` | 下游 `debit`（需实例绑定） | [field_transport.py](scanner/authorization/field_transport.py#L96-L113) |
| 14 | E1 | `exercise condition` | `source` | **是** | `field_scope` / `position` | 字段 `consumption`（按需） | [extract.py](scanner/authorization/extract.py#L224-L232) |
| 15 | E1 | `unsettled account entitlement` | `source` | **是** | `[R<slot>]` / `holder` | 无 | [extract.py](scanner/authorization/extract.py#L216-L222) |
| 16 | E1 | `scalar claim transfer` | `source` | 否（`derived`） | `[asset, R<origin>, R<recipient>]` / `origin.role` | 无（Z3 算术前置） | [claim_graph.py](scanner/authorization/claim_graph.py#L8-L27) |
| 17 | E2 | `payment source` | `source` | 否 | `[asset, dest]` / `payer` | 无 | [extract.py](scanner/authorization/extract.py#L60-L64) |
| 18 | E2 | `destination` | `recipient` | 否 | `[asset, payer]` / `dest` | 无 | [extract.py](scanner/authorization/extract.py#L65-L92) |
| 19 | E2 | `ledger destination` | `recipient` | 否 | `[R<slot>, holder]` / `dest` | 语义前端 `debit` + `credit` | [extract.py](scanner/authorization/extract.py#L311-L330) |
| 20 | E3 | `ledger credit` | `recipient` | **是** | `[R<slot>]` / `holder` | 语义前端 `credit` | [extract.py](scanner/authorization/extract.py#L186-L204) |
| 21 | E3 | `issuance` | `recipient` | **是** | `[vault/asset]` / `receiver` | 无 | [extract.py](scanner/authorization/extract.py#L53-L56) |
| 22 | E3 | `registered record delivery` | `recipient` | 否（`derived`） | `[container, collection_arg]` / `recipient` | 无显式等式时 `beneficiary` | [record_delivery.py](scanner/authorization/record_delivery.py#L200-L213) |
| 23 | E2 | `custody asset choice` | `resource` | 否 | `[source, recipient]` / `asset` | 无 | [semantic_facts.py](scanner/authorization/semantic_facts.py#L80-L99) |
| 24 | E2 | `reserve payout asset` | `resource` | 否 | `['S', R<slot>, key]` / `asset` | 无 | [reserve_graph.py](scanner/authorization/reserve_graph.py#L52-L69) |
| 25 | T4（可选） | `control plane write` | `resource` | **是** | `[R<slot>, ...seg]` / `value`（缺值取 `R<slot>`） | `control_plane` | [extract.py](scanner/authorization/extract.py#L158-L184) |

#### 2. 现行代码中的全部 B 构造器（10 类图方法 → 5 条 Z3 规则）

全部 `ALLOWS` 边由 [graph.py](scanner/authorization/graph.py) 的 10 类构造方法（含 3 处直接调用 `permit_choice()`）生成，并分别对应 [relations.py](scanner/authorization/relations.py#L126-L176) `authorized_bounds` 中的 5 条封闭推导规则：

| 图构造器（[graph.py](scanner/authorization/graph.py)） | 写入的支持事实边（`support`） | 命中的 Z3 推导规则 |
|---|---|---|
| `held()` | `HOLDS(before, resource)` | 规则 2 · 事前持有 |
| `administrator()` | `HOLDS(before, administration(S))` + `BIND(scope)` | 规则 2 · 事前持有 |
| `designated()` | `BIND(grant, resource, scope)` + `PARTY(grant, role)` | 规则 3 · 链上授予 |
| `delegated()`（无 `issuer`） | `BIND(grant, resource, scope)` + `PARTY(source)` + `PARTY(operator)` | 规则 3 · 链上授予 |
| `delegated()`（带 `issuer`） | 上述边 + `ISSUES(issuer, instruction)` + `HOLDS(before)` + 可选 `PARTY(recipient)` | 规则 1 · 签名指令链 |
| `funded()` / `principal_funding()` | `FLOW(asset)` + `PARTY(op, recipient)` + `BIND(scope)` + `BIND(consideration)` | 规则 4 · 原子对价流 |
| `redemption()` / `consumption()` | `HOLDS(before, claim)` + `BIND(charge, claim, scope)` + `BIND(charge, op, consideration)` | 规则 2 · 对价操作资源持有 |
| `apply_certificates()` | 按 `operation_kind` 分别调用 `funded()`、`redemption()` 或构造 `FLOW + consideration + grant + PARTY` | 规则 2 / 3 / 4 |
| `configured_asset()` | `BIND(grant, resource, scope)` + `BIND(grant, asset_resource, scope)` | 规则 5 · 对象轴资源选择 |
| `transfer_basis()` / `collection()` / `allowance_write()` | 复合封装：本人侧走 `HOLDS(before)` 或 `FLOW(claim) + PARTY(source)`，委托侧走 `grant + PARTY(operator)` | 规则 2 / 3 / 4 |

#### 3. 现行代码中的全部 B 类型（45 种 `provenance` 来源标签）

按“主体直接主权 / 受限委托与角色 / 定性原子对价 / 记录与配置锁定”四组列出当前代码实际写入 `decisions[].basis_sources` 的全部 45 种 `B` 标签（与上面 10 类图构造器完全对应）：

**① 直接主权与同账本本人来源（13 种）**

| # | `provenance`（代码原名） | `axis` | 图构造器 | 适用 `D` 与语义 | 代码位置 |
|---:|---|---|---|---|---|
| 1 | `own payment account` | `chooser` | `held` | `E2/payment source` · 付款来源即本人 | [extract.py](scanner/authorization/extract.py#L63) |
| 2 | `payment origin` | `chooser` | `held` | `E2/destination` · 本人出资指定收款人 | [extract.py](scanner/authorization/extract.py#L69) |
| 3 | `own balance` | `chooser` | `held` | `E1/debit, redeemable debit` · 扣减本人余额 | [extract.py](scanner/authorization/extract.py#L309) |
| 4 | `own account` | `chooser` | `held` | `E1/unsettled account entitlement` · 推进本人未结基准 | [extract.py](scanner/authorization/extract.py#L221) |
| 5 | `own exercise condition` | `chooser` | `held` | `E1/exercise condition` · 调整本人行权条件 | [extract.py](scanner/authorization/extract.py#L230) |
| 6 | `own settled account` | `chooser` | `held` | `E1/relayed account debit` · 经绑定外呼消费本人账户 | [field_transport.py](scanner/authorization/field_transport.py#L108) |
| 7 | `control of source claim` | `chooser` | `held` | `E1/scalar claim transfer` · 处分本人来源债权 | [claim_graph.py](scanner/authorization/claim_graph.py#L20) |
| 8 | `allowance owner` | `chooser` | `allowance_write` → `held` | `E3/allowance update` · 持有人设置/修改本人额度 | [extract.py](scanner/authorization/extract.py#L243), [funded_transfer.py](scanner/authorization/funded_transfer.py#L125) |
| 9 | `settled existing account entitlement` | `object` | `held` | `E3/ledger credit` · 将既有仓位收益结回原持有人 | [extract.py](scanner/authorization/extract.py#L198) |
| 10 | `mandatory contract owner` | `chooser` | `administrator` | 全部 `principal == S` 的决定 · 经写闭包证明的本地 owner（含两步移交候任人） | [pipeline.py](scanner/authorization/pipeline.py#L253), [graph.py](scanner/authorization/graph.py#L180) |
| 11 | `transfer source` | `chooser` | `transfer_basis`（非委托） | `E1/debit`, `E2/ledger destination`, `E3/ledger credit` · 配对转记来源本人 | [transfer_instruction.py](scanner/authorization/transfer_instruction.py#L140), [extract.py](scanner/authorization/extract.py#L141) |
| 12 | `paired balance debit` | `chooser` | `transfer_basis`（非委托） | `E3/ledger credit` · 经数值证明的配对扣减本人 | [token_ledger.py](scanner/authorization/token_ledger.py#L79) |
| 13 | `ledger instruction origin` | `chooser` | `permit_choice`（`ledger_flow`） | `E2/ledger destination` · 同账本直接扣减来源本人 | [extract.py](scanner/authorization/extract.py#L329) |

**② 受限委托、协议角色与路径身份绑定（14 种）**

| # | `provenance`（代码原名） | `axis` | 图构造器 | 适用 `D` 与语义 | 代码位置 |
|---:|---|---|---|---|---|
| 14 | `contract caller policy` | `chooser` | `designated` | 任意经 `identity_policy` + Decider `operation_authority=yes` 放行的受托角色/身份守卫 | [semantic_front.py](scanner/authorization/semantic_front.py#L253) |
| 15 | `source allowance for caller` | `chooser` | `transfer_basis`（委托） | `E1/debit`, `E2/ledger destination`, `E3/ledger credit` · 配对转账中的代扣额度 | [transfer_instruction.py](scanner/authorization/transfer_instruction.py#L137), [extract.py](scanner/authorization/extract.py#L141) |
| 16 | `paired allowance consumption` | `chooser` | `transfer_basis`（委托） | `E1/debit`, `E2/ledger destination`, `E3/ledger credit` · `LedgerEvidence` 配对额度消费（含最大额度分支） | [token_ledger.py](scanner/authorization/token_ledger.py#L100-L102) |
| 17 | `funded balance transfer` | `chooser` | `transfer_basis`（本人或委托） | `E1/debit`, `E2/ledger destination`, `E3/ledger credit` · 含旧值写回的同账本转账来源或代扣依据 | [extract.py](scanner/authorization/extract.py#L145), [extract.py](scanner/authorization/extract.py#L303) |
| 18 | `allowance for balance burn` | `chooser` | `delegated` | `E1/debit` · 单边销毁伴随同量 `totalSupply` 减记与额度消费 | [token_ledger.py](scanner/authorization/token_ledger.py#L135) |
| 19 | `bounded allowance reduction` | `chooser` | `allowance_write` → `delegated` | `E3/allowance update` · spender 自行扣减或清零额度 | [extract.py](scanner/authorization/extract.py#L265), [funded_transfer.py](scanner/authorization/funded_transfer.py#L132) |
| 20 | `authorized item transfer` | `chooser` | `collection` | NFT 转移相关 `E1/E3` · 持有人 / 单件批准 / operator / 已验管理员析取证明 | [extract.py](scanner/authorization/extract.py#L148), [graph.py](scanner/authorization/graph.py#L392) |
| 21 | `signed grant terms` | `object` | `delegated`（带 `issuer`） | `E3/allowance update` · 本地可核验 EIP-2612 `permit` 签名指令链 | [extract.py](scanner/authorization/extract.py#L256) |
| 22 | `registered participant` | `chooser` | `designated` | `C1/registered instruction` · 受维护注册表成员身份 | [registered_roles.py](scanner/authorization/registered_roles.py#L186) |
| 23 | `authenticated registry writer` | `chooser` | `designated` | `C1/registered instruction`, `C2/registered policy selection` · 注册表维护者身份 | [registered_roles.py](scanner/authorization/registered_roles.py#L190), [registered_roles.py](scanner/authorization/registered_roles.py#L252) |
| 24 | `required caller identity` | `chooser` | `designated` | `C1/registered instruction` · 路径守卫绑定的调用者身份 | [registered_roles.py](scanner/authorization/registered_roles.py#L192) |
| 25 | `explicit authority at movement` | `chooser` | `designated` | `E1/scalar claim transfer` · 路径守卫绑定的调用者角色 | [claim_graph.py](scanner/authorization/claim_graph.py#L23) |
| 26 | `caller bound by path` | `chooser` | `designated` | `E2/custody asset choice` · 路径等式把 `U` 绑定到只读配置地址 | [asset_choice.py](scanner/authorization/asset_choice.py#L119), [semantic_facts.py](scanner/authorization/semantic_facts.py#L90) |
| 27 | `caller identity required by payout path` | `chooser` | `designated` | `E2/reserve payout asset` · 兑付路径把 `U` 绑定到配置身份 | [reserve_graph.py](scanner/authorization/reserve_graph.py#L68) |

**③ 定性原子对价（本金入金、仓位兑付与预付退款，10 种）**

| # | `provenance`（代码原名） | `axis` | 图构造器 | 适用 `D` 与语义 | 代码位置 |
|---:|---|---|---|---|---|
| 28 | `principal for this credit` | `chooser` | `apply_certificates` → `funded` | `E3/ledger credit, issuance` · 业务操作证书 `principal exchange`（原生币 / ERC20 / 双币 / 净到账） | [graph.py](scanner/authorization/graph.py#L286), [principal_payment.py](scanner/authorization/principal_payment.py#L227) |
| 29 | `native payment for ledger asset` | `chooser` | `principal_funding` | `E3/ledger credit` · 直接原生币入金对应账本入账 | [extract.py](scanner/authorization/extract.py#L201) |
| 30 | `received quantity enters source balance` | `chooser` | `principal_funding` | `E1/scalar claim transfer` · 同笔收款直接补足来源余额 | [scalar_claim.py](scanner/authorization/scalar_claim.py#L291), [claim_graph.py](scanner/authorization/claim_graph.py#L25) |
| 31 | `custodian receipt enters measured surplus` | `chooser` | `principal_funding` | `E1/scalar claim transfer` · 托管合约收款进入实测盈余 | [scalar_claim.py](scanner/authorization/scalar_claim.py#L302), [claim_graph.py](scanner/authorization/claim_graph.py#L25) |
| 32 | `own position redemption` | `chooser` | `apply_certificates` → `redemption` | `E2/destination` · 本人扣减同币种仓位后指定兑付收款人 | [exchange_settlement.py](scanner/authorization/exchange_settlement.py#L136), [graph.py](scanner/authorization/graph.py#L308) |
| 33 | `funded claim consumed` | `chooser` | `consumption` → `redemption` | `E2/destination` · 消费既有可兑付权益后指定收款人 | [extract.py](scanner/authorization/extract.py#L75) |
| 34 | `consumed account quota` | `object` | `consumption` → `redemption` | `E2/destination` · 消费账户配额后向该持有人兑付 | [extract.py](scanner/authorization/extract.py#L71) |
| 35 | `asset-keyed account redemption` | `object` | `consumption` → `redemption` | `E2/destination` · 按币种键扣减账户权益后向该持有人兑付 | [extract.py](scanner/authorization/extract.py#L73) |
| 36 | `prepayment refund` | `object` | `apply_certificates` | `E2/destination` · 将本次预付差额原路退还给付款人 `U` | [exchange_settlement.py](scanner/authorization/exchange_settlement.py#L206), [graph.py](scanner/authorization/graph.py#L283) |
| 37 | `same-account settlement` | `object` | `apply_certificates`（双向） | `E1/debit, redeemable debit` 与 `E2/destination` · 公开代领并足额付给被扣同一持有人 | [exchange_settlement.py](scanner/authorization/exchange_settlement.py#L138), [graph.py](scanner/authorization/graph.py#L305-L308) |

**④ 内容或客体由记录与协议配置锁定（8 种）**

| # | `provenance`（代码原名） | `axis` | 图构造器 | 适用 `D` 与语义 | 代码位置 |
|---:|---|---|---|---|---|
| 38 | `record participant receiving the consideration` | `object` | `designated(role=recipient)` | `E3/registered record delivery` · 已付对价的记录参与人即收款方 | [record_delivery.py](scanner/authorization/record_delivery.py#L205) |
| 39 | `same-record recipient equality` | `object` | `designated(role=recipient)` | `E3/registered record delivery` · 守卫绑定实际收款人等于记录受益人 | [record_delivery.py](scanner/authorization/record_delivery.py#L208) |
| 40 | `observer ledger key` | `object` | `designated(role=target)` | `C2/executed market, registered market` · 观察者账本键锁定的市场地址 | [observers.py](scanner/authorization/observers.py#L95) |
| 41 | `configured asset` | `object` | `configured_asset` | `E2/custody asset choice` · 转出资产直接取自只读协议配置 | [asset_choice.py](scanner/authorization/asset_choice.py#L113), [semantic_facts.py](scanner/authorization/semantic_facts.py#L88) |
| 42 | `asset bound by path` | `object` | `configured_asset` | `E2/custody asset choice` · 路径等式把转出资产绑定到协议配置 | [asset_choice.py](scanner/authorization/asset_choice.py#L121), [semantic_facts.py](scanner/authorization/semantic_facts.py#L88) |
| 43 | `asset observed in measured reserve partition and guarded redemption` | `object` | `configured_asset` | `E2/reserve payout asset` · 实测储备分区与受检赎回观察到的合法资产 | [reserve_graph.py](scanner/authorization/reserve_graph.py#L58) |
| 44 | `protocol supplies payout asset` | `object` | `configured_asset` | `E2/reserve payout asset` · 协议配置直接提供兑付资产 | [reserve_graph.py](scanner/authorization/reserve_graph.py#L60) |
| 45 | `payout requires this configured asset` | `object` | `configured_asset` | `E2/reserve payout asset` · 兑付路径等式要求使用该配置资产 | [reserve_graph.py](scanner/authorization/reserve_graph.py#L65) |

## 语义怎样进入图

**一项语义命题只裁决一次。** 对已交给 Decider 的命题，静态层提供源码位置、操作数、账户、调用路径和数据依赖。Decider 判断这项操作对权益的业务含义。构图层用肯定回执和 caller 对具体决定位的影响证据生成 D，再检查独立绑定的 B 能否覆盖它。

| 以“这条写入给账户增记权益吗”为例 | 构图行为 |
|---|---|
| 有效 `yes` | 保留增记解释。还须能指出 caller 如何影响受保护决定。 |
| 有效 `no` | 终止这项增记解释。变量名、地址键、写入算符不能推翻回答，也无需证明该写入究竟是哪一种辅助操作。 |
| 缺上下文、无有效回执 | 记录抽取未完成，保留写入位置；这项解释不生成 D。 |

这个边界按“写入 × 命题”生效。另有来源的付款、发行或权限更新可各自建立决定。`--semantic-first` 已对账户写入采用此门槛。P404NFT L129 的枚举整理和三个已知 GT 有同回执回归记录。[逐入口验收](../experiments/365-semantic-write-decisions/REPORT.md)

| 模式 | 对同一份源码做什么 | 对最后一条报警的影响 |
|---|---|---|
| **纯静态取证 `--static-only`** | 使用编译器恢复的读写、调用帧、条件和数据关系。可用余额查询实现、实际兑付、同账本转记等证据定性，含糊写入计入 `static_semantic_gaps`。 | 有证据的决定仍用同一图规则。报告中的 `analysis_status` 和 `unclassified_writes` 说明分析完成度。 |
| **默认语义前端 · 账户写入** | 枚举带地址键的写入，用写入、同一声明和最多三个其他使用处发问。减法、删除、写零和已恢复的扣减写回问是否消费权益；加法、追加和其他受支持赋值问是否增记。 | 每个写入只采用对应方向的肯定回执。账内转记去向还须有来源扣减和收方增记两份肯定回执，以及连接两端的源码证据。尚未恢复的赋值方向和错误的模型回答均可能造成漏报。 |
| **默认语义前端 · 控制条件** | 对有位置的 Solidity 条件和已进入调用帧的 Yul 条件，询问是否按 caller 身份或委派资格限制执行。 | 一般身份提议只解释守卫。指定角色另问“受检身份是否有权作出本次选择”，上下文含守卫与分支、角色维护、具体操作和调用链。每个决定单独绑定，拒绝、缺回执和纯静态模式均不从此候选生成 B。必经的 Yul 固定槽守卫有静态证明时可以覆盖本合约的决定。候选与证明位于同一源码位置时，报告同时记录模型回执。`filtered_role_guards` 的 guard 编号索引本入口的守卫表，原因区分域无法确定、未支配效果、owner 已覆盖、宿主不完整、凭据形状不支持和维护未证实。已进入操作级评审的候选在 `policy_guards[].review` 保留上下文缺失、回执缺失或实际裁决。 |

<a id="q1-两套语义形式化口径与自动化抽取解耦架构"></a>

### Q1 两套语义形式化口径与自动化抽取解耦架构

**两套语义。** 固定一条可提交路径，资金流转语义（Value-Flow Semantics）回答哪项资产从谁处扣减、交给谁。授权语义（Authorization Semantics）回答哪位持有人在什么条件下允许谁作出这项决定。二者独立取证，在同一出边上核对。下表给出与 `authorization-operation/v1` 的设计映射。A1、A2、A3 在本节为实验 372 的依据类别，Scanner 的同名 Detector 见[家族表](#十一个-detector-的检查范围)。

| 语义与可采事实 | 对应的图事实及覆盖义务 |
|---|---|
| 资金流转 · 正额的外部 ERC20／NFT `transferFrom`，或同帧、同分支、同资产、同量的配对账本扣增 | 以 `FLOW(a,b)` 保留真实收方 b，操作 x 以 `BIND(scope)` 绑定资源，用 `PARTY` 记录来源与收方。有持有证据时建立操作前的 `HOLDS`。调用者影响的来源、收方或触发各自生成 `DECIDES`。 |
| 资金流转 · 单边余额扣减、销毁、托管扣减，或原生币 `msg.value` 入金、合约转出、铸造与单边增记 | 372 将单边扣减记作 `b → S`，S 是该类效果的记号。v1 以操作和参与方表达，不能凭此证明 S 实收或提供了对价。实际入金与转付保留各腿的资产与端点。发行和增记记录实际受益人。零额语句、只读查询、事件、非资产时间戳及隐式净权益字段不形成资金出边。 |
| 授权 · 生效的链上额度检查与消费、NFT 单件及全量批准（A1） | `HOLDS(before)` 确定权利人，`PARTY(operator)` 和 `BIND(scope)` 确定获准人、资产与对象。每一跳按路径核对 spender 和资产范围。ERC20 额度绑定本次数量，单件 NFT 批准绑定集合与 tokenId，全量批准绑定集合及当前持有人。只有授给实际决定者的授权可支持其 `ALLOWS`。 |
| 授权 · 本地 `ecrecover`／`IERC1271` 验签与摘要字段（A2），持有人事前建立且当前有效的链上承诺（A3） | 验签结果须约束路径提交，签名人非零且等于扣款人。将 `ISSUES` 及相应的 `HOLDS`、`PARTY`、`BIND` 绑定到同一份凭据、出边和资源。记名调用者核对 chooser，固定收款人核对实际终点，原子交换另以 `BIND(consideration)` 对齐支付与交付。由此推导的 `ALLOWS` 限于该操作的对应决定。 |
| 授权 · 成功路径的地址等式、不等式、分支布尔值与拒绝诊断 | 将实际执行的条件带入路径约束与事实守卫。注释、未执行语句、未约束成功路径的检查均不能作授权依据。授给 S 的额度或全量批准记 `HARD_RED_LINE_CONTRACT_SPENDER`，仅调用外部 `token.permit(b,S,…)` 记 `HARD_RED_LINE_EXTERNAL_PERMIT`。`FLOW(U,b)` 只记付款。三者均不推出 U 对 b 的授权。 |

**逐边覆盖。** 记名模式要求已验摘要固定的调用者在该分支等于 U。固定收方模式要求签名或承诺的收款人与实际出边终点相等。对价模式要求约定收款人从个人直接收款，或个人先入金、同一合约再向约定收款人转付。两腿资产相同，且与约定对价资产一致。所引用的付款须在该交付路径生效，金额符号匹配，或有针对该约定总价的结算证据（`satisfies_price`）。若源码强制同单同币付款达到约定门槛（含超付），且约定收方在该路径实际收到该笔款项或扣除约定费用后的净额，抽取端在相应支付边登记 `satisfies_price`，保留边的实际金额符号。实验 372 消费该回执或直接匹配金额符号；仅有门槛守卫时，仍需取证付款去向与成功提交。卖方交付获覆盖后，买方付款边仍独立求解。范围沿用[显式排除边界](#显式排除边界)，价格公允、跨币折算和全局数值守恒另计。

#### 托管交割、债务与触发时点

**设计口径。** 对特定权利人、抵押物、交割条件和效果独立取证：权利人建立的安排是否允许任意人在此条件成立时触发此次交割？建仓及委托、竞拍履约、到期、赎回或撤销条款和触发后丧失的权益共同限定命题。公开入口、时间检查、资金到达本人，仅能分别证明可调用、已到时、收件人相同。有效否定终止该授权解释；缺创建、有效性、触发资格或效果归属证据时保留未完成。对已经被委托裁决的命题只采用对应回执，不能由求解器从流向补造。A3 只覆盖承诺处分的这笔资产。

| 源码效果 | 抽取及检查 |
|---|---|
| 增加债务、偿还或核销本金 | 记录债务人义务增减及源码。增债另查谁有权使其承担义务。减债本身不形成债务人资产出边。 |
| 实际付款、抵押物交割 | 扣谁的可支配余额或托管权益，就从谁建边。第三方自费代偿只覆盖其自己的付款；另有抵押转出、收费、影响领取时点等效果时逐项检查。 |
| 债权减损 | 核对同笔债权是否获偿、仍可追索或经有效豁免。个人可支配债权被显式扣减时，从债权持有人建边；金库债权处置归协议侧操作权限。单纯会计减记、无权销债和已经清偿分别取证。义务或权利归属不明时保留未决，零个人出边不能证明整笔操作安全。 |

**显式个人委托（A1 修正版 B）。** 持有人给谁授予了哪项决定，要分别核对授予写端、成功路径实际采用的检查、检查到扣减之间仍有效的状态版本，以及唯一的目标扣减。实验 372 新增 `delegation(owner,grantee,scope,use_proof,amount?)`。路径的 `use_proofs` 提供分项来源，按授予、检查、目标三端绑定。新格式不接受裸通配符或自报使用模式。有限额度必须检查并减去同一授权单元中对应本次扣减的数量，最大值分支必须证明这次读取恰为最大值。布尔管理人需要持有人授权的写端与本项操作的强制检查。单件及集合授权只有在当前持有人、本实例、具体单件、该操作及其所属账本字段均绑定时，才覆盖仓位应收扣减。NFT 转移改变持有人及批准的有效版本。一次批准不能沿用到转移后的扣减，也不能从批准转移 NFT 推出授权领取另一个权益。Lido 的请求领取须独立核验领取者，转移入口的批准不能移用。

**实际支持与验证边界。** 实验构图器从分项回执推导 `finite` 或 `standing`，后者只在经核验的使用点和版本有效。求解时逐边、逐守卫扩展个人可达性。旧 `allowance_spend`、`nft_approval` 保留签名、默认值和原拒绝顺序（合约受托人、未强制检查、有限额度未消费）。派生账本限同一存储帧、确定的单件和明确字段；跨帧或跨版本证据不足时保留未完成。离线回执是对源码命题的输入，结构校验能发现串边、来源不一致、错版本或缺字段；回执陈述是否属实仍须从写端和使用位置独立核验。对外部 JSON，只有消费方独立提供的、按整条路径内容指纹钉住的肯定回执 ID 才能生成新授权边。模型自填确认字段无效，改动检查分支、来源、金额或目标后原确认失效。生产静态前端与窄 Decider 尚待接入。

**调用者角色与代码域。** 地址等同仅在两端代码域有交集时可行，合并后取交集，包括经第三个符号传递的等式。新模型声明 `caller_code_domain` 为 `either`、`code` 或 `no_code`，没有代码证据时使用 `either`。入口决定者可以是含代码账户。372 现有 `USER` 保留无代码建模约定，`CONTRACT` 要求有代码。未声明代码域的冻结 JSON 沿用普通外部调用者场景；若显式等式与实际 CALL 的父帧、调用位置和目标共同证明调用者是被调用合约，则按有代码处理。身份等式仅约束可达性，从地址相等、上游调用或转发均不产生授权边。授给中间合约的额度继续触发 `HARD_RED_LINE_CONTRACT_SPENDER`。

**隐式风控处置的边界。** 当前 A1、A2 和显式 A3 分别核验持有人委托、签单条款和已建立的链上条款。抵押率下降触发的公开处置另留扩展位：须独立证实建仓条款、同一头寸的违约触发以及约定结算。健康度比较、清算者出资或债务减记均不能单独生成 A1 或 A3。实验 377 的 Morpho 清算保留为当前能力边界。

**当前实际支持。** 实验 372 保留原 A3 接口。对于固定交付、无对价条款的单件 ERC-721 托管扣减，实验构图器自动寻找其后的实际转出。含对价条款的结算沿用既有付款路径核验。路径可选的 `custody_receipts` 按各事实自身的 ID 索引（跨帧用完整 ID）。每份肯定回执包含与该事实一致的 `source_ref`、`role` 和 `occurrence`。三个角色分别是 `public_trigger`、`erc721_custody_debit`、`erc721_delivery`。`occurrence` 来自可复核的同一次交割的数据或账本关联，须区分实例、批次内迭代和再次抵押；相同的存储键、文件位置或地址均不能自行证明同次履约。事实按执行顺序输入，承诺如已失效或创建者不真实则拒绝。若有两条在同一分支可用的交付、扣留、错误终点或可提交而不交付的分支，不生成交割盾。缺回执或无法归属时记录 `COMMITMENT_EVIDENCE_INCOMPLETE`。输入其余部分仍可逐边核对。[托管配对与分支检查](../experiments/372-q1-minimal-auth-graph/q1_graph/custody.py)

对扣减可提交的每个赋值，`A3_CUSTODY_RELEASE` 须证明同一承诺主体、有效守卫、同一托管实例、同一 NFT 及数量 1，且恰有一个后继交付生效、终点等于登记收件人。图保存候选交付 ID，逐分支证明记录最终采用的 ID。合约类型变量允许相等；已绑定的不同具体地址或显式 `Neq` 排除相等赋值，地址别名按上述代码域核对。付款边的局部 guard 只有在相应分支被证明时才可提供对价，不能把待证明的净付款条件加入全路径 Φ 来消除反例。[求解器](../experiments/372-q1-minimal-auth-graph/q1_graph/solver.py)

**验证边界。** C29 的定向对照在内存中假设有独立前序承诺及交割回执，并按债务本金核减重抽 m1；同条件的 C02 保留实际收件人与登记中标人不同的可行取值。原冻结 C29 仍缺这些事实。C17 的地址参数可等后恢复可疑扣款。C48 只有在另有证据支持正净款时才可将该条件并入 Φ；条件对照不证明部署费率满足前提。以上为实验级模型验证，未移植 dev28；从 Solidity 自动证明托管因果关系、公开触发、债务承担或减免，及多件、同质化资产交割仍在其外。[定向测试](../experiments/372-q1-minimal-auth-graph/tests/test_custody_release.py) · [冻结评测](../experiments/373-q1-blind-astra-eval/REPORT.md)

**面向生产的抽取职责。** A–D 是 Q1 从源码到逐边判定的设计分工。第二节的 Stage 1–4 仍描述 Scanner 全系统流程。dev28 已有的语义前端及四层覆盖规则见上文，Q1 三种逐边放行模式和下列完整管线尚待接入。

| 阶段 | 输入、输出与责任 |
|---|---|
| Stage A · 确定性静态提取 | 在编译器 AST／IR 上展开内部调用与路径守卫，保留调用帧、源位置、地址、资产、金额符号、资金增减、授权检查与验签调用点。只采实际执行语句。成功返回、后续回滚及分支条件由静态层追踪。 |
| Stage B · 局部封闭单语义裁决 | 仅在静态证据留下业务歧义时调用 Decider。每次交付该命题所需的局部声明、调用与使用片段，以及可复核的位置。抽取输入独立于项目标签、已知结论和全路径判断。每份回执只裁决一项字段或关系。 |
| Stage C · 确定性构图 | 将静态事实与已核验的单命题回执映射到匿名图。A1 按已证目标资产及其操作范围扩展个人授权链。A2／A3 引用各自的目标出边、条款与守卫。保留拒绝诊断、未完成状态和证据位置。 |
| Stage D · 确定性符号求解 | 对每条可行的个人出边检查所有可行分支。本人、有效个人委托或该边的盾至少成立一项。存在未覆盖取值时保留该边及其符号赋值。372 用地址等价类与布尔分区枚举。dev28 的 Z3 按[四层固定覆盖规则](#四层固定覆盖规则)检查所生成的决定。二者共用逐决定覆盖义务，输入表示与已实现的推导范围各自核验。 |

Stage B 的原子命题分三类。① 账本写入或删除是否消费个人资产，两笔扣增是否属于同一划转。② 本地验证的摘要是否覆盖指定字段，逐项核对资产、调用者、收方及对价的资产、价格和收款人。③ 结算与承诺事实包括某笔支付是否结清约定总价（含扣费净额），或某份链上记录是否由持有人建立、当前是否有效。建立者与现态分别取证。有效否定终止对应解释。缺上下文、拒答或无有效回执均记 `incomplete`。A、C、D 均不调用模型，缺证据的入口保留完成状态，不得据零报警判为安全。

**实验 372 的离线验证边界。** `registry_version 412`、`cohort_revision 4`。各组分母与输入如下。[实验 372 总览](../experiments/372-q1-minimal-auth-graph/README.md) · [两套语义形式化规格](../experiments/372-q1-minimal-auth-graph/pilot_formalize/TWO_SEMANTICS_SPEC.md) · [单函数盲抽试测记录](../experiments/372-q1-minimal-auth-graph/pilot_formalize/README.md)

| 核验对象 | 结果与适用范围 |
|---|---|
| 冻结开发回归 | 10 条真实正常或修复路径与 13 个合成语义反例，预期结果符合 **23/23**。实验目录共 **211** 项测试通过，含对抗健全性、源码高亮与交互实验台测试。23 条回归路径与 211 项软件测试分别计数。 |
| 实验 372 冻结的 r412-v4 全部 28 个 Q1 GT 的规则表达力 | 在人工整理的单路径事实上，**26/28（92.9%）** 判 `SUSPICIOUS`。Spartan `Dao.depositLPForMember` 有调用者自付 LP 和给成员入账。受影响成员的收益变化表现为重置 `mapMember_lastTime`，没有从其账户显式转出资产。Gondi `MultiSourceLoan.mergeTranches` 合并贷款分层、替换贷款哈希，缺少显式代币或余额划转。两例均界定了资金流语义的可见范围。[28 条路径事实](../experiments/372-q1-minimal-auth-graph/cases/q1_gt_r412_v4.json) |
| 同模型抽取试测（`gpt-6.2-astra`） | 多案路径抽取有 **24/28** 案拒答，另一组审计与形式化验证任务有 **4/4** 案拒答。单函数两套语义试测 F1–F6 完成 **5/6**，P404Token 拒答，缺少有效回执。其源码 L1071 的持有人比较位于注释内。已完成的 Behodler、Quixotic ERC20、AnyswapV4 WithPermit、1inch RFQ、AnyswapV6 transferWithPermit 五案送入确定性求解器，**5/5（100%）** 与预期相符，其中 1inch RFQ 与 AnyswapV6 两条正常签单路径均正确获覆盖（0 误报）。 |

人工事实的 26/28 衡量规则表达力。五案的分母仅含已完成抽取的试测，不能据此估计生产召回率或误报率，也不能确定单次拒答的原因。上述差异支持将可由编译器确认的执行事实交给 Stage A、将业务歧义限定到 Stage B 的单命题回执。整条生产管线仍需独立端到端验收。
