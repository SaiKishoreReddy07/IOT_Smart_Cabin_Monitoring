let temperatureChart;
let sensorDashboardChart;

async function checkUser() {
  const response = await fetch("/api/me");

  if (!response.ok) {
    window.location.href = "/login.html";
    return;
  }

  const user = await response.json();

  if (user.role === "admin") {
    document.getElementById("adminButton").style.display = "inline-block";
  }
}

async function logout() {
  await fetch("/api/logout", { method: "POST" });
  window.location.href = "/login.html";
}

async function fetchLatestData() {
  const response = await fetch("/api/latest");
  const data = await response.json();

  if (!data) return;

  const setText = (id, value) => {
    const el = document.getElementById(id);
    if (el) el.innerText = value;
  };

  setText("temperature", data.temperature);
  setText("humidity", data.humidity);
  setText("motion", data.motion === 1 ? "Detected" : "No Motion");

  setText("safetyStatus", data.safety_status || "--");
  setText("lastUpdated", `Last updated: ${data.timestamp || "--"}`);

  setText(
    "modeBadge",
    data.mode === "driving" ? "Driving Mode" : "Parking Mode"
  );

  setText("airQuality", data.air_quality_status || "--");
  setText("gasStatus", data.gas_status || "--");

  updateSafetyCard(data.safety_status || "Safe");

  if (document.getElementById("airQualityValue")) {
    updateAirQualityCard(data);
  }

  if (document.getElementById("gasAlertCard")) {
    updateGasCard(data);
  }
}

function updateSafetyCard(status) {
  const card = document.getElementById("safetyCard");
  const statusText = document.getElementById("safetyStatus");

  card.classList.remove("safe-card", "warning-card", "danger-card");
  statusText.className = "status-text";

  if (status === "Safe") {
    card.classList.add("safe-card");
    statusText.classList.add("safe");
  } else if (status === "Warning") {
    card.classList.add("warning-card");
    statusText.classList.add("warning");
  } else {
    card.classList.add("danger-card");
    statusText.classList.add("danger");
  }
}
function updateAirQualityCard(data) {
  const valueElement = document.getElementById("airQualityValue");
  const statusElement = document.getElementById("airQuality");
  const indicator = document.getElementById("airQualityIndicator");
  const description = document.getElementById("airQualityDescription");

  if (!valueElement || !statusElement || !indicator) {
    console.log("Air quality elements missing");
    return;
  }

  const mqValue = Number(data.mq135 || 0);

  valueElement.innerText = mqValue;
  statusElement.innerText = data.air_quality_status || "--";

  const percent = Math.min((mqValue / 3000) * 100, 100);
  indicator.style.left = `${percent}%`;

  if (description) {
    if (data.air_quality_status === "Good") {
      description.innerText = `Air quality value is ${mqValue}, which is within the safe range.`;
    } else if (data.air_quality_status === "Moderate") {
      description.innerText = `Air quality value is ${mqValue}, which indicates moderate cabin air quality.`;
    } else if (data.air_quality_status === "Poor") {
      description.innerText = `Air quality value is ${mqValue}, which indicates poor cabin air quality.`;
    } else {
      description.innerText = "Air quality data is being monitored.";
    }
  }
}
function updateGasCard(data) {
  const gasCard = document.getElementById("gasAlertCard");
  const statusElement = document.getElementById("gasStatus");
  const description = document.getElementById("gasDescription");

  console.log("Gas card class:", gasCard.className, data.gas_status);
  gasCard.classList.remove("gas-safe", "gas-danger");

  if (data.gas_status === "Gas Leak Detected") {

    gasCard.classList.add("gas-danger");

    statusElement.innerText = "Danger";

    description.innerText =
      "Gas leakage detected inside the cabin. Immediate attention is required.";

  } else {

    gasCard.classList.add("gas-safe");

    statusElement.innerText = "No Gas Leak";

    description.innerText =
      "No gas leakage detected inside the cabin.";
  }
}
function updateSensorDashboardChart(readings) {
  const labels = readings.map(item => item.timestamp.split(" ")[1]);
  const temperatures = readings.map(item => Number(item.temperature));
  const humidities = readings.map(item => Number(item.humidity));
  const airQualityValues = readings.map(item => Number(item.mq135));

  if (!sensorDashboardChart) {
    const ctx = document.getElementById("sensorDashboardChart").getContext("2d");

    sensorDashboardChart = new Chart(ctx, {
      type: "line",
      data: {
        labels,
        datasets: [
          {
            label: "Temperature (°C)",
            data: temperatures,
            borderWidth: 2,
            tension: 0.35
          },
          {
            label: "Humidity (%)",
            data: humidities,
            borderWidth: 2,
            tension: 0.35
          },
          {
            label: "Air Quality",
            data: airQualityValues,
            borderWidth: 2,
            tension: 0.35
          }
        ]
      },
      options: {
        responsive: true,
        plugins: {
          legend: {
            position: "bottom"
          }
        },
        scales: {
          y: {
            beginAtZero: false
          }
        }
      }
    });
  } else {
    sensorDashboardChart.data.labels = labels;
    sensorDashboardChart.data.datasets[0].data = temperatures;
    sensorDashboardChart.data.datasets[1].data = humidities;
    sensorDashboardChart.data.datasets[2].data = airQualityValues;
    sensorDashboardChart.update();
  }
}
async function fetchEvents() {
  const response = await fetch("/api/events");
  const events = await response.json();

  document.getElementById("eventTable").innerHTML = events.map(event => `
    <tr>
      <td>${event.timestamp}</td>
      <td>${event.mode}</td>
      <td>${event.event_type}</td>
      <td>${event.severity}</td>
      <td>${event.message}</td>
    </tr>
  `).join("");
}

async function fetchReadingsForChart() {
  const response = await fetch("/api/readings");
  const readings = await response.json();

  const tempCanvas = document.getElementById("temperatureChart");

  if (tempCanvas) {
    const labels = readings.map(item => item.timestamp.split(" ")[1]);
    const temperatures = readings.map(item => item.temperature);

    if (!temperatureChart) {
      const ctx = tempCanvas.getContext("2d");

      temperatureChart = new Chart(ctx, {
        type: "line",
        data: {
          labels,
          datasets: [{
            label: "Temperature (°C)",
            data: temperatures,
            borderWidth: 2,
            tension: 0.35
          }]
        },
        options: {
          responsive: true,
          scales: {
            y: { beginAtZero: false }
          }
        }
      });
    } else {
      temperatureChart.data.labels = labels;
      temperatureChart.data.datasets[0].data = temperatures;
      temperatureChart.update();
    }
  }

  updateSensorDashboardChart(readings);
}

function appendChatMessage(role, text) {
  const chatBox = document.getElementById("chatBox");

  const messageDiv = document.createElement("div");
  messageDiv.className = `chat-message ${role}`;
  messageDiv.innerText = text;

  chatBox.appendChild(messageDiv);
  chatBox.scrollTop = chatBox.scrollHeight;
}

async function sendChatMessage() {
  const input = document.getElementById("chatInput");
  const message = input.value.trim();

  if (!message) return;

  appendChatMessage("user", message);
  input.value = "";

  appendChatMessage("assistant", "Thinking...");

  const chatBox = document.getElementById("chatBox");
  const thinkingMessage = chatBox.lastChild;

  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify({ message })
    });

    const data = await response.json();

    if (!response.ok) {
      thinkingMessage.innerText = data.error || "Something went wrong.";
      return;
    }

    thinkingMessage.innerText = data.reply;
  } catch (error) {
    thinkingMessage.innerText = "Unable to connect to the AI assistant.";
  }
}

function handleChatEnter(event) {
  if (event.key === "Enter") {
    sendChatMessage();
  }
}

function askQuickQuestion(question) {
  document.getElementById("chatInput").value = question;
  sendChatMessage();
}

async function loadSettings() {
  const response = await fetch("/api/settings");
  const settings = await response.json();

  document.getElementById("mode").value = settings.mode;
  document.getElementById("warningTemp").value = settings.warning_temp;
  document.getElementById("dangerTemp").value = settings.danger_temp;
  document.getElementById("mq135Warning").value = settings.mq135_warning;
  document.getElementById("mq135Danger").value = settings.mq135_danger;
  // document.getElementById("gasWarning").value = settings.gas_warning;
  // document.getElementById("gasDanger").value = settings.gas_danger;
}

async function saveSettings() {
  const warningTemp = Number(document.getElementById("warningTemp").value);
  const dangerTemp = Number(document.getElementById("dangerTemp").value);
  const mq135Warning = Number(document.getElementById("mq135Warning").value);
  const mq135Danger = Number(document.getElementById("mq135Danger").value);

  if (dangerTemp <= warningTemp) {
    alert("Danger temperature must be greater than warning temperature.");
    return;
  }

  if (mq135Danger <= mq135Warning) {
    alert("MQ135 danger threshold must be greater than warning threshold.");
    return;
  }

  const data = {
    mode: document.getElementById("mode").value,
    safe_temp: 30,
    warning_temp: warningTemp,
    danger_temp: dangerTemp,
    mq135_warning: mq135Warning,
    mq135_danger: mq135Danger
  };

  const response = await fetch("/api/settings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data)
  });

  const result = await response.json();

  if (!response.ok) {
    alert(result.error || "Failed to save settings.");
    return;
  }

  alert("Settings saved successfully.");
}

function refreshDashboard() {
  fetchLatestData();
  fetchEvents();
  fetchReadingsForChart();
}

checkUser();
loadSettings();
refreshDashboard();
setInterval(refreshDashboard, 1000);


