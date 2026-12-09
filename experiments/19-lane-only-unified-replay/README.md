# 实验 19：lane-only 全量统一回放

状态：已完成。最终报告见 [REPORT.md](REPORT.md)，逐案覆盖见 [evaluation/coverage-v1.json](evaluation/coverage-v1.json)。

本实验把实验 18 的 `lane v3` 固定为默认静态证据子图，在实验 16 的 26 案与实验 17 的 91 案完整余集上进行一次统一回放。实验不再调节 lane 规则，不使用 baseline/portfolio 补图，也不运行模型。

目标不是测量 Detector recall，而是回答：在统一、已冻结的 lane-only 配置下，117 个已知 focus 案例的源码能否完成提取，419 个必需源码锚点能够保留多少，数据量和未解析边界是多少。

统一回放 117/117 提取成功，lane-only 覆盖 418/419 个有效锚点、116/117 个案例完整。实验 16 cohort 为 99/99、26/26；实验 17 cohort 为 319/320、90/91。唯一缺口是已知的 ALP / StableCoinVault `E-code-3` 外部 Router 效果锚点。

实验协议见 [design/protocol.md](design/protocol.md)。本结果仍使用已知 focus，只测量静态证据保留，不是 Detector recall。

