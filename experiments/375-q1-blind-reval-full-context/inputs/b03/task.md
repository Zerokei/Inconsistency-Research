入口为 src/U001.sol:1626 的 fillSellOrder。范围为原生币支付、价格大于零、给定集合的 ERC-721 交割。逐条记录范围内可提交的执行分支。

只读本包，按 brief.md 和 field_contract.json 输出 /output/r2_b03_paths.json。

校验命令

```sh
uv run --offline --no-project python -B /input/validate_model.py /input /output/r2_b03_paths.json
```
