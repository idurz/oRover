const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const elements = {};
for (const id of ["fwdBtn", "backBtn", "leftBtn", "rightBtn", "shutdownBtn", "resetGridBtn"]) {
  elements[id] = { dataset: {}, addEventListener() {} };
}
elements.resetGridStatus = { textContent: "" };
const sandbox = {
  console: { log() {}, warn() {}, error() {} },
  atob,
  HB_INTERVAL_MS: 1000,
  document: { getElementById: (id) => elements[id] || null },
  window: { addEventListener() {}, confirm: () => true },
  io: () => ({ on() {} }),
  setInterval() {},
};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../static/js/orover.js"), "utf8"), sandbox);

const bytes = Buffer.alloc(20000);
bytes[0] = 0x41;
bytes[9999] = 0x53;
bytes[19999] = 0x24;
const map = sandbox.decodeGrid({ width: 200, height: 200, bits_per_cell: 4, occupancy: bytes.toString("base64") });
assert.equal(map.length, 200);
assert.deepEqual(Array.from(map[0].slice(0, 2)), [1, 4]);
assert.deepEqual(Array.from(map[99].slice(198)), [3, 5]);
assert.deepEqual(Array.from(map[199].slice(198)), [4, 2]);

const odd = sandbox.decodeGrid({ width: 3, height: 1, bits_per_cell: 4, occupancy: Buffer.from([0x21, 0x03]).toString("base64") });
assert.deepEqual(Array.from(odd[0]), [1, 2, 3]);
const legacy = sandbox.decodeGrid({ width: 4, height: 1, occupancy: Buffer.from([0xe4]).toString("base64") });
assert.deepEqual(Array.from(legacy[0]), [0, 1, 2, 3]);
assert.equal(sandbox.decodeGrid({ width: 3, height: 1, bits_per_cell: 4, occupancy: "AA==" }), null);
assert.equal(sandbox.decodeGrid({ width: 1, height: 1, bits_per_cell: 3, occupancy: "AA==" }), null);
assert.equal(sandbox.gridCellColor(4), "#dc3545");
assert.equal(sandbox.gridCellColor(5), "#ffc107");

async function testResetRequest() {
  let request;
  sandbox.fetch = async (url, options) => {
    request = { url, options };
    return { ok: true };
  };
  await sandbox.resetNavigation();
  assert.equal(request.url, "/control");
  assert.equal(JSON.parse(request.options.body).action, "reset_navigation");
  assert.equal(elements.resetGridStatus.textContent, "Reset requested.");

  sandbox.fetch = async () => ({ ok: false, status: 503 });
  await sandbox.resetNavigation();
  assert.match(elements.resetGridStatus.textContent, /failed/i);
}

testResetRequest().then(() => console.log("Grid decoding and reset request passed"))
  .catch((error) => { console.error(error); process.exitCode = 1; });
