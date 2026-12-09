Source URL: https://github.com/Behodler/limbo/blob/b215ce9dec9fa6a9b0a8cdc39ac84d3a9ab7acb1/scripts/testnet-deploy.ts
Read range: 1-20
Version: b215ce9dec9fa6a9b0a8cdc39ac84d3a9ab7acb1

import { ethers, network } from "hardhat";
import { safeDeploy } from "./testnet/orchestrate";
type address = string;
const nullAddress = "0x0000000000000000000000000000000000000000";

async function main() {
  const [deployer] = await ethers.getSigners();

  const chainId = (await deployer.provider?.getNetwork())?.chainId;
  const txCount = await network.provider.send("eth_getTransactionCount", [deployer.address, "latest"]);
  await safeDeploy(chainId, true, 30000, 6);
}

main()
  .then(() => process.exit(0))
  .catch((error) => {
    console.error(error);
    process.exit(1);
  });
