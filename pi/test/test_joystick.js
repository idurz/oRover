const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const template = fs.readFileSync(path.join(__dirname, "../template/index.html"), "utf8");
const script = template.match(/<script type="text\/javascript">([\s\S]*?)<\/script>/);
assert.ok(script, "Joystick initialization script is present");
const joystick = fs.readFileSync(path.join(__dirname, "../static/js/joy.js"), "utf8");
const controls = fs.readFileSync(path.join(__dirname, "../static/js/orover.js"), "utf8");

async function testJoystick(touch, cancel, queueRelease = true, repress = false) {
  const documentHandlers = {};
  const canvasHandlers = {};
  const windowHandlers = {};
  const requests = [];
  let resolveFirst;
  const context = {
    beginPath() {}, arc() {}, stroke() {}, fill() {}, clearRect() {},
    createRadialGradient: () => ({ addColorStop() {} }),
  };
  const canvas = {
    addEventListener: (event, handler) => { canvasHandlers[event] = handler; },
    getContext: () => context,
    getBoundingClientRect: () => ({ left: 10, top: 20, width: 200, height: 200 }),
  };
  const container = { style: {}, clientWidth: 200, clientHeight: 200, appendChild() {} };
  const status = {};
  const elements = { joy1Div: container, joystickStatus: status };
  for (const id of ["fwdBtn", "backBtn", "leftBtn", "rightBtn", "shutdownBtn", "resetGridBtn"]) {
    elements[id] = { dataset: {}, addEventListener() {} };
  }
  const sandbox = {
    console, atob, HB_INTERVAL_MS: 1000,
    fetch: (_url, options) => {
      requests.push(JSON.parse(options.body));
      if (requests.length === 1) return new Promise(resolve => { resolveFirst = resolve; });
      return Promise.resolve({ ok: true });
    },
    document: {
      documentElement: touch ? { ontouchstart: null } : {},
      getElementById: (id) => elements[id],
      createElement: () => canvas,
      addEventListener: (event, handler) => { documentHandlers[event] = handler; },
    },
    window: { addEventListener: (event, handler) => { windowHandlers[event] = handler; } },
    io: () => ({ on() {} }),
    setInterval() {},
  };
  vm.runInNewContext(controls + "\n" + joystick + "\n" + script[1], sandbox);

  const start = touch ? "touchstart" : "mousedown";
  const move = touch ? "touchmove" : "mousemove";
  const end = touch ? "touchend" : "mouseup";
  const event = (x, y) => touch
    ? { targetTouches: [{ target: canvas, clientX: x, clientY: y }] }
    : { clientX: x, clientY: y };
  documentHandlers[end]({});
  assert.equal(requests.length, 0);
  canvasHandlers[start](event(164, 70));
  assert.deepEqual(requests[0], { action: "joystick", x: 100, y: 100 });
  if (!queueRelease) {
    resolveFirst({ ok: true });
    await new Promise(resolve => setImmediate(resolve));
  }
  documentHandlers[move](event(60, 175));
  if (!queueRelease) await new Promise(resolve => setImmediate(resolve));
  if (cancel === "blur") windowHandlers.blur();
  else documentHandlers[cancel || end]({});
  if (repress) canvasHandlers[start](event(60, 175));

  if (queueRelease) resolveFirst({ ok: true });
  await new Promise(resolve => setImmediate(resolve));
  if (repress) {
    documentHandlers[end]({});
    await new Promise(resolve => setImmediate(resolve));
  }
  assert.deepEqual(requests, [
    { action: "joystick", x: 100, y: 100 },
    ...(!queueRelease ? [{ action: "joystick", x: -100, y: -100 }] : []),
    { action: "joystick", x: 0, y: 0 },
    ...(repress ? [
      { action: "joystick", x: -100, y: -100 },
      { action: "joystick", x: 0, y: 0 },
    ] : []),
  ]);
  assert.equal(status.textContent, "");
}

(async () => {
  await testJoystick(false);
  await testJoystick(true);
  await testJoystick(true, "touchcancel");
  await testJoystick(false, "blur");
  await testJoystick(false, null, false);
  await testJoystick(false, null, true, true);
  console.log("Joystick sends press and stop commands in order for mouse and touch");
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
