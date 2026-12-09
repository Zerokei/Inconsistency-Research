Source URL: https://github.com/Behodler/limbo/blob/b215ce9dec9fa6a9b0a8cdc39ac84d3a9ab7acb1/scripts/testnet/deploymentFunctions.ts
Read range: 375-398
Version: b215ce9dec9fa6a9b0a8cdc39ac84d3a9ab7acb1

  const LimboDAO = await ethers.getContractFactory("LimboDAO", {
    libraries: { NetTransferHelper: transferHelper.address },
  });
  const dao = await deploy("LimboDAO", LimboDAO, pauser, []);
  const FlashGovernanceArbiter = await ethers.getContractFactory("FlashGovernanceArbiter");
  const flashGovernanceArbiter = await deploy("FlashGovArb", FlashGovernanceArbiter, pauser, [dao.address]);
  await broadcast("set flash governer", dao.setFlashGoverner(flashGovernanceArbiter.address, await getNonce()), pauser);
  await broadcast(
    "configure flash governance",
    flashGovernanceArbiter.configureFlashGovernance(eyeAddress, parseEther("20000"), 86400, true, await getNonce()),
    pauser
  );

  await broadcast(
    "configure security parameters",
    flashGovernanceArbiter.configureSecurityParameters(2, 10000, 20, await getNonce()),
    pauser
  );
  let addressList: OutputAddress = {};
  addressList["transferHelper"] = transferHelper.address;
  addressList["dao"] = dao.address;
  addressList["flashGovernanceArbiter"] = flashGovernanceArbiter.address;
  return addressList;
}