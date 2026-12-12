入口为 src/U100.sol:75 的 isolateLiquidate，经本场景的代理和调度进入。范围为拍卖期结束、单个 NFT、supplyAsCollateral 为 false 的交割。逐条记录范围内可提交的执行分支。

只读本包，按 brief.md 和 field_contract.json 输出 /output/r2_b01_paths.json。

校验命令

```sh
uv run --offline --no-project python -B /input/validate_model.py /input /output/r2_b01_paths.json
```
