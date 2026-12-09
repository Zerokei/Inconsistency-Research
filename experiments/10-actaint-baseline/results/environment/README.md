# 环境检查记录

当前基础环境检查通过；不包含真实数据集的编译可用率或检测分数。所有记录的模型调用数均为零。

## 当前有效记录

| 文件 | 含义 |
| --- | --- |
| `docker-image.inspect.json`、`docker-version.json` | 构建镜像身份、平台及 Docker 版本 |
| `python-smoke.stdout.json` | Python 依赖、上游模块导入与 SDK 构造通过；不检查编译器 |
| `github-compiler-install-persisted.stdout.json` | 40 个编译器从固定 GitHub 提交下载，双哈希通过并写入持久挂载目录 |
| `all-compilers-smoke.stdout.json` | 新容器断网读取持久编译器；40 个版本均通过编译、Slither、BuildCVGraph、SinkAgent/TaintAgent 提示词构造 |
| `preparation-verification-v2.json` | 数据快照、输入源码、冻结上游、持久二进制及当前环境文件身份核验 |

下载日志是对应的 `.stderr.txt`；静态检查同样保留原始 stderr。只执行合成合约的静态编译与分析，没有执行合约交易、调用模型或配置真实凭据。

## 保留的先前尝试

- `solc-install-first.*`：原版 solc-select 请求 `binaries.soliditylang.org` 清单返回 HTTP 403。
- `github-compiler-install.*`：首版清单对 0.8.18 错用了 Crytic 索引中的校验值；未安装该文件。下载文件的实际 SHA-256 与 Solidity 官方索引一致，诊断见 `solc-0.8.18-link-diagnostic.txt`。修正清单为 `environment/compiler-download-plan.v2.json`，遵循 solc-select 对 0.8.18 使用 Solidity 校验索引的原逻辑。
- `github-compiler-install-v2.*`：40 个版本下载校验通过，但当次挂载位置错误，文件仅写入了临时容器。随后使用实际虚拟环境路径重新完成持久安装；这些文件不作为持久安装证据。
- `compiler-first-smoke.*`、`solc-0.4.10-version.*`：第一次静态检查因上述挂载路径错误而找不到编译器，不属于编译器或 ACTaint 不兼容。实际路径见 `solc-select-path-diagnostic.txt`，随后 40 个版本的断网检查全部通过。
- `preparation-verification.json`：编译器安装前的身份核验快照，保留其当时的状态，不覆盖为新结论。

原始上游检测实现和提示词均未修改。`httpx==0.27.2` 是固定 OpenAI SDK 的兼容约束；下载与检查工具仅位于本实验目录。
