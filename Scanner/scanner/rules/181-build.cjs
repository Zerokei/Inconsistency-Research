function sourceLines(code) {
  // Preserve Solidity strings, source line numbers and token separation.
  return code.replace(/\/\/[^\n]*|\/\*[\s\S]*?\*\/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'/g,
    part => part.startsWith('/') ? part.replace(/[^\n]/g, ' ') : part).split('\n');
}

module.exports={sourceLines};
