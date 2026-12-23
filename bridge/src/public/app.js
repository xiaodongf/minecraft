'use strict';

const state = {
  minecraft: null,
  bots: new Map(),
  chatLog: [],
};

const elServerInfo = document.getElementById('server-info');
const elConnBadge = document.getElementById('conn-badge');
const elBotCount = document.getElementById('bot-count');
const elBotsContainer = document.getElementById('bots-container');
const elChatLog = document.getElementById('chat-log');
const elChatSelect = document.getElementById('chat-bot-select');
const elChatInput = document.getElementById('chat-input');
const elChatForm = document.getElementById('chat-form');
const elStopAll = document.getElementById('stop-all-btn');
const radarCanvas = document.getElementById('radar-canvas');
const radarCtx = radarCanvas.getContext('2d');

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function renderHeader() {
  if (state.minecraft) {
    elServerInfo.textContent = `Minecraft ${state.minecraft.version} • ${state.minecraft.host}:${state.minecraft.port} • Whitelist Active`;
  }
}

function renderBots() {
  const bots = Array.from(state.bots.values());
  elBotCount.textContent = String(bots.length);

  // Sync chat bot selector while keeping previous selection
  const prevSelected = elChatSelect.value;
  elChatSelect.innerHTML = '';
  if (bots.length === 0) {
    const opt = document.createElement('option');
    opt.value = '';
    opt.textContent = '(no bots)';
    elChatSelect.appendChild(opt);
  } else {
    for (const b of bots) {
      const opt = document.createElement('option');
      opt.value = b.username;
      opt.textContent = b.username;
      elChatSelect.appendChild(opt);
    }
    if (bots.some((b) => b.username === prevSelected)) {
      elChatSelect.value = prevSelected;
    }
  }

  if (bots.length === 0) {
    elBotsContainer.innerHTML = `
      <div class="empty-state">
        No bots connected right now.<br />
        Run <code>.venv/bin/python bots/templates/01_hello_bot.py</code> to launch one!
      </div>
    `;
    renderRadar();
    return;
  }

  const hostName = window.location.hostname || '127.0.0.1';
  elBotsContainer.innerHTML = bots
    .map((b) => {
      const hpPct = Math.max(0, Math.min(100, ((b.health ?? 20) / 20) * 100));
      const foodPct = Math.max(0, Math.min(100, ((b.food ?? 20) / 20) * 100));
      const posText = b.position
        ? `X: ${b.position.x}  Y: ${b.position.y}  Z: ${b.position.z}`
        : 'Spawning...';
      const invHtml =
        b.inventory && b.inventory.length > 0
          ? b.inventory
              .slice(0, 8)
              .map((i) => `<span class="chip">${escapeHtml(i.name)} ×${i.count}</span>`)
              .join('')
          : '<span class="chip">Inventory empty</span>';
      const viewerBtn = b.viewerPort
        ? `<a class="btn btn-secondary" href="http://${escapeHtml(hostName)}:${b.viewerPort}" target="_blank" rel="noopener">3D View</a>`
        : '';

      return `
        <div class="bot-card">
          <div class="bot-head">
            <div>
              <span class="bot-name">${escapeHtml(b.username)}</span>
              <span class="bot-task">${escapeHtml(b.task || 'Idle')}</span>
            </div>
            <div class="bot-actions">
              ${viewerBtn}
              <button class="btn btn-danger" style="padding:5px 10px;font-size:0.78rem" data-stop="${escapeHtml(b.username)}">Stop</button>
            </div>
          </div>
          <div class="bars">
            <div>
              <div class="bar-label"><span>Health</span><span>${b.health ?? 20}/20</span></div>
              <div class="bar-track"><div class="bar-fill bar-hp" style="width:${hpPct}%"></div></div>
            </div>
            <div>
              <div class="bar-label"><span>Hunger</span><span>${b.food ?? 20}/20</span></div>
              <div class="bar-track"><div class="bar-fill bar-food" style="width:${foodPct}%"></div></div>
            </div>
          </div>
          <div class="meta-row">
            <span>${posText}</span>
            <span>Mode: ${escapeHtml(b.gameMode || 'survival')}</span>
          </div>
          <div class="inv-chips">${invHtml}</div>
        </div>
      `;
    })
    .join('');

  elBotsContainer.querySelectorAll('button[data-stop]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const name = btn.getAttribute('data-stop');
      await fetch(`/api/bots/${encodeURIComponent(name)}/stop`, { method: 'POST' });
    });
  });

  renderRadar();
}

function renderChat() {
  elChatLog.innerHTML = state.chatLog
    .map((item) => {
      const t = new Date(item.time).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
      return `<div class="chat-line"><span class="chat-time">${t}</span><span class="chat-user">&lt;${escapeHtml(item.username)}&gt;</span>${escapeHtml(item.message)}</div>`;
    })
    .join('');
  elChatLog.scrollTop = elChatLog.scrollHeight;
}

function renderRadar() {
  const w = radarCanvas.width;
  const h = radarCanvas.height;
  const cx = w / 2;
  const cy = h / 2;

  radarCtx.clearRect(0, 0, w, h);

  // Radar rings
  radarCtx.strokeStyle = '#1e293b';
  radarCtx.lineWidth = 1;
  for (const r of [40, 80, 120, 150]) {
    radarCtx.beginPath();
    radarCtx.arc(cx, cy, r, 0, Math.PI * 2);
    radarCtx.stroke();
  }
  radarCtx.beginPath();
  radarCtx.moveTo(cx, 0);
  radarCtx.lineTo(cx, h);
  radarCtx.moveTo(0, cy);
  radarCtx.lineTo(w, cy);
  radarCtx.stroke();

  const bots = Array.from(state.bots.values()).filter((b) => b.position);
  if (bots.length === 0) {
    radarCtx.fillStyle = '#64748b';
    radarCtx.font = '13px system-ui';
    radarCtx.textAlign = 'center';
    radarCtx.fillText('Waiting for a bot to spawn...', cx, cy - 8);
    return;
  }

  const origin = bots[0].position;
  const scale = 4.0; // pixels per Minecraft block

  const drawPoint = (x, z, color, label, radius = 5) => {
    const px = cx + (x - origin.x) * scale;
    const py = cy + (z - origin.z) * scale;
    if (px < -10 || px > w + 10 || py < -10 || py > h + 10) return;
    radarCtx.fillStyle = color;
    radarCtx.beginPath();
    radarCtx.arc(px, py, radius, 0, Math.PI * 2);
    radarCtx.fill();
    if (label) {
      radarCtx.fillStyle = '#e2e8f0';
      radarCtx.font = '11px system-ui';
      radarCtx.textAlign = 'left';
      radarCtx.fillText(label, px + 7, py + 4);
    }
  };

  // Mobs from primary bot's view
  for (const mob of bots[0].nearbyMobs || []) {
    if (!mob.position) continue;
    drawPoint(mob.position.x, mob.position.z, mob.hostile ? '#ef4444' : '#f59e0b', mob.name, 4);
  }

  // Players
  const botNames = new Set(bots.map((b) => b.username));
  for (const p of bots[0].nearbyPlayers || []) {
    if (!p.position || botNames.has(p.name)) continue;
    drawPoint(p.position.x, p.position.z, '#38bdf8', p.name, 5);
  }

  // Bots
  for (const b of bots) {
    drawPoint(b.position.x, b.position.z, '#22c55e', b.username, 6);
  }
}

elStopAll.addEventListener('click', async () => {
  await fetch('/api/bots/stop-all', { method: 'POST' });
});

elChatForm.addEventListener('submit', async (ev) => {
  ev.preventDefault();
  const botName = elChatSelect.value;
  const message = elChatInput.value.trim();
  if (!botName || !message) return;
  elChatInput.value = '';
  await fetch(`/api/bots/${encodeURIComponent(botName)}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message }),
  });
});

function connectWs() {
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  const ws = new WebSocket(`${proto}//${window.location.host}/dashboard-ws`);

  ws.onopen = () => {
    elConnBadge.textContent = 'Live';
    elConnBadge.className = 'badge badge-ok';
  };

  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.type === 'snapshot') {
      state.minecraft = msg.data.minecraft;
      state.bots.clear();
      for (const b of msg.data.bots || []) state.bots.set(b.username, b);
      state.chatLog = msg.data.chatLog || [];
      renderHeader();
      renderBots();
      renderChat();
    } else if (msg.type === 'bots_changed') {
      state.bots.clear();
      for (const b of msg.data || []) state.bots.set(b.username, b);
      renderBots();
    } else if (msg.type === 'bot_state') {
      state.bots.set(msg.data.username, msg.data);
      renderBots();
    } else if (msg.type === 'chat') {
      state.chatLog.push(msg.data);
      if (state.chatLog.length > 80) state.chatLog.shift();
      renderChat();
    }
  };

  ws.onclose = () => {
    elConnBadge.textContent = 'Reconnecting...';
    elConnBadge.className = 'badge badge-warn';
    setTimeout(connectWs, 2000);
  };
}

connectWs();
