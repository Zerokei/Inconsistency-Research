#!/usr/bin/env node

"use strict";

// The frozen source contexts contain a small number of contracts whose bytecode
// generation hits a solc-js UnimplementedFeatureError. Slither only consumes the
// AST, ABI and documentation outputs, so the validation adapter removes bytecode
// requests without changing source bytes, compiler version or AST semantics.

const path = require("path");
const fs = require("fs");

const modulePath = process.env.EXP15_SOLCJS_MODULE;
if (!modulePath) {
  process.stderr.write("EXP15_SOLCJS_MODULE must point to an exact solc-js module\n");
  process.exit(64);
}

const solc = require(path.resolve(modulePath));
const args = process.argv.slice(2);

if (args.includes("--version") || args.includes("-V")) {
  process.stdout.write(
    `solc, the solidity compiler commandline interface\nVersion: ${solc.version()}\n`,
  );
  process.exit(0);
}

if (!args.includes("--standard-json")) {
  process.stderr.write("This adapter only supports solc --standard-json\n");
  process.exit(64);
}

let input = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", (chunk) => {
  input += chunk;
});
process.stdin.on("end", () => {
  try {
    const request = JSON.parse(input);
    const selection = request.settings && request.settings.outputSelection;
    if (selection) {
      for (const fileSelection of Object.values(selection)) {
        for (const [contractName, outputs] of Object.entries(fileSelection)) {
          if (contractName === "" || !Array.isArray(outputs)) continue;
          fileSelection[contractName] = outputs.filter(
            (name) => name !== "evm.bytecode" && name !== "evm.deployedBytecode",
          );
        }
      }
    }
    const allowPathIndex = args.indexOf("--allow-paths");
    const allowRoot =
      allowPathIndex >= 0 && args[allowPathIndex + 1]
        ? path.resolve(args[allowPathIndex + 1])
        : process.cwd();
    const loadImport = (importPath) => {
      const candidates = [
        path.resolve(process.cwd(), importPath),
        path.resolve(allowRoot, importPath),
      ];
      for (const candidate of candidates) {
        if (fs.existsSync(candidate) && fs.statSync(candidate).isFile()) {
          return { contents: fs.readFileSync(candidate, "utf8") };
        }
      }
      return { error: `Source not found: ${importPath}` };
    };
    const compiled = JSON.parse(solc.compile(JSON.stringify(request), { import: loadImport }));
    for (const fileContracts of Object.values(compiled.contracts || {})) {
      for (const contract of Object.values(fileContracts)) {
        contract.evm = {
          bytecode: { object: "", sourceMap: "" },
          deployedBytecode: { object: "", sourceMap: "" },
        };
      }
    }
    process.stdout.write(JSON.stringify(compiled));
  } catch (error) {
    process.stderr.write(`${error.stack || error}\n`);
    process.exitCode = 1;
  }
});

