"use strict";

const $ = id => document.getElementById(id);
const demo = JSON.parse($("initial").textContent);
const pageSize = 50;
const compact = matchMedia("(max-width: 1050px)");
const count = number => number.toLocaleString("en-US");
const recordID = row => "#" + String(row[0]).padStart(4, "0");
// Each row starts with the original record ID and prediction, followed by the features.
const feature = name => demo.features.indexOf(name) + 2;
const port = feature("Destination Port");
const duration = feature("Flow Duration");
const forward = feature("Total Fwd Packets");
const backward = feature("Total Backward Packets");
const short = value => value.toLocaleString("en-US", {maximumFractionDigits: 4});
function elapsed(us) {
  if (us < 1000) return short(us) + " µs";
  if (us < 1e6) return short(us / 1000) + " ms";
  return short(us / 1e6) + " s";
}

const groups = [
  ["time", "Timing & rates", [
    ["Flow Duration", "Duration", elapsed], ["Flow IAT Mean", "Mean interval", elapsed],
    ["Flow Bytes/s", "Bytes / sec"], ["Flow Packets/s", "Packets / sec"]
  ]],
  ["packets", "Packet statistics", [
    ["Total Fwd Packets", "Forward packets"], ["Total Backward Packets", "Backward packets"],
    ["Total Length of Fwd Packets", "Forward bytes"], ["Total Length of Bwd Packets", "Backward bytes"],
    ["Fwd Packet Length Max", "Max forward size", n => short(n) + " B"],
    ["Bwd Packet Length Max", "Max backward size", n => short(n) + " B"]
  ]],
  ["tcp", "Connection", [
    ["Destination Port", "Destination port", String], ["Init_Win_bytes_forward", "Initial window", n => n === -1 ? "N/A (−1)" : short(n)],
    ["SYN Flag Count", "SYN flags"], ["ACK Flag Count", "ACK flags"]
  ]]
];

let active = demo;
let imported = null;
let mode = "all";
let matches = [];
let page = 0;
let selected = null;
let retryFile = null;
let busy = false;

function badge(element, label) {
  element.className = "prediction " + (label ? "attack" : "normal");
  element.textContent = label ? "Attack" : "Normal";
}
function pair(list, key, value, title) {
  const name = document.createElement("dt");
  const data = document.createElement("dd");
  name.textContent = key;
  data.textContent = value;
  if (title) name.title = title;
  list.append(name, data);
}

function inspect(row, expand = false) {
  selected = row;
  for (const button of $("rows").children) {
    button.setAttribute("aria-pressed", String(Boolean(row && +button.dataset.record === row[0])));
  }
  $("overview").hidden = !row;
  $("unselected").hidden = Boolean(row);
  $("expand").disabled = !row;
  if (!row) return;
  for (const header of document.querySelectorAll(".detail-id")) {
    header.querySelector("strong").textContent = recordID(row);
    badge(header.querySelector(".prediction"), row[1]);
  }
  $("groups").replaceChildren();
  for (const [icon, heading, fields] of groups) {
    const section = document.createElement("section");
    // Both strings are fixed UI labels. File content is only assigned via textContent.
    section.innerHTML = '<h3><svg class="icon" aria-hidden="true"><use href="#i-' + icon +
      '"/></svg>' + heading + '</h3><dl></dl>';
    for (const [name, text, format = short] of fields) {
      const value = row[feature(name)];
      pair(section.lastChild, text, format(value), name + " = " + value);
    }
    $("groups").append(section);
  }
  $("inspector").scrollTop = 0;
  if (expand) {
    $("exact").replaceChildren();
    demo.features.forEach((key, i) => pair($("exact"), key, row[i + 2]));
    modal("record", "Record details");
  }
}

function renderPage() {
  const start = page * pageSize;
  const visible = matches.slice(start, start + pageSize);
  const fragment = document.createDocumentFragment();
  for (const row of visible) {
    const button = $("row-template").content.firstElementChild.cloneNode(true);
    button.dataset.record = row[0];
    if (row[1]) button.dataset.alertRecord = row[0];
    button.querySelector(".number").textContent = recordID(row);
    badge(button.querySelector(".prediction"), row[1]);
    button.querySelector(".port").textContent = row[port];
    button.querySelector(".packets").textContent = short(row[forward] + row[backward]);
    button.querySelector(".duration").textContent = elapsed(row[duration]);
    button.addEventListener("click", () => inspect(row, compact.matches || selected === row));
    fragment.append(button);
  }
  $("rows").replaceChildren(fragment);
  $("rows").scrollTop = 0;
  $("empty").hidden = visible.length > 0;
  const range = count(start + 1) + "–" + count(start + visible.length);
  $("range").textContent = matches.length === 1 ? "1 record" :
    (matches.length > pageSize ? range + " of " : "") + count(matches.length) + " records";
  $("previous").disabled = !page;
  $("next-page").disabled = start + visible.length >= matches.length;
  const last = Math.ceil(matches.length / pageSize);
  $("pager").hidden = last === 0;
  $("page").value = page + 1;
  $("page").size = String(last).length;
  $("page").disabled = last <= 1;
  $("pages").textContent = " / " + count(last);
  inspect(visible[0]);
}
function filter(nextMode = mode) {
  mode = nextMode;
  const query = $("search").value.trim().replace(/^#/, "");
  const id = /^\d+$/.test(query) ? Number(query) : NaN;
  let rows = active.rows;
  if (query) {
    const match = rows.find(row => row[0] === id);
    rows = match ? [match] : [];
  }
  matches = mode === "all" ? rows : rows.filter(row => row[1] === Number(mode));
  for (const item of document.querySelectorAll("[data-filter]")) {
    item.setAttribute("aria-pressed", String(item.dataset.filter === mode));
  }
  $("list-title").textContent = {all: "Flow records", 0: "Normal traffic", 1: "Attack alerts"}[mode];
  page = 0;
  renderPage();
}
function notice(text = "", canSkip = false) {
  $("message").textContent = text;
  $("skip").hidden = !canSkip;
  $("notice").hidden = !text;
  $("dismiss").hidden = busy;
}
function showFile(file) {
  active = file;
  const attacks = file.rows.reduce((sum, row) => sum + row[1], 0);
  $("source").textContent = file.source;
  $("source").title = file.source;
  $("total-count").textContent = count(file.rows.length);
  $("normal-count").textContent = count(file.rows.length - attacks);
  $("attack-count").textContent = count(attacks);
  $("demo").setAttribute("aria-pressed", String(file === demo));
  $("imported").hidden = !imported;
  $("imported").setAttribute("aria-pressed", String(file === imported));
  if (imported) {
    $("imported").querySelector("span").textContent = imported.source;
    $("imported").title = imported.source;
  }
  const info = [];
  if (file.skipped) info.push(count(file.skipped) + " invalid rows skipped. Original IDs kept.");
  if (file.extra) info.push("Only the 14 model inputs were used. Extra columns were ignored.");
  $("file-info").textContent = info.join(" ");
  $("file-info").hidden = !info.length;
  $("search").value = "";
  filter("all");
  retryFile = null;
  notice(file.error);
}

async function openFile(file, skip = false) {
  if (busy || !file) return;
  retryFile = null;
  if (!/\.csv$/i.test(file.name)) return notice("Choose a CSV file ending in .csv.");
  if (file.size > demo.limit * 1024 ** 2) return notice("Choose a CSV up to " + demo.limit + " MiB.");
  if (!file.size) return notice("The selected file is empty.");
  busy = true;
  $("upload").disabled = $("demo").disabled = $("imported").disabled = true;
  notice("Analyzing " + file.name + " on this computer…");
  try {
    const response = await fetch(skip ? "/analyze?skip_invalid=1" : "/analyze", {
      method: "POST", headers: {"Content-Type": "text/csv", "X-Local-Import": "1"}, body: file
    });
    const result = await response.json();
    if (!response.ok) {
      if (result.canSkip) retryFile = file;
      notice(file.name + " — " + result.error, result.canSkip);
      return;
    }
    imported = {...result, source: file.name};
    showFile(imported);
  } catch {
    notice("Could not read the result. Check the CSV and the local Flask server.");
  } finally {
    busy = false;
    $("upload").disabled = $("demo").disabled = $("imported").disabled = false;
    $("dismiss").hidden = false;
  }
}
function modal(view, title) {
  $("modal-title").textContent = title;
  for (const section of $("modal").querySelectorAll("section")) section.hidden = section.id !== "view-" + view;
  $("modal").showModal();
  $("modal").scrollTop = 0;
}

$("help-open").onclick = () => modal("help", "CSV format");
$("model-open").onclick = () => modal("model", "Model details");
$("close").onclick = () => $("modal").close();
$("expand").onclick = () => inspect(selected, true);
$("download-template").onclick = () => {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([demo.features.join(",") + "\r\n"], {type: "text/csv"}));
  a.download = "FlowLens-template.csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
};
$("upload").onclick = () => $("csv-file").click();
$("csv-file").onchange = event => {
  openFile(event.target.files[0]);
  event.target.value = "";
};
$("skip").onclick = () => openFile(retryFile, true);
$("dismiss").onclick = () => { retryFile = null; notice(); };
$("demo").onclick = () => showFile(demo);
$("imported").onclick = () => showFile(imported);
$("search").oninput = () => filter();
$("page").onchange = () => {
  const target = Number($("page").value);
  if (Number.isInteger(target) && target > 0 && target <= Math.ceil(matches.length / pageSize)) {
    page = target - 1;
    renderPage();
  } else {
    $("page").value = page + 1;
  }
};
$("page").onfocus = () => $("page").select();
$("page").onkeydown = event => { if (event.key === "Enter") event.target.blur(); };
$("previous").onclick = () => { if (page > 0) { page--; renderPage(); } };
$("next-page").onclick = () => { if ((page + 1) * pageSize < matches.length) { page++; renderPage(); } };
$("clear").onclick = () => { $("search").value = ""; filter("all"); };
for (const item of document.querySelectorAll("[data-filter]")) {
  item.onclick = () => {
    $("search").value = "";
    filter(item.dataset.filter);
  };
}
document.addEventListener("dragover", event => {
  if (!event.dataTransfer.types.includes("Files")) return;
  event.preventDefault();
  if (!busy && !$("modal").open) $("drop").hidden = false;
});
document.addEventListener("dragleave", event => { if (!event.relatedTarget) $("drop").hidden = true; });
document.addEventListener("drop", event => {
  event.preventDefault();
  $("drop").hidden = true;
  if ($("modal").open || busy) return;
  if (event.dataTransfer.files.length !== 1) return notice("Choose one CSV at a time.");
  openFile(event.dataTransfer.files[0]);
});
showFile(demo);
