# 固定环境

事实提取固定使用：

- Python 3.12；
- Slither 0.11.3；
- crytic-compile 0.3.11；
- jsonschema 4.25.1；
- `solc-js` 精确版本别名，见 `solcjs/package.json` 与 lockfile。

安装 Python 环境：

```bash
UV_PROJECT_ENVIRONMENT=/private/tmp/exp15-control-path-venv \
  uv sync --project experiments/15-authorization-path-representation-v2/environment \
  --frozen --offline
```

安装编译器模块：

```bash
npm ci --prefix experiments/15-authorization-path-representation-v2/environment/solcjs \
  --ignore-scripts --no-audit --no-fund
```

运行器的 `--solcjs-root` 指向 `environment/solcjs`。源码计划同时校验精确编译器版本、`soljson.js` SHA-256、入口文件 SHA-256 以及完整源码树或登记源码集合 SHA-256。
