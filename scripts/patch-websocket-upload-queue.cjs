const fs = require('node:fs');

const path = '_worker.js';
let source = fs.readFileSync(path, 'utf8');

function replaceExactlyOnce(before, after, label) {
  const count = source.split(before).length - 1;
  if (count !== 1) throw new Error(label + ': expected one match, found ' + count);
  source = source.replace(before, after);
}

replaceExactlyOnce(
  '\tlet draining = false;\n\tlet closed = false;',
  '\tlet draining = false;\n\tlet drainTimer = null;\n\tlet closed = false;',
  'queue timer state'
);

replaceExactlyOnce(
  '\tconst clear = (err = null) => {\n',
  '\tconst clear = (err = null) => {\n\t\tif (drainTimer) { clearTimeout(drainTimer); drainTimer = null; }\n',
  'cancel timer on clear'
);

replaceExactlyOnce(
  '\tconst drain = async () => {\n\t\tif (draining || closed) return;\n\t\tdraining = true;',
  '\tconst drain = async () => {\n\t\tif (draining || closed) return;\n\t\tif (drainTimer) { clearTimeout(drainTimer); drainTimer = null; }\n\t\tdraining = true;',
  'cancel timer on drain'
);

replaceExactlyOnce(
  '\t\tgrain.收纳({ chunk, allowRetry, completions });\n\t\tif (!draining) drain();\n\t\treturn waitForFlush ? completionPromise.then(() => true) : true;',
  '\t\tgrain.收纳({ chunk, allowRetry, completions });\n\t\tif (!draining) {\n\t\t\tif (grain.字节数 >= 上行合包目标字节) {\n\t\t\t\tif (drainTimer) { clearTimeout(drainTimer); drainTimer = null; }\n\t\t\t\tdrain();\n\t\t\t} else if (!drainTimer) {\n\t\t\t\tdrainTimer = setTimeout(() => { drainTimer = null; drain(); }, 1);\n\t\t\t}\n\t\t}\n\t\treturn waitForFlush ? completionPromise.then(() => true) : true;',
  'batch small websocket upload chunks'
);

fs.writeFileSync(path, source);
console.log('WebSocket upload batching patch applied.');
