const get = (id) => document.getElementById(id);
const canvas = get("chart");
const context = canvas.getContext("2d");
const number = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 });
const timestamp = new Intl.DateTimeFormat("pt-BR", {
  timeZone: "America/Bahia", dateStyle: "short", timeStyle: "medium",
});
const chartTime = new Intl.DateTimeFormat("pt-BR", {
  timeZone: "America/Bahia", day: "2-digit", month: "2-digit",
  hour: "2-digit", minute: "2-digit", second: "2-digit",
});
const formatTemperature = (value) => number.format(value) + " °C";
const formatCount = (value, singular, plural) => number.format(value) + " " + (value === 1 ? singular : plural);
let history = [];
let activeRequest;

function drawChart() {
  if (!history.length) return;
  const { width, height } = canvas.getBoundingClientRect();
  const scale = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  context.setTransform(scale, 0, 0, scale, 0, 0);

  const temperatures = history.map((reading) => reading.temperature_c);
  const times = history.map((reading) => Date.parse(reading.time_utc));
  const min = Math.floor(Math.min(...temperatures) - 0.5);
  const max = Math.ceil(Math.max(...temperatures) + 0.5);
  const firstTime = Math.min(...times);
  const lastTime = Math.max(...times);
  const left = 36;
  const right = width - 10;
  const top = 13;
  const bottom = height - 28;
  context.font = "12px system-ui";
  context.fillStyle = "#a2b9bb";
  context.strokeStyle = "#2c4449";
  for (let step = 0; step <= 4; step++) {
    const y = top + (bottom - top) * step / 4;
    context.beginPath();
    context.moveTo(left, y);
    context.lineTo(right, y);
    context.stroke();
    context.fillText(number.format(max - (max - min) * step / 4), 0, y + 4, left - 4);
  }
  const firstLabel = chartTime.format(firstTime);
  const lastLabel = chartTime.format(lastTime);
  context.fillText(firstLabel, left, height - 6);
  if (firstLabel !== lastLabel && width > 255) {
    context.textAlign = "right";
    context.fillText(lastLabel, right, height - 6);
    context.textAlign = "left";
  }
  history.forEach((reading, index) => {
    const fraction = firstTime === lastTime ? 0.5 : (times[index] - firstTime) / (lastTime - firstTime);
    const x = left + fraction * (right - left);
    const y = top + (max - reading.temperature_c) / (max - min) * (bottom - top);
    context.fillStyle = reading.simulated ? "#f5c37a" : "#6de4c3";
    context.beginPath();
    context.arc(x, y, 3.5, 0, 2 * Math.PI);
    context.fill();
  });
}

function showLatest(source, reading) {
  get(source + "-value").textContent = reading ? formatTemperature(reading.temperature_c) : "—";
  get(source + "-time").textContent = reading
    ? timestamp.format(new Date(reading.time_utc))
    : source === "real" ? "Aguardando dados do sensor" : "Nenhuma simulação registrada";
}

function showHistory() {
  canvas.hidden = !history.length;
  get("table-wrap").hidden = !history.length;
  get("empty").hidden = Boolean(history.length);
  get("empty").textContent = "Nenhuma medição para a origem selecionada.";
  const rows = [...history].reverse().map((reading) => {
    const row = document.createElement("tr");
    row.insertCell().textContent = timestamp.format(new Date(reading.time_utc));
    row.insertCell().textContent = formatTemperature(reading.temperature_c);
    const source = row.insertCell();
    source.textContent = reading.simulated ? "Simulada" : "Real";
    source.className = reading.simulated ? "simulated" : "real";
    return row;
  });
  get("rows").replaceChildren(...rows);
  drawChart();
}

function showStatus(state, message) {
  const status = get("status");
  status.dataset.state = state;
  if (status.textContent !== message) status.textContent = message;
}

async function refresh() {
  activeRequest?.abort();
  const controller = new AbortController();
  activeRequest = controller;
  const deadline = setTimeout(() => controller.abort("timeout"), 12000);
  const source = get("source").value;
  try {
    const paths = [
      "/api/status",
      "/api/readings?limit=120&source=" + source,
      "/api/readings?limit=1&source=real",
      "/api/readings?limit=1&source=simulated",
    ];
    const [status, records, real, simulated] = await Promise.all(paths.map(async (path) => {
      const response = await fetch(path, { cache: "no-store", signal: controller.signal });
      if (!response.ok) throw new Error("Falha na consulta");
      return response.json();
    }));
    if (activeRequest !== controller) return;
    history = records;
    showLatest("real", real[0]);
    showLatest("simulated", simulated[0]);
    get("total").textContent = number.format(status.readings);
    get("counts").textContent = formatCount(status.real, "real", "reais") + " · " +
      formatCount(status.simulated, "simulada", "simuladas");
    showHistory();
    showStatus("online", "Servidor online");
  } catch {
    if (activeRequest !== controller) return;
    showStatus("offline", history.length ? "Sem conexão · exibindo dados anteriores" : "Sem conexão com o servidor");
    if (!history.length) get("empty").textContent = "Não foi possível carregar o histórico.";
  } finally {
    clearTimeout(deadline);
    if (activeRequest === controller) activeRequest = undefined;
  }
}

get("source").addEventListener("change", () => {
  history = [];
  showHistory();
  get("empty").textContent = "Carregando histórico…";
  refresh();
});
new ResizeObserver(drawChart).observe(canvas);
refresh();
setInterval(() => {
  if (!activeRequest) refresh();
}, 5000);
