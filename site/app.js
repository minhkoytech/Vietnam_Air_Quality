const $ = (id) => document.getElementById(id);
const number = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 1 });
const tenth = new Intl.NumberFormat("vi-VN", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const whole = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 0 });
const signed = (v) => {
  const rounded = Math.round(v);
  return (rounded > 0 ? "+" : rounded < 0 ? "−" : "") + whole.format(Math.abs(rounded)) + "%";
};
const date = (iso) => iso.split("-").reverse().map(Number).join("/");
const month = (iso) => `${Number(iso.slice(5, 7))}/${iso.slice(0, 4)}`;
const CITY = {};

const [raw, outline] = await Promise.all(["data.json", "vietnam.json"].map(async (file) => (await fetch(file)).json()));
const data = Object.fromEntries(
  Object.entries(raw).filter(([, v]) => v.columns).map(([name, { columns, rows }]) => [
    name,
    rows.map((row) => Object.fromEntries(columns.map((column, i) => [column, row[i]]))),
  ]),
);
data.cities.forEach((c) => (CITY[c.city] = c.city_name));
const station = Object.fromEntries(data.stations.map((s) => [s.station_id, s]));

// ---------- small helpers ----------

function el(name, attributes = {}, ...children) {
  const svg = ["svg", "g", "path", "rect", "line", "circle", "text"].includes(name);
  const node = svg ? document.createElementNS("http://www.w3.org/2000/svg", name) : document.createElement(name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  node.append(...children);
  return node;
}

function svg(width, height, label) {
  return el("svg", { viewBox: `0 0 ${width} ${height}`, width, height, role: "img", "aria-label": label });
}

function legend(items, kind = "") {
  return el("div", { class: "legend" },
    ...items.map(([color, text]) => el("span", {}, el("i", { class: kind, style: `background:${color}` }), text)));
}

function table(headers, rows) {
  return el("details", {},
    el("summary", {}, "Xem dạng bảng"),
    el("div", { class: "table" },
      el("table", {},
        el("thead", {}, el("tr", {}, ...headers.map((h) => el("th", {}, h)))),
        el("tbody", {}, ...rows.map((row) => el("tr", {}, ...row.map((cell) => el("td", {}, String(cell)))))))));
}

const tip = $("tip");
function showTip(event, text) {
  tip.textContent = text;
  tip.hidden = false;
  const box = tip.getBoundingClientRect();
  tip.style.left = `${Math.max(8, Math.min(event.clientX + 14, innerWidth - box.width - 8))}px`;
  tip.style.top = `${event.clientY + 18 + box.height > innerHeight ? event.clientY - box.height - 12 : event.clientY + 18}px`;
}
// A finger tapping a chart sends no pointermove, only pointerdown.
for (const type of ["pointermove", "pointerdown"])
  document.addEventListener(type, (event) => {
    const target = event.target.closest?.("[data-tip]");
    if (target) showTip(event, target.dataset.tip);
    else if (!event.target.closest?.("[data-live]")) tip.hidden = true;
  });
document.addEventListener("pointerleave", () => (tip.hidden = true));
document.addEventListener("scroll", () => (tip.hidden = true), { passive: true });

const limitOn = (day, standard = "vietnam") =>
  data.limits.find((l) => l.standard === standard && l.valid_from <= day && day <= l.valid_to).daily_limit;

// An old page must not show a past day as a forecast, so compare with the reader's own date.
const today = new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Ho_Chi_Minh" });
const comingDays = (rows) => [...new Set(rows.map((row) => row.day))].filter((day) => day >= today).slice(0, 2);
const weekday = new Intl.DateTimeFormat("vi-VN", { weekday: "long", timeZone: "UTC" });
const named = (day) => `${weekday.format(new Date(day)).toLowerCase()} ${date(day).replace(/\/\d{4}$/, "")}`;
const capital = (text) => text[0].toUpperCase() + text.slice(1);

// Draws a chart at the width it really has, and again when that width changes.
function responsive(id, draw) {
  const figure = $(id);
  let drawn = 0;
  new ResizeObserver(() => {
    const width = Math.min(820, Math.floor(figure.clientWidth));
    if (width && width !== drawn) figure.replaceChildren(...draw((drawn = width)));
  }).observe(figure);
}

// ---------- hour of day ----------

{
  const series = ["hanoi", "hcmc"].map((city) => ({
    city, color: city === "hanoi" ? "var(--s1)" : "var(--s2)",
    points: data.hour_of_day.filter((p) => p.city === city),
  }));
  const by = (city, pick) => series.find((s) => s.city === city).points.reduce((a, b) => (pick(a.percent, b.percent) ? a : b));
  const [best, worst] = [by("hanoi", (a, b) => a <= b), by("hanoi", (a, b) => a >= b)];
  const rush = by("hcmc", (a, b) => a >= b);
  const early = series[0].points.filter((p) => p.hour_of_day >= 5 && p.hour_of_day <= 7);
  const earlyMean = early.reduce((sum, p) => sum + p.percent, 0) / early.length;

  $("hour-title").textContent = `Hà Nội: ${best.hour_of_day} giờ chiều sạch hơn ${worst.hour_of_day} giờ tối`.replace(/(\d+) giờ (chiều|tối)/g, (_, h, part) => `${h > 12 ? h - 12 : h} giờ ${part}`);
  $("hour-text").textContent =
    `So với trung bình cả ngày, bụi ở Hà Nội lúc ${best.hour_of_day} giờ thấp hơn ${whole.format(-best.percent)}%, ` +
    `lúc ${worst.hour_of_day} giờ cao hơn ${whole.format(worst.percent)}%. Từ 5 đến 7 giờ sáng vẫn cao hơn ${whole.format(earlyMean)}%, ` +
    `nên tập thể dục sáng sớm không phải là lúc sạch nhất. TP.HCM khác hẳn: cao nhất lúc ${rush.hour_of_day} giờ sáng, hơn trung bình ${whole.format(rush.percent)}%, nhưng số này chỉ dựa trên ${Math.max(...series[1].points.map((p) => p.stations))} trạm.`;

  responsive("hour-chart", (W) => {
    const H = W < 600 ? 240 : 300, L = 44, R = 62, T = 14, B = 30;
    const all = series.flatMap((s) => s.points.map((p) => p.percent));
    const low = Math.floor(Math.min(...all) / 10) * 10, high = Math.ceil(Math.max(...all) / 10) * 10;
    const x = (hour) => L + (hour / 23) * (W - L - R);
    const y = (v) => T + ((high - v) / (high - low)) * (H - T - B);
    const chart = svg(W, H, "Bụi mịn theo giờ trong ngày, so với trung bình ngày, ở Hà Nội và TP.HCM");
    for (let v = low; v <= high; v += 10) {
      chart.append(el("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: v === 0 ? "var(--ink-2)" : "var(--line)" }));
      chart.append(el("text", { x: L - 8, y: y(v) + 4, "text-anchor": "end" }, signed(v)));
    }
    for (let h = 0; h < 24; h += W < 600 ? 6 : 3) chart.append(el("text", { x: x(h), y: H - 8, "text-anchor": "middle" }, `${h}h`));
    for (const s of series) {
      const d = s.points.map((p, i) => `${i ? "L" : "M"}${x(p.hour_of_day).toFixed(1)},${y(p.percent).toFixed(1)}`).join("");
      chart.append(el("path", { d, fill: "none", stroke: s.color, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }));
      const last = s.points.at(-1);
      chart.append(el("circle", { cx: x(23), cy: y(last.percent), r: 4, fill: s.color, stroke: "var(--surface)", "stroke-width": 2 }));
      chart.append(el("text", { x: x(23) + 10, y: y(last.percent) + 4, class: "strong" }, CITY[s.city]));
    }
    const cross = el("line", { y1: T, y2: H - B, stroke: "var(--ink-2)", visibility: "hidden" });
    const hit = el("rect", { x: L, y: T, width: W - L - R, height: H - T - B, fill: "transparent", "data-live": "" });
    hit.addEventListener("pointermove", (event) => {
      const box = chart.getBoundingClientRect();
      const hour = Math.max(0, Math.min(23, Math.round((((event.clientX - box.left) / box.width) * W - L) / (W - L - R) * 23)));
      cross.setAttribute("x1", x(hour)); cross.setAttribute("x2", x(hour)); cross.setAttribute("visibility", "visible");
      showTip(event, `${hour} đến ${hour + 1} giờ\n` + series.map((s) => `${signed(s.points[hour].percent)} ${CITY[s.city]}`).join("\n"));
    });
    hit.addEventListener("pointerleave", () => { cross.setAttribute("visibility", "hidden"); tip.hidden = true; });
    chart.append(cross, hit);
    return [
      legend(series.map((s) => [s.color, `${CITY[s.city]} (${Math.max(...s.points.map((p) => p.stations))} trạm)`]), "line"),
      chart,
      table(["Giờ", ...series.map((s) => CITY[s.city])], series[0].points.map((p, i) => [`${p.hour_of_day}h`, ...series.map((s) => signed(s.points[i].percent))])),
    ];
  });
}

// ---------- map ----------

{
  const LAYERS = {
    pm25: { name: "Bụi mịn", unit: "µg/m³", ramp: "q", steps: [15, 30, 45, 75], top: "cao nhất ở" },
    temperature: { name: "Nhiệt độ", unit: "°C", ramp: "t", steps: [15, 20, 25, 30], top: "nóng nhất ở" },
    rain: { name: "Mưa", unit: "mm", ramp: "q", steps: [1, 5, 15, 50], top: "nhiều nhất ở" },
    wind: { name: "Gió", unit: "m/s", ramp: "q", steps: [1, 2, 4, 7], top: "mạnh nhất ở" },
  };
  const KEYS = Object.keys(LAYERS);
  // Where a label goes, so that it lands on the sea or outside the country.
  const LABELS = { "Hà Nội": "end", "Hải Phòng": "start", "Vinh": "start", "Đà Nẵng": "start", "Quy Nhơn": "start", "Buôn Ma Thuột": "end", "Nha Trang": "start", "TP.HCM": "end", "Cần Thơ": "end", "Hoàng Sa": "middle", "Trường Sa": "middle" };
  const WEST = 101.9, EAST = 113.1, SOUTH = 8.1, NORTH = 23.6, NARROW = Math.cos((16 * Math.PI) / 180);
  const days = comingDays(data.province_days);
  const byDay = (rows, id) => new Map(rows.map((row) => [`${row[id]}|${row.day}`, row]));
  const placeDay = byDay(data.place_days, "point_id"), provinceDay = byDay(data.province_days, "province_id");
  const province = Object.fromEntries(data.provinces.map((p) => [p.province_id, p]));
  const tell = (layer, value) => `${whole.format(value)} ${LAYERS[layer].unit}`.replace(" °", "°");
  const describe = (heading, values) => `${heading}\n${KEYS.map((key) => `${LAYERS[key].name} ${tell(key, values[key])}`).join("\n")}`;

  if (days.length) {
    const state = { layer: "pm25", day: days[0], place: data.places.find((p) => p.place === "Hà Nội"), width: 0 };
    const select = $("place");
    const full = (p) => (province[p.province_id].province === p.place ? p.place : `${p.place} (${province[p.province_id].province})`);
    select.append(...[...data.places].sort((a, b) => a.place.localeCompare(b.place, "vi")).map((p) => el("option", { value: p.point_id }, full(p))));
    select.addEventListener("change", () => update({ place: data.places.find((p) => p.point_id === Number(select.value)) }));
    const choose = (id, options, key) => $(id).append(...options.map(([value, text]) => {
      const button = el("button", { type: "button", "data-value": value }, text);
      button.addEventListener("click", () => update({ [key]: value }));
      return button;
    }));
    choose("map-layers", KEYS.map((key) => [key, LAYERS[key].name]), "layer");
    choose("map-days", days.map((day) => [day, capital(named(day))]), "day");

    const draw = () => {
      const layer = LAYERS[state.layer], W = state.width, scale = W / ((EAST - WEST) * NARROW), H = Math.round((NORTH - SOUTH) * scale);
      const x = (lon) => (lon - WEST) * NARROW * scale, y = (lat) => (NORTH - lat) * scale;
      const color = (v) => `var(--${layer.ramp}${layer.steps.filter((top) => v > top).length + 1})`;
      const chart = svg(W, H, `Bản đồ ${layer.name.toLowerCase()} theo tỉnh ở Việt Nam, ${named(state.day)}`);
      // Drawn after all provinces, because its neighbours would cover a border on the province itself.
      const mark = el("path", { class: "mark", visibility: "hidden" });
      const land = el("g");
      land.addEventListener("pointerleave", () => mark.setAttribute("visibility", "hidden"));
      for (const { province_id, rings } of outline) {
        const { province: name, merged_from } = province[province_id], values = provinceDay.get(`${province_id}|${state.day}`);
        const d = rings.map((ring) => `M${ring.map(([lon, lat]) => `${x(lon).toFixed(1)},${y(lat).toFixed(1)}`).join("L")}Z`).join("");
        const shape = el("path", { d, fill: color(values[state.layer]), "data-tip": describe(name + (merged_from ? `\ngồm ${merged_from} cũ` : ""), values) });
        shape.addEventListener("pointerenter", () => { mark.setAttribute("d", d); mark.setAttribute("visibility", "visible"); });
        shape.addEventListener("click", (event) => {
          const box = chart.getBoundingClientRect(), px = ((event.clientX - box.left) / box.width) * W, py = ((event.clientY - box.top) / box.height) * H;
          const away = (p) => Math.hypot(x(p.longitude) - px, y(p.latitude) - py);
          update({ place: data.places.filter((p) => p.province_id === province_id).reduce((a, b) => (away(b) < away(a) ? b : a)) });
        });
        land.append(shape);
      }
      chart.append(land, mark);
      for (const p of data.places.filter((p) => p.place in LABELS)) {
        const side = LABELS[p.place], px = x(p.longitude), py = y(p.latitude), island = side === "middle";
        if (island) {
          const values = placeDay.get(`${p.point_id}|${state.day}`);
          const dot = el("circle", { cx: px, cy: py, r: 6, fill: color(values[state.layer]), stroke: "var(--ink-2)", "stroke-width": 0.8, "data-tip": describe(full(p), values) });
          dot.addEventListener("click", () => update({ place: p }));
          chart.append(dot);
        } else chart.append(el("circle", { cx: px, cy: py, r: 2.5, fill: "var(--ink)", stroke: "var(--surface)", "pointer-events": "none" }));
        const gap = p === state.place ? 13 : 7; // the chosen place has a ring around it
        chart.append(el("text", { x: px + (side === "start" ? gap : side === "end" ? -gap : 0), y: py + (island ? -3 - gap : 4), "text-anchor": side }, p.place));
      }
      chart.append(el("circle", { cx: x(state.place.longitude), cy: y(state.place.latitude), r: 9, fill: "none", stroke: "var(--ink)", "stroke-width": 2, "pointer-events": "none" }));

      const key = layer.steps.map((top, i) => (i ? `${layer.steps[i - 1]} đến ${top}` : `đến ${top}`)).concat(`trên ${layer.steps.at(-1)}`);
      $("map-chart").replaceChildren(legend(key.map((text, i) => [`var(--${layer.ramp}${i + 1})`, (i ? text : `${text} ${layer.unit}`).replace(" °", "°")])), chart);
    };

    const update = (change) => {
      Object.assign(state, change);
      const { layer, day, place } = state;
      for (const button of $("map").querySelectorAll(".choices button")) button.setAttribute("aria-pressed", [layer, day].includes(button.dataset.value));
      select.value = place.point_id;
      const ranked = data.province_days.filter((row) => row.day === day).sort((a, b) => b[layer] - a[layer]);
      $("map-title").textContent = `${LAYERS[layer].name} ${named(day)}: ${LAYERS[layer].top} ${province[ranked[0].province_id].province}, ${tell(layer, ranked[0][layer])}`;
      $("place-values").replaceChildren(el("table", {},
        el("thead", {}, el("tr", {}, el("th", {}, place.place), ...days.map((d) => el("th", {}, capital(named(d)))))),
        el("tbody", {}, ...Object.entries({ pm25: "Bụi mịn", temperature: "Nhiệt độ cao nhất", rain: "Mưa cả ngày", wind: "Gió trung bình" })
          .map(([key, name]) => el("tr", {}, el("td", {}, name), ...days.map((d) => el("td", {}, tell(key, placeDay.get(`${place.point_id}|${d}`)[key]))))))));
      const open = $("map-table").querySelector("details")?.open ?? false;
      $("map-table").replaceChildren(table(["Tỉnh thành", "Bụi mịn (µg/m³)", "Nhiệt độ cao nhất (°C)", "Mưa (mm)", "Gió (m/s)"],
        ranked.map((row) => [province[row.province_id].province, ...KEYS.map((key) => number.format(row[key]))])));
      $("map-table").querySelector("details").open = open;
      if (state.width) draw();
    };

    $("map").hidden = false;
    update({});
    new ResizeObserver(() => {
      const width = Math.min(480, Math.floor($("map-chart").clientWidth));
      if (width && width !== state.width) { state.width = width; draw(); }
    }).observe($("map-chart"));
  }
}

// ---------- forecast ----------

{
  const days = comingDays(data.forecast);
  if (days.length) {
    const shown = data.forecast.filter((f) => days.includes(f.day));
    const first = shown.filter((f) => f.day === days[0]);
    const above = first.filter((f) => f.pm25 > f.vietnam_limit).length;
    const places = data.cities.filter((c) => shown.some((f) => station[f.station_id].city === c.city)).map((c) => c.city_name).join(" và ");
    const checks = data.forecast_check.filter((c) => c.is_useful);
    const total = (key) => checks.reduce((sum, c) => sum + c[key], 0);
    const mean = (key) => checks.reduce((sum, c) => sum + c[key] * c.station_days, 0) / total("station_days");

    $("forecast-title").textContent = `Dự báo ${named(days[0])}: ` + (above
      ? `${above} trên ${first.length} trạm ở ${places} dễ vượt chuẩn`
      : `${first.length} trạm ở ${places} đều dưới chuẩn`);
    $("forecast-text").textContent =
      `Trung bình ngày, µg/m³. Chấm là dự báo, dải nhạt là khoảng chứa số đo thật trong 8 trên 10 ngày cũ, vạch đứng là chuẩn Việt Nam.`;

    const max = Math.max(...shown.map((f) => Math.max(f.high, f.vietnam_limit))) * 1.02;
    const rows = el("div", { class: "rows" });
    for (const day of days) {
      rows.append(el("div", { class: "head" }, capital(named(day))));
      for (const f of shown.filter((f) => f.day === day)) {
        const range = `${whole.format(f.low)} đến ${whole.format(f.high)}`;
        rows.append(
          el("div", { class: "name" }, station[f.station_id].station_name),
          el("div", { class: "value" }, whole.format(f.pm25) + " ", el("small", {}, f.pm25 > f.vietnam_limit ? "▲ dễ vượt chuẩn" : "✓ dưới chuẩn")),
          el("div", { class: "bar", "data-tip": `${whole.format(f.pm25)} µg/m³\nKhoảng ${range}` },
            el("b", { class: "range", style: `left:${(100 * f.low) / max}%;width:${(100 * (f.high - f.low)) / max}%` }),
            el("i", { style: `left:${(100 * f.pm25) / max}%` }),
            el("u", { style: `left:${(100 * f.vietnam_limit) / max}%` })));
      }
    }
    $("forecast-chart").append(rows, table(["Ngày", "Trạm", "Dự báo", "Khoảng"],
      shown.map((f) => [capital(named(f.day)), station[f.station_id].station_name, whole.format(f.pm25), `${whole.format(f.low)} đến ${whole.format(f.high)}`])));

    const score = data.forecast_score[0];
    const left = data.forecast_check.filter((c) => !c.is_useful).map((c) => CITY[c.city]);
    // Real forecasts, as they were issued, once there are enough of them. Before that, the trial on past days.
    $("forecast-note").textContent =
      (score?.days >= 30
        ? `Chấm trên dự báo thật từ ngày ${date(score.first_day)} (${score.days} ngày): sai trung bình ${whole.format(score.forecast_error)} µg/m³, ` +
          `mô hình gốc sai ${whole.format(score.model_error)}, lấy trung bình 28 ngày gần nhất sai ${whole.format(score.recent_mean_error)}. ` +
          `Khi báo vượt chuẩn thì đúng ${whole.format((100 * score.warned_and_above) / score.warned)}%. `
        : `Thử lại trên ${whole.format(total("station_days"))} ngày-trạm cũ: sai trung bình ${whole.format(mean("forecast_error"))} µg/m³, mô hình gốc sai ${whole.format(mean("model_error"))}. ` +
          `Khi báo vượt chuẩn thì đúng ${whole.format((100 * total("warned_and_above")) / total("warned"))}%. `) +
      (left.length ? `Không có dự báo cho ${left.join(" và ")}, vì ở đó cách này chưa hơn việc lấy trung bình 28 ngày gần nhất.` : "");
    $("forecast").hidden = false;
  }
}

// ---------- latest ----------

{
  const newest = data.latest.reduce((a, b) => (a.day > b.day ? a : b)).day;
  const above = data.latest.filter((r) => r.pm25 > r.vietnam_limit).length;
  const limit = limitOn(newest);
  $("latest-title").textContent = above
    ? `Ngày ${date(newest)}: ${above} trên ${data.latest.length} trạm vượt chuẩn Việt Nam`
    : `Ngày ${date(newest)}: không trạm nào vượt chuẩn Việt Nam`;
  const who = limitOn(newest, "who");
  const aboveWho = data.latest.filter((r) => r.pm25 > who).length;
  $("latest-text").textContent =
    `Trung bình ngày, µg/m³. Vạch đứng là chuẩn Việt Nam, ${limit}. ` +
    `Số trạm cao hơn mức ${who} mà WHO khuyến nghị: ${aboveWho} trên ${data.latest.length}.`;
  const max = Math.max(limit * 1.25, ...data.latest.map((r) => r.pm25)) * 1.02;
  const rows = el("div", { class: "rows" });
  for (const city of data.cities.map((c) => c.city)) {
    const list = data.latest.filter((r) => station[r.station_id].city === city);
    if (!list.length) continue;
    rows.append(el("div", { class: "head" }, CITY[city]));
    for (const r of list) {
      const bad = r.pm25 > r.vietnam_limit;
      const late = r.day === newest ? "" : ` (${date(r.day)})`;
      rows.append(
        el("div", { class: "name" }, station[r.station_id].station_name + late),
        el("div", { class: "value" }, tenth.format(r.pm25) + " ", el("small", {}, bad ? "▲ vượt chuẩn" : "✓ trong chuẩn")),
        el("div", { class: "bar" },
          el("b", { style: `width:${(100 * r.pm25) / max}%;background:var(--s1)` }),
          el("u", { style: `left:${(100 * r.vietnam_limit) / max}%` })));
    }
  }
  $("latest-chart").append(rows);
}

// ---------- wind ----------

{
  const groups = data.wind;
  const ratio = (100 + groups[0].percent) / (100 + groups.at(-1).percent);
  $("wind-title").textContent = `Mùa đông Hà Nội: ngày lặng gió bụi gấp ${number.format(ratio)} lần ngày nhiều gió`;
  $("wind-text").textContent = `Các ngày từ tháng 11 đến tháng 3, chia thành bốn nhóm bằng nhau theo tốc độ gió. Mỗi ngày được so với trung bình tháng của chính trạm đó.`;
  responsive("wind-chart", (W) => {
    const rowH = 40, L = W < 600 ? 104 : 190, R = W < 600 ? 4 : 60, H = groups.length * rowH + 8;
    const reach = Math.max(...groups.map((g) => Math.abs(g.percent)));
    const zero = L + (W - L - R) / 2, scale = (W - L - R) / 2 / (reach * (W < 600 ? 1.55 : 1.15));
    const names = ["Lặng gió nhất", "Gió nhẹ", "Gió vừa", "Nhiều gió nhất"];
    const chart = svg(W, H, "Bụi mịn theo nhóm tốc độ gió so với trung bình tháng");
    groups.forEach((g, i) => {
      const y = i * rowH + 10, length = Math.abs(g.percent) * scale, right = g.percent >= 0;
      const x0 = zero, x1 = right ? zero + length : zero - length, r = Math.min(4, length), s = right ? 1 : -1;
      const d = `M${x0},${y}H${x1 - s * r}q${s * r},0 ${s * r},${r}v${20 - 2 * r}q0,${r} ${-s * r},${r}H${x0}z`;
      const range = `${number.format(g.from_ms)} đến ${number.format(g.to_ms)} m/s`;
      chart.append(
        el("text", { x: 0, y: y + 9, class: "strong" }, names[i]),
        el("text", { x: 0, y: y + 23 }, range),
        el("path", { d, fill: right ? "var(--warm)" : "var(--cool)", "data-tip": `${signed(g.percent)} so với trung bình tháng\n${names[i]}, ${range}\n${g.calendar_days} ngày` }),
        el("text", { x: x1 + s * 8, y: y + 14, class: "strong", "text-anchor": right ? "start" : "end" }, signed(g.percent)));
    });
    chart.append(el("line", { x1: zero, x2: zero, y1: 0, y2: H, stroke: "var(--ink-2)" }));
    return [chart, table(["Nhóm", "Gió (m/s)", "So với trung bình tháng", "Số ngày"],
      groups.map((g, i) => [names[i], `${number.format(g.from_ms)} đến ${number.format(g.to_ms)}`, signed(g.percent), g.calendar_days]))];
  });
}

// ---------- calendar ----------

{
  const STEPS = [[15, "đến 15"], [30, "15 đến 30"], [45, "30 đến 45"], [75, "45 đến 75"], [Infinity, "trên 75"]];
  const color = (v) => `var(--q${STEPS.findIndex(([top]) => v <= top) + 1})`;
  const byStation = Map.groupBy ? Map.groupBy(data.daily, (d) => d.station_id) : data.daily.reduce((m, d) => m.set(d.station_id, [...(m.get(d.station_id) ?? []), d]), new Map());
  const select = $("station");
  for (const { city } of data.cities) {
    const options = data.stations.filter((s) => s.city === city && byStation.has(s.station_id))
      .sort((a, b) => byStation.get(b.station_id).length - byStation.get(a.station_id).length)
      .map((s) => el("option", { value: s.station_id }, `${s.station_name} (${whole.format(byStation.get(s.station_id).length)} ngày)`));
    select.append(el("optgroup", { label: CITY[city] }, ...options));
  }

  function draw(id) {
    const days = byStation.get(Number(id));
    const value = new Map(days.map((d) => [d.day, d.pm25]));
    const bad = days.filter((d) => d.pm25 > limitOn(d.day)).length;
    $("calendar-text").textContent = `${whole.format(bad)} trong ${whole.format(days.length)} ngày đo được vượt chuẩn Việt Nam (${whole.format((100 * bad) / days.length)}%).`;
    const years = [...new Set(days.map((d) => d.day.slice(0, 4)))].sort().reverse();
    const cell = 12, step = 14, L = 36, T = 18, blockH = T + 7 * step + 12;
    const chart = svg(L + 54 * step, years.length * blockH, `Trung bình PM2.5 từng ngày của trạm ${station[id].station_name}`);
    years.forEach((year, row) => {
      const top = row * blockH, first = new Date(Date.UTC(year, 0, 1)), offset = (first.getUTCDay() + 6) % 7;
      chart.append(el("text", { x: 0, y: top + T + 4 * step, class: "strong" }, year));
      for (let t = new Date(first); t.getUTCFullYear() === Number(year); t.setUTCDate(t.getUTCDate() + 1)) {
        const index = Math.round((t - first) / 864e5) + offset, iso = t.toISOString().slice(0, 10), v = value.get(iso);
        const x = L + Math.floor(index / 7) * step, y = top + T + (index % 7) * step;
        if (t.getUTCDate() === 1) chart.append(el("text", { x: x + (index % 7 ? step : 0), y: top + T - 6 }, `T${t.getUTCMonth() + 1}`));
        const box = el("rect", { x, y, width: cell, height: cell, rx: 3, fill: v === undefined ? "var(--empty)" : color(v) });
        box.dataset.tip = v === undefined ? `${date(iso)}\nKhông đủ số đo` : `${number.format(v)} µg/m³\n${date(iso)}${v > limitOn(iso) ? "\nVượt chuẩn Việt Nam" : ""}`;
        chart.append(box);
      }
    });
    const months = [...days.reduce((m, d) => m.set(d.day.slice(0, 7), [...(m.get(d.day.slice(0, 7)) ?? []), d]), new Map())].reverse();
    $("calendar-chart").replaceChildren(
      legend([...STEPS.map(([, text], i) => [`var(--q${i + 1})`, `${text} µg/m³`]), ["var(--empty)", "không đủ số đo"]]),
      el("div", { class: "scroll" }, chart),
      table(["Tháng", "Trung bình (µg/m³)", "Số ngày", "Ngày vượt chuẩn"], months.map(([m, list]) =>
        [month(m), number.format(list.reduce((s, d) => s + d.pm25, 0) / list.length), list.length, list.filter((d) => d.pm25 > limitOn(d.day)).length])));
  }
  const recent = data.latest.map((r) => r.station_id).filter((id) => station[id].city === "hanoi");
  select.value = recent.sort((a, b) => byStation.get(b).length - byStation.get(a).length)[0] ?? data.daily[0].station_id;
  select.addEventListener("change", () => draw(select.value));
  draw(select.value);
}

// ---------- model ----------

{
  const rows = el("div", { class: "rows" });
  const facts = {};
  for (const m of data.model) {
    const warned = m.both_above + m.false_alarm, real = m.both_above + m.missed;
    facts[m.city] = { right: (100 * m.both_above) / warned, caught: (100 * m.both_above) / real, warned, real };
  }
  const line = (name, share, note) => [
    el("div", { class: "name" }, name),
    el("div", { class: "value" }, `${whole.format(share)}%`),
    el("div", { class: "bar", "data-tip": `${whole.format(share)}%\n${note}` },
      el("b", { style: "width:100%;background:var(--empty);border-radius:4px" }),
      el("b", { style: `width:${share}%;background:var(--s1)` }))];
  rows.append(el("div", { class: "head" }, "Khi mô hình báo vượt chuẩn, trạm xác nhận đúng"));
  for (const c of data.cities) rows.append(...line(c.city_name, facts[c.city].right, `${whole.format(facts[c.city].warned)} ngày-trạm mô hình báo vượt`));
  rows.append(el("div", { class: "head" }, "Trong các ngày vượt chuẩn thật, mô hình báo được"));
  for (const c of data.cities) rows.append(...line(c.city_name, facts[c.city].caught, `${whole.format(facts[c.city].real)} ngày-trạm vượt chuẩn thật`));
  $("model-title").textContent = `Mô hình toàn cầu báo động ở Hà Nội: đúng ${whole.format(facts.hanoi.right)}%`;
  $("model-text").textContent = "Mô hình CAMS miễn phí và phủ mọi nơi, nên có thể dùng ở chỗ không có trạm. Nhưng nó chia bản đồ thành ô 45 km, nên cả nội thành Hà Nội chỉ có một giá trị.";
  $("model-chart").append(rows);
}

// ---------- trust ----------

{
  const months = [...new Set(data.coverage.map((c) => c.month))].sort();
  const all = [];
  for (let [y, m] = months[0].split("-").map(Number); ; m === 12 ? (y++, (m = 1)) : m++) {
    all.push(`${y}-${String(m).padStart(2, "0")}`);
    if (all.at(-1) === months.at(-1)) break;
  }
  const at = new Map(data.coverage.map((c) => [`${c.station_id}|${c.month}`, c]));
  const usable = (m, city) => data.stations.filter((s) => s.city === city && (at.get(`${s.station_id}|${m}`)?.share ?? 0) >= 0.5 && at.get(`${s.station_id}|${m}`).peer_check !== "rejected").length;
  const peak = all.map((m) => [m, usable(m, "hanoi")]).reduce((a, b) => (b[1] > a[1] ? b : a));
  const full = all.at(-2);
  const rejected = data.coverage.filter((c) => c.peer_check === "rejected").length;
  $("trust-title").textContent = `Tháng ${month(full)} Hà Nội còn ${usable(full, "hanoi")} trạm dùng được, tháng ${month(peak[0])} có ${peak[1]}`;
  $("trust-text").textContent =
    `Vì các trạm lần lượt ngừng, trung bình chung của thành phố thay đổi theo việc trạm nào còn chạy. Trang này vì thế không kết luận Hà Nội đang sạch lên hay bẩn đi. ` +
    `Dấu × là ${rejected} tháng bị loại vì trạm vẫn gửi số nhưng không khớp với các trạm xung quanh.`;

  const L = 190, step = 12, cell = 10, rowH = 16, T = 22;
  const list = data.cities.flatMap(({ city }) => data.stations.filter((s) => s.city === city)
    .sort((a, b) => (a.last_month < b.last_month ? 1 : a.last_month > b.last_month ? -1 : a.first_month < b.first_month ? -1 : 1)));
  const chart = svg(L + all.length * step, T + list.length * rowH + 4, "Tỉ lệ giờ dùng được của từng trạm theo tháng");
  all.forEach((m, i) => { if (m.endsWith("-01")) chart.append(el("text", { x: L + i * step, y: 12 }, m.slice(0, 4))); });
  const shade = (share) => `var(--q${Math.min(5, Math.floor(share * 5) + 1)})`;
  list.forEach((s, row) => {
    const y = T + row * rowH;
    chart.append(el("text", { x: 0, y: y + 9 }, s.station_name + (s.city === "hcmc" ? " (HCM)" : "")));
    all.forEach((m, i) => {
      const c = at.get(`${s.station_id}|${m}`);
      if (!c) return;
      const x = L + i * step, out = c.peer_check === "rejected";
      const text = `${s.station_name}, ${month(m)}\n` + (out ? "Bị loại: không khớp trạm xung quanh" : `${whole.format(100 * c.share)}% số giờ dùng được`);
      chart.append(el("rect", { x, y, width: cell, height: cell, rx: 2, fill: out ? "var(--empty)" : shade(c.share), "data-tip": text }));
      if (out) chart.append(el("path", { d: `M${x + 2},${y + 2}l6,6m0,-6l-6,6`, stroke: "var(--ink)", "stroke-width": 1.5, "pointer-events": "none" }));
    });
  });
  $("trust-chart").append(
    legend([["var(--q1)", "dưới 20% số giờ"], ["var(--q3)", "40 đến 60%"], ["var(--q5)", "trên 80%"]]),
    el("div", { class: "scroll" }, chart),
    table(["Trạm", "Thành phố", "Từ", "Đến", "Số giờ dùng được", "Tháng bị loại"], list.map((s) =>
      [s.station_name, CITY[s.city], month(s.first_month), month(s.last_month), whole.format(s.used_hours ?? 0), s.rejected_months])));
}

// ---------- age of the data ----------

{
  const parts = new Intl.DateTimeFormat("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", day: "numeric", month: "numeric", hourCycle: "h23",
  });
  const time = (moment) => {
    const part = Object.fromEntries(parts.formatToParts(moment).map((p) => [p.type, p.value]));
    return `${part.hour}:${part.minute} ngày ${part.day}/${part.month}`;
  };
  // The newest reading is stamped at the end of its hour, so midnight still belongs to the day before.
  const measured = (moment) => `số đo ngày ${time(new Date(moment - 1000)).split(" ngày ")[1]}`;
  const loaded = (moment) => `tải lúc ${time(moment)}`;
  const about = {
    stations: ["Trạm đo (OpenAQ)", measured],
    forecast: ["Dự báo bụi mịn (CAMS)", (moment) => `bản dự báo của ${time(moment)}`],
    map: ["Bản đồ cả nước", loaded],
    cams: ["Mô hình bụi mịn những ngày cũ", loaded],
    weather: ["Thời tiết những ngày cũ", loaded],
  };
  const hoursOld = (iso) => (Date.now() - new Date(iso)) / 3_600_000;
  const sources = Object.keys(about).map((name) => data.sources.find((s) => s.source === name));
  const isLate = (s) => !s.newest_at || hoursOld(s.newest_at) > s.max_age_hours;
  const late = sources.filter(isLate).length;
  const updated = time(new Date(raw.generated_at));

  $("sources-title").textContent = late
    ? `${late} trên ${sources.length} nguồn dữ liệu đang chậm`
    : `Cả ${sources.length} nguồn dữ liệu đều đúng hạn`;
  const runs = data.scheduled_runs[0];
  $("sources-text").textContent =
    `Trang được dựng lại lúc ${updated}, giờ Việt Nam. ` +
    (runs.runs
      ? `Từ ${date(runs.first_day)} đến nay có ${runs.runs} lần chạy tự động, ${runs.failed} lần có lỗi, lần trễ nhất chậm ${number.format(runs.most_hours_late)} giờ so với lịch.`
      : "");
  $("sources-table").append(el("table", {},
    el("thead", {}, el("tr", {}, ...["Nguồn", "Mới nhất", "Tình trạng"].map((h) => el("th", {}, h)))),
    el("tbody", {}, ...sources.map((s) => el("tr", {},
      el("td", {}, about[s.source][0]),
      el("td", {}, s.newest_at ? about[s.source][1](new Date(s.newest_at)) : "chưa có"),
      el("td", {}, isLate(s) ? "▲ chậm" : "✓ đúng hạn"))))));

  if (hoursOld(raw.generated_at) > 36) {
    $("stale").textContent = `Trang này ngừng cập nhật từ ${updated}. Phần dự báo và bản đồ có thể cũ hoặc không hiện.`;
    $("stale").hidden = false;
  }
}

$("station-count").textContent = data.stations.length;
