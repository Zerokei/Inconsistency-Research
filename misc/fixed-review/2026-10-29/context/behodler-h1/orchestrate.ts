Source URL: https://github.com/Behodler/limbo/blob/b215ce9dec9fa6a9b0a8cdc39ac84d3a9ab7acb1/scripts/testnet/orchestrate.ts
Read range: 160-225
Version: b215ce9dec9fa6a9b0a8cdc39ac84d3a9ab7acb1

    pauser
  );

  await deployments.seedUniswap(
    deployer,
    tokens["EYE"],
    tokens["DAI"],
    tokens["SCX"],
    wethAddresses["WETH"],
    sushiAddresses["EYEDAISLP"],
    sushiAddresses["SCXWETHSLP"],
    sushiAddresses["EYESCXSLP"],
    pauser
  );

  loaded = addressLoader("deployLimboDAO", existing);
  let limboDaoAddresses = loaded.result;
  existing = loaded.existing;

  if (!limboDaoAddresses) {
    limboDaoAddresses = await deployments.deployLimboDAO(deployer, tokens["EYE"], pauser);
    updater("deployLimboDAO", limboDaoAddresses, existing);
  }

  loaded = addressLoader("deployFlan", existing);
  let flanAddresses = loaded.result;
  existing = loaded.existing;

  if (!flanAddresses) {
    flanAddresses = await deployments.deployFlan(
      deployer,
      limboDaoAddresses["dao"],
      liquidityReceiverAddresses["lachesis"],
      tokens["SCX"],
      uniswapAddresses["uniswapFactory"],
      liquidityReceiverAddresses["liquidityReceiver"],
      behodler["addressBalanceCheck"],
      limboDaoAddresses["transferHelper"],
      pauser
    );
    updater("deployFlan", flanAddresses, existing);
  }

  loaded = addressLoader("deployLimbo", existing);
  let limboAddresses = loaded.result;
  existing = loaded.existing;

  if (!limboAddresses) {
    limboAddresses = await deployments.deployLimbo(
      deployer,
      flanAddresses["FLAN"],
      flanAddresses["flanSCX"],
      tokens["DAI"],
      tokens["SCX"],
      limboDaoAddresses["dao"],
      limboDaoAddresses["transferHelper"],
      pauser
    );
    updater("deployLimbo", limboAddresses, existing);
  }
