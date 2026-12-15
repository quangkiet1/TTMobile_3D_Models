// Optional independent glTF 2.0 check using Khronos' official offline validator.
const fs = require('node:fs');
const path = require('node:path');
const validator = require('../../.tools/gltf-check/node_modules/gltf-validator');

async function main() {
  if (!process.argv[2]) throw new Error('Usage: node check_gltf.cjs path/to/model.glb');
  const model = path.resolve(process.argv[2]);
  const report = await validator.validateBytes(new Uint8Array(fs.readFileSync(model)), {
    uri: path.basename(model),
    maxIssues: 100,
    externalResourceFunction: async () => { throw new Error('External resources are forbidden: expected a self-contained GLB'); },
  });
  const destination = path.join(path.dirname(model), 'khronos_validation.json');
  fs.writeFileSync(destination, JSON.stringify(report, null, 2));
  console.log(JSON.stringify({validator: validator.version(), ...report.issues, report: destination}, null, 2));
  process.exitCode = report.issues.numErrors ? 1 : 0;
}
main().catch(error => { console.error(error.message); process.exitCode = 1; });
