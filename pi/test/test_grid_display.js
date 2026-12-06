const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const handlers = {};
const arcs = [];
const cells = [];
const context2d = {
  clearRect() {}, fillRect(x, y, width, height) { cells.push([x, y, width, height, this.fillStyle]); }, fillText() {}, beginPath() {}, fill() {},
  moveTo() {}, lineTo() {}, stroke() {},
  arc(x, y) { arcs.push([x, y]); },
};
const canvas = {
  width: 100, height: 100,
  getContext: () => context2d,
  getBoundingClientRect: () => ({ width: 100, height: 100 }),
};
const elements = { gridCanvas: canvas, gridInfo: {} };
for (const id of ["fwdBtn", "backBtn", "leftBtn", "rightBtn", "shutdownBtn", "resetGridBtn"]) {
  elements[id] = { dataset: {}, addEventListener() {} };
}
const sandbox = {
  console, atob, HB_INTERVAL_MS: 1000,
  document: { getElementById: (id) => elements[id] },
  window: { devicePixelRatio: 1, addEventListener() {} },
  io: () => ({ on: (event, handler) => { handlers[event] = handler; } }),
  setInterval() {},
};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../static/js/orover.js"), "utf8"), sandbox);

const square = Buffer.alloc(13);
square[6] = 0x34;
square[8] = 0x50;
handlers.grid({ width: 5, height: 5, bits_per_cell: 4, occupancy: square.toString("base64"), resolution_m: 0.5, origin_cell: 2, heading_deg: 90 });
assert.deepEqual(cells[12], [40, 40, 20, 20, "#dc3545"]);
assert.deepEqual(cells[13], [40, 20, 20, 20, "#2a9d8f"]);
assert.deepEqual(cells[17], [20, 40, 20, 20, "#ffc107"]);
assert.equal(elements.gridInfo.textContent, "5 x 5 cells which is in real world 2.50m x 2.50m");
assert.equal(arcs.length, 0);

cells.length = 0;
handlers.grid({ width: 3, height: 2, bits_per_cell: 4, occupancy: Buffer.from([0x04, 0x03, 0x50]).toString("base64"), resolution_m: 0.5 });
assert.deepEqual(cells[0], [50, 2 * (100 / 3), 50, 100 / 3, "#dc3545"]);
assert.deepEqual(cells[2], [50, 0, 50, 100 / 3, "#2a9d8f"]);
assert.deepEqual(cells[5], [0, 0, 50, 100 / 3, "#ffc107"]);
console.log("Grid displays forward up and left to the left without a separate robot marker");
