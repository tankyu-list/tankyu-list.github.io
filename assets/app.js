"use strict";

const REGION_ORDER = ["北海道", "東北", "関東", "中部", "関西", "中国", "四国",
  "九州", "沖縄", "オンライン", "全国", "各地", "未定"];
let items = [];

const $ = (id) => document.getElementById(id);

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

// データの URL は検証済みだが、表示時にも http(s) 以外は絶対にリンクにしない
// （javascript: などを埋め込まれても動かないようにする多重の守り）。
function safeUrl(u) {
  try {
    const url = new URL(String(u));
    return url.protocol === "https:" || url.protocol === "http:" ? url.href : null;
  } catch {
    return null;
  }
}

function fillSelect(id, values) {
  const sel = $(id);
  for (const v of values) {
    const opt = document.createElement("option");
    opt.value = v; opt.textContent = v;
    sel.appendChild(opt);
  }
}

function uniqSorted(values) {
  return [...new Set(values)].sort((a, b) => a.localeCompare(b, "ja"));
}

// 閲覧者の端末のタイムゾーンでの今日（toISOString は UTC なので使わない）
function localToday() {
  const d = new Date();
  return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") +
    "-" + String(d.getDate()).padStart(2, "0");
}

// 日付が無いものは後ろへ。過去の日付も後ろへ回す。
function dateKey(iso, today) {
  if (!iso) return "9999-99-99";
  return iso < today ? "9998-" + iso : iso;
}

function render() {
  const q = $("q").value.trim().toLowerCase();
  const region = $("region").value;
  const category = $("category").value;
  const field = $("field").value;
  const format = $("format").value;
  const sort = $("sort").value;

  let rows = items.filter((it) => {
    if (region && it.region !== region) return false;
    if (category && it.category !== category) return false;
    if (field && !it.fields.includes(field)) return false;
    if (format && !it.formats.includes(format)) return false;
    if (q) {
      const hay = [it.name, it.organizer, it.place, it.target, it.note,
        it.category, ...it.fields, ...it.formats].join(" ").toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  const today = localToday();
  const byDate = (key) => (a, b) =>
    dateKey(a[key], today).localeCompare(dateKey(b[key], today));
  rows.sort((a, b) => {
    if (sort === "deadline") return byDate("deadlineDate")(a, b);
    if (sort === "scale") return b.scaleRank - a.scaleRank || byDate("eventDate")(a, b);
    if (sort === "name") return a.name.localeCompare(b.name, "ja");
    return byDate("eventDate")(a, b);
  });

  $("count").textContent = rows.length + " 件を表示中（全 " + items.length + " 件）";
  $("rows").innerHTML = rows.map((it) => {
    const deadline = it.deadlineDate
      ? esc(it.deadlineText)
      : esc(it.deadlineText) + ' <span class="badge">未確定</span>';
    const big = it.bigAward
      ? '<span class="big-award">★ ' + esc(it.bigAward) + "</span><br>" : "";
    const url = safeUrl(it.url);
    const name = url
      ? '<a class="name" href="' + esc(url) + '" target="_blank" rel="noopener noreferrer">' +
        esc(it.name) + "</a>"
      : '<span class="name">' + esc(it.name) + "</span>";
    return "<tr>" +
      "<td>" + name +
        '<div class="sub">主催: ' + esc(it.organizer) + "<br>対象: " + esc(it.target) +
        (it.note ? "<br>" + esc(it.note) : "") + "</div></td>" +
      "<td>" + esc(it.category) + '<div class="sub">' + esc(it.fields.join("・")) + "</div></td>" +
      "<td>" + deadline + "</td>" +
      "<td>" + esc(it.eventText) + "</td>" +
      "<td>" + esc(it.place) + '<div class="sub">地方: ' + esc(it.region) +
        "／" + esc(it.mode) + "</div></td>" +
      "<td>" + esc(it.formats.join("・")) + "</td>" +
      "<td>" + big + esc(it.awards) + "</td>" +
      "<td>" + esc(it.fee) + '<div class="sub">規模: ' + esc(it.scaleText) + "</div></td>" +
      "</tr>";
  }).join("");
}

async function main() {
  // 毎回サーバーに更新の有無を確かめる（GitHub Pages は10分キャッシュさせる
  // ため、そのままだと更新直後に古いデータが表示されることがある）。
  // 変わっていなければ 304 が返るだけなので通信量はほとんど増えない。
  const res = await fetch("data/opportunities.json", { cache: "no-cache" });
  if (!res.ok) throw new Error("data/opportunities.json を読み込めませんでした");
  const doc = await res.json();
  items = doc.items;
  $("meta").textContent = "全 " + items.length + " 件／データ更新日: " + doc.updatedAt;
  fillSelect("region", REGION_ORDER.filter((r) => items.some((it) => it.region === r)));
  fillSelect("category", uniqSorted(items.map((it) => it.category)));
  fillSelect("field", uniqSorted(items.flatMap((it) => it.fields)));
  fillSelect("format", uniqSorted(items.flatMap((it) => it.formats)));
  for (const id of ["q", "region", "category", "field", "format", "sort"]) {
    $(id).addEventListener("input", render);
    $(id).addEventListener("change", render);
  }
  render();
}

main().catch((e) => { $("count").textContent = "読み込みエラー: " + e.message; });
