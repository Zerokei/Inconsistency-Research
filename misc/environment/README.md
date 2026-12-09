# 环境配置

- [`codex-cloud.md`](codex-cloud.md)：Codex Cloud 环境接入和离线验收说明。
- [`cloud_setup.sh`](cloud_setup.sh)：安装锁定依赖、验证已保存检查点并运行仓库测试的脚本。

从仓库根目录运行：

```sh
sh misc/environment/cloud_setup.sh
```

脚本从自身所在位置向上查找同时包含 `datasets/` 和 `experiments/` 的仓库根目录，因此不依赖调用时的当前目录。它通过 `experiments/_shared/verify.py` 执行已保存结果核验，不依赖仓库根的 `src/` 或其他兼容别名。
