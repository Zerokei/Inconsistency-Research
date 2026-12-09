验证集四组评审路由已按冻结源码体量分配，未读取任何验证输出。相同项目族、共享输入、两组检测和各源码版本始终在同一评审组。

算法：每族只计一次 unique input 的字符数；按总量降序，同量按 family 名排序；逐族分配给当前最轻组，组负载相同按 a、b、c、root 固定顺序。

| 评审组 | 项目族 | 唯一输入 | 计划请求 | 唯一输入字符总量 |
|---|---:|---:|---:|---:|
| a | 7 | 12 | 24 | 3,819,009 |
| b | 8 | 12 | 24 | 3,819,309 |
| c | 7 | 11 | 22 | 3,836,057 |
| root | 8 | 12 | 24 | 3,815,727 |

合计 30 族、47 唯一输入、94 请求；最大组与最小组相差 20,330 字符。

a：lens、mimo、yaxis、decent、time-tokenerc20、the-sandbox-land、liquidxv2zap

b：stader、behodler、bancornetwork、88mph-nft、tsuruwrapper、templedao-staxlpstaking、bombba、morphtoken

c：basin、revert-lend、rabbithole、gym-network、reaper-farm-reapervaultv2、ngfstoken、shadowfi

root：olas、dodo-vendingmachine、axelar、safemoon-reflection-tier-template、quixotic-exchangev4、bgeotoken-bego、anyswapv4router、ercddatoken-ddq

冻结清单 SHA256：`cab37b72d6955e9636ab2584f941b3c532eaa85ce96ea53bd9ec4d8a6927d7be`。

路由元数据 SHA256：`5f769b96697dcfef806b0332d4c7aa64992c6e1839d77f0d6e08400514a1fe70`。

所有源码正文、origin 和请求 JSON 的哈希已核验。路由不会因候选数或检测结果重新平衡；字符负载不等同实际评审时长。
