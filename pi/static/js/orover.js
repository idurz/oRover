/*  o R o v e r  Object Recognition and Versatile Exploration Robot
     License      MIT License, Copyright (C) 2026 C v Kruijsdijk & P. Zengers
     Description  javascript library for oRover web interface
*/

const HB_STALE_MS    = HB_INTERVAL_MS * 1.2;
console.log("ohohRover JavaScript library loaded");
// Socket.IO client setup
const socket = io()

function asFixed(value, digits = 2, fallback = "--") {
  const n = Number(value);
  return Number.isFinite(n) ? n.toFixed(digits) : fallback;
}

const gridCanvas = document.getElementById("gridCanvas");
const gridContext = gridCanvas?.getContext("2d") || null;
let gridMap = { width: 0, 
                height: 0, 
                map: [], 
                bits_per_cell: 0, 
                resolution: 0, 
                origin_cell: 0, 
                heading_deg: 0 };
let gridRobot = [0, 0, 0];
let gridPoseVersion = 0;
const gridTrail = [];

let route = [];

function resizeGridCanvas() {
  if (!gridCanvas || !gridContext) return null;
  const dpr = window.devicePixelRatio || 1;
  const rect = gridCanvas.getBoundingClientRect();
  const width = Math.max(1, Math.round(rect.width * dpr));
  const height = Math.max(1, Math.round(rect.height * dpr));
  if (gridCanvas.width !== width || gridCanvas.height !== height) {
    gridCanvas.width = width;
    gridCanvas.height = height;
  }
  return { width, height };
} // resizeGridCanvas

function decodeGrid(data) {
  // Decode the occupancy grid from the server response and store it in the map object
  if (!data || typeof data.occupancy !== "string") {
    console.warn("Ignoring grid with missing occupancy data");
    return null;
  }

  const width = Number(data.width);
  const height = Number(data.height);
  const bitsPerCell = data.bits_per_cell ?? 2;
  const cellCount = width * height;
  if (!Number.isInteger(width) || !Number.isInteger(height) || width < 1 || height < 1 || !Number.isSafeInteger(cellCount)) {
    console.warn("Ignoring grid with invalid dimensions");
    return null;
  }

  if (bitsPerCell !== 2 && bitsPerCell !== 4) {
    console.warn("Ignoring grid with unsupported bits_per_cell:", bitsPerCell);
    return null;
  }

  let packed;
  try {
    packed = atob(data.occupancy);
  } catch (error) {
    console.warn("Ignoring grid with invalid base64 occupancy data", error);
    return null;
  }

  const cellsPerByte = 8 / bitsPerCell;
  if (packed.length !== Math.ceil(cellCount / cellsPerByte)) {
    console.warn("Ignoring grid with invalid packed occupancy length");
    return null;
  }

  const map = Array.from({ length: height }, () => Array(width).fill(0));
  const mask = (1 << bitsPerCell) - 1;
  for (let index = 0; index < cellCount; index++) {
    const byte = packed.charCodeAt(Math.floor(index / cellsPerByte));
    map[Math.floor(index / width)][index % width] = (byte >> ((index % cellsPerByte) * bitsPerCell)) & mask;
  }
  console.log("decodeGrid: map decoded");
  return map;
} // decodeGrid

function updateGrid(data) {
  // Received an update from the server and update the local grid state accordingly in gridMap
  console.log("updateGrid: ", data);
  const map = decodeGrid(data);
  if (!map) return false;
  gridMap = { width: Number(data.width), 
              height: Number(data.height), 
              map: map, 
              bits_per_cell: Number(data.bits_per_cell),
              resolution: Number(data.resolution_m),
              origin_cell: Number(data.origin_cell),
              heading_deg: Number(data.heading_deg)
            };
  return true;
} // updateGrid

function gridCellColor(value) {
  return ["#dce4ec", "#f6f8fb", "#17212b", "#2a9d8f", "#dc3545", "#ffc107"][Number(value) || 0];
} // gridCellColor

function renderGrid() {
  // use gridMap to render the occupancy grid
  console.log("Rendering grid");
  if (!gridCanvas || !gridContext) {
    console.log("Grid canvas or context not available");
    return;
  }
  const size = resizeGridCanvas();
  if (!size) {
    console.log("Failed to resize grid canvas");
    return;
  }

  const { width, height } = size;
  gridContext.clearRect(0, 0, width, height);
  const map = gridMap.map;
  if (!Array.isArray(map) || map.length === 0 || !Array.isArray(map[0])) {
    gridContext.fillStyle = "#f6f8fb";
    gridContext.fillRect(0, 0, width, height);
    gridContext.fillStyle = "#6c757d";
    gridContext.textAlign = "center";
    gridContext.textBaseline = "middle";
    gridContext.font = `${Math.max(14, Math.round(width * 0.025))}px Arial`;
    gridContext.fillText("Waiting for grid data…", width / 2, height / 2);
    document.getElementById("gridInfo").textContent = "No grid data yet.";
    return;
  }

  const rows = map.length;
  const cols = map[0].length;
  const cellWidth = width / rows;
  const cellHeight = height / cols;
  for (let row = 0; row < rows; row++) {
    for (let col = 0; col < cols; col++) {
      gridContext.fillStyle = gridCellColor(map[row][col]);
      gridContext.fillRect((rows - 1 - row) * cellWidth, (cols - 1 - col) * cellHeight, cellWidth, cellHeight);
    }
  }

  document.getElementById("gridInfo").textContent = `${rows} x ${cols} cells \nreal world ${(rows * gridMap.resolution).toFixed(2)}m x ${(cols * gridMap.resolution).toFixed(2)}m`;
} // renderGrid


/* 
   SOCKET.IO EVENT HANDLERS
   These listen for messages from the server and update the UI accordingly.
   Each handler corresponds to a specific message type emitted by the server.
*/

socket.on("connect", () => {
  console.log("Connected to server");
  //fetchGridData();
}); // socket connect


socket.on("disconnect", () => {
  console.log("Disconnected from server");
  const button = document.getElementById("shutdownBtn");
  if (button?.disabled) {
    document.getElementById("shutdownStatus").textContent =
      "Control connection closed. Confirm oRover has stopped before switching off power.";
  }
}); // socket disconnect


socket.on("heartbeat", (data) => {
  //console.log("heartbeat - Received:", data);
  const tbody = document.getElementById("heartbeat");
  const ts = typeof data.ts === "number"
    ? new Date(data.ts).toTimeString().slice(0, 8)
    : data.ts && data.ts.includes("T")
      ? data.ts.split("T")[1].substring(0, 8)
      : data.ts;
  let row = tbody.querySelector(`tr[data-name="${data.me}"]`);
  if (!row) {
    row = document.createElement("tr");
    row.dataset.name = data.me;
    row.innerHTML = `<td>${data.me}</td><td class="hb-ts"></td>`;
    tbody.appendChild(row);
  }
  const tsCell = row.querySelector(".hb-ts");
  tsCell.textContent = ts;
  tsCell.classList.remove("text-danger");
  row.dataset.lastSeen = Date.now();
}); // socket heartbeat


// socket.on("imu", (data) => {
//   console.log("imu - Received:", data); 
//   const wireKeys = ["L", "R", "r", "p", "y", "ax", "ay", "az", "gx", "gy", "gz", "mx", "my", "mz", "temp"];
//   const hasWireFields = wireKeys.some((key) => key in data);
//   const labels = hasWireFields
//     ? ["UGV r", "UGV p", "UGV y"]
//     : ["IMU heading", "IMU pitch", "IMU roll"];
//   document.getElementById("imuRLabel").textContent = labels[0];
//   document.getElementById("imuPLabel").textContent = labels[1];
//   document.getElementById("imuYLabel").textContent = labels[2];
//   document.getElementById("imuR").textContent = asFixed(hasWireFields ? data.r : data.h);
//   document.getElementById("imuP").textContent = asFixed(data.p);
//   document.getElementById("imuY").textContent = asFixed(hasWireFields ? data.y : data.r);
//   document.getElementById("leftSpeed").textContent = asFixed(hasWireFields ? data.L : data.left_speed);
//   document.getElementById("rightSpeed").textContent = asFixed(hasWireFields ? data.R : data.right_speed);
// }); // socket imu

socket.on("battery", (data) => {
  console.log("battery - Received:", data);
  lowVoltage = asFixed(data.low);
  shutdownVoltage = asFixed(data.shutdown);
  // change color based on voltage thresholds
  const voltageCell = document.getElementById("voltage");
  if (data.v <= data.shutdown) {
    voltageCell.classList.add("text-danger");
  } else if (data.v <= data.low) {
    voltageCell.classList.add("text-warning");
  } else {
    voltageCell.classList.remove("text-danger", "text-warning");
  } 
  document.getElementById("voltage").textContent = asFixed(data.v);
}); // socket battery

// socket.on("pose", (data) => {
//   console.log("pose - Received:", data);
//   if (!gridCanvas) return;
//   const preview = data?.grid?.preview;
//   const pose = data?.pose || data;
//   if (Array.isArray(preview) && preview.length > 0 && Array.isArray(preview[0])) gridMap = preview;
//   const resolution = Number(data?.grid?.resolution_m);
//   if (Number.isFinite(resolution) && resolution > 0) gridResolution = resolution;
//   const origin = Number(data?.grid?.origin_cell);
//   if (Number.isFinite(origin)) gridOriginCell = origin;
//   const robot = [pose?.x, pose?.y, pose?.h];
//   if (robot.every((value) => Number.isFinite(Number(value)))) {
//     gridRobot = robot.map(Number);
//     gridPoseVersion++;
//     const last = gridTrail[gridTrail.length - 1];
//     if (!last || last[0] !== gridRobot[0] || last[1] !== gridRobot[1]) gridTrail.push([gridRobot[0], gridRobot[1]]);
//   }
//   renderGrid();
// }); // socket pose

socket.on("grid", (data) => {
  console.log("socket on grid - Received");
  if (updateGrid(data)) 
      renderGrid();
}); // socket grid

window.addEventListener("resize", () => {
  if (gridCanvas) renderGrid();
}); // window resize

// Periodically mark timestamps red when no heartbeat received within interval * 1.2
setInterval(() => {
  const now = Date.now();
  document.querySelectorAll("#heartbeat tr[data-last-seen]").forEach(row => {
    const tsCell = row.querySelector(".hb-ts");
    const age = now - Number(row.dataset.lastSeen);
    tsCell.classList.toggle("text-danger", age > HB_STALE_MS);
  });
}, 1000); // heartbeat timestamp check

async function sendAction(action) {
  try {
    const res = await fetch('/control', {
      method: 'POST',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({action})
    });
    if (!res.ok) {
      const err = await res.json().catch(()=>({}));
      console.error('Control error', err);

    } else {
      // optionally update status immediately after action
      //updateStatus();
    }
  } catch (e) {
    console.error(e);
  }
} // sendAction

const joystickPending = [];
let joystickSending = false;

async function controlJoystick(stickData) {
  const centered = stickData.cardinalDirection === "C";
  const command = {
    action: "joystick",
    x: centered ? 0 : Number(stickData.x),
    y: centered ? 0 : Number(stickData.y),
  };
  const last = joystickPending[joystickPending.length - 1];
  if (last && (last.x !== 0 || last.y !== 0)) joystickPending.pop();
  joystickPending.push(command);
  if (joystickSending) return;

  joystickSending = true;
  const status = document.getElementById("joystickStatus");
  while (joystickPending.length) {
    const command = joystickPending.shift();
    try {
      const response = await fetch("/control", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(command),
      });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      status.textContent = "";
    } catch (error) {
      console.error("Joystick control failed:", error);
      status.textContent = "Joystick command failed; check the rover and connection.";
    }
  }
  joystickSending = false;
}

async function requestShutdown() {
  if (!window.confirm("This will stop oRover services but will not switch off power. Wait for this control panel to disconnect before manually switching off power. Continue?")) {
    return;
  }

  const button = document.getElementById("shutdownBtn");
  const status = document.getElementById("shutdownStatus");
  button.disabled = true;
  status.textContent = "Requesting graceful shutdown...";

  try {
    const response = await fetch("/control", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "shutdown" }),
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok || result.status !== "shutdown_requested") {
      throw new Error(result.error || `HTTP ${response.status}`);
    }
    status.textContent = "Shutdown requested. Wait for this panel to disconnect before switching off power.";
  } catch (error) {
    status.textContent = "Shutdown status unknown. Confirm oRover has stopped before switching off power.";
    console.error("Shutdown request failed or connection closed:", error);
  }
} // requestShutdown

async function resetNavigation() {
  if (!window.confirm("Clear the navigation grid and reset the position and heading?")) return;
  const status = document.getElementById("resetGridStatus");
  status.textContent = "Requesting reset...";
  try {
    const response = await fetch("/control", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "reset_navigation" }),
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    status.textContent = "Reset requested.";
  } catch (error) {
    console.error("Navigation reset request failed:", error);
    status.textContent = "Reset request failed; check the connection.";
  }
}

function addStep() {
  const distance = document.getElementById('afstandInput').value;
  const angle = document.getElementById('hoekInput').value;

  if (distance === '' || angle === '') return;

  route.push({ distance: Number(distance), angle: Number(angle) });

  const li = document.createElement('li');
  li.textContent = `Distance: ${distance}, Angle: ${angle}°`;
  document.getElementById('routeList').appendChild(li);

  document.getElementById('afstandInput').value = '';
  document.getElementById('hoekInput').value = '';
} // addStep

function askRouteFilename(actionLabel) {
  const name = prompt(`Enter filename to ${actionLabel} route:`, "commands.csv");
  if (name === null) {
    return null;
  }
  const trimmed = name.trim();
  if (!trimmed) {
    alert('Filename is required.');
    return null;
  }
  return trimmed;
} // askRouteFilename

async function saveRoute() {
  const filename = askRouteFilename('save');
  if (!filename) {
    return;
  }

  try {
    const res = await fetch('/route', {
      method: 'POST',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({ route, filename })
    });

    if (res.ok) {
      alert(`Route saved as ${filename}!`);
      route = [];
      document.getElementById('routeList').innerHTML = '';
    }
  } catch (e) {
    console.error(e);
  }
} // saveRoute

async function readRoute() {
  try {
    const res = await fetch('/route-files');
    const data = await res.json();
    const files = data.files || [];
    const list = document.getElementById('routeFileList');
    list.innerHTML = '';
    if (files.length === 0) {
      list.innerHTML = '<li class="list-group-item text-secondary">No route files found.</li>';
    } else {
      files.forEach(f => {
        const li = document.createElement('li');
        li.textContent = f;
        li.className = 'list-group-item list-group-item-action';
        li.addEventListener('click', () => loadRouteFile(f));
        list.appendChild(li);
      });
    }
    bootstrap.Modal.getOrCreateInstance(document.getElementById('routePickerOverlay')).show();
  } catch (e) {
    console.error(e);
    alert('Could not fetch route files.');
  }
} // readRoute

function closeRoutePicker() {
  bootstrap.Modal.getInstance(document.getElementById('routePickerOverlay'))?.hide();
} // closeRoutePicker

async function loadRouteFile(filename) {
  closeRoutePicker();
  try {
    const res = await fetch('/readroute', {
      method: 'POST',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({ filename })
    });
    if (res.ok) {
      alert(`Route "${filename}" loaded!`);
    } else {
      const err = await res.json().catch(() => ({}));
      alert(`Error loading route: ${err.error || res.statusText}`);
    }
  } catch (e) {
    console.error(e);
  }
} // loadRouteFile

function bindButton(buttonId) {
    const btn = document.getElementById(buttonId);
    const action = btn.dataset.action;
  let pressed = false;

  const stop = () => {
    if (!pressed) return;
    pressed = false;
    sendAction('stop');
  };

  btn.addEventListener("pointerdown", event => {
    event.preventDefault();
    if (pressed) return;
    pressed = true;
    btn.setPointerCapture(event.pointerId);
    sendAction(action);
  });
  btn.addEventListener("pointerup", stop);
  btn.addEventListener("pointercancel", stop);
  btn.addEventListener("lostpointercapture", stop);
} // bindButton

// Bind all buttons
["fwdBtn", "backBtn", "leftBtn", "rightBtn"].forEach(bindButton);
document.getElementById("shutdownBtn").addEventListener("click", requestShutdown);
document.getElementById("resetGridBtn").addEventListener("click", resetNavigation);