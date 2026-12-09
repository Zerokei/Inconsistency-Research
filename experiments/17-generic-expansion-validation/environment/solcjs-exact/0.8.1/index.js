"use strict";

// solc@0.8.1 on npm embeds compiler 0.8.0.  Wrap the hash-verified official
// soljson-v0.8.1+commit.df193b15 release without modifying the npm package.
const wrapper = require("../../solcjs/node_modules/solc-0-8-1/wrapper.js");

module.exports = wrapper(require("./soljson.js"));
