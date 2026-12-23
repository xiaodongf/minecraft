'use strict';

const http = require('http');
const os = require('os');
const path = require('path');
const express = require('express');
const { WebSocketServer, WebSocket } = require('ws');
const dotenv = require('dotenv');

// Load root .env if present
dotenv.config({ path: path.resolve(__dirname, '../../.env') });

const { BotManager } = require('./botManager');

const BRIDGE_HOST = process.env.BRIDGE_HOST || '0.0.0.0';
const BRIDGE_PORT = Number(process.env.BRIDGE_PORT || 8765);
const BRIDGE_TOKEN = (process.env.BRIDGE_TOKEN || '').trim();
const MC_HOST = process.env.MC_HOST || '127.0.0.1';
const MC_PORT = Number(process.env.MC_PORT || 25565);
const MC_VERSION = process.env.MC_VERSION || '1.21.11';
const VIEWER_PORT_START = Number(process.env.VIEWER_PORT_START || 3007);

function detectLanIp() {
  const nets = os.networkInterfaces();
  for (const list of Object.values(nets)) {
    for (const net of list || []) {
      if (net.family === 'IPv4' && !net.internal) {
        return net.address;
      }
    }
  }
  return '127.0.0.1';
}

const botManager = new BotManager({
  mcHost: MC_HOST,
  mcPort: MC_PORT,
  mcVersion: MC_VERSION,
  viewerPortStart: VIEWER_PORT_START,
});

const app = express();
app.use(express.json());
app.use(express.static(path.join(__dirname, 'public')));

// Optional token guard for mutating API routes when BRIDGE_TOKEN is configured
function checkToken(req, res, next) {
  if (!BRIDGE_TOKEN) return next();
  const provided = req.headers['x-bridge-token'] || req.query.token || (req.body && req.body.token);
  if (provided !== BRIDGE_TOKEN) {
    return res.status(401).json({ ok: false, error: 'Invalid or missing BRIDGE_TOKEN' });
  }
  return next();
}

app.get('/api/status', (_req, res) => {
  res.json({
    ok: true,
    minecraft: {
      host: detectLanIp(),
      port: MC_PORT,
      version: MC_VERSION,
    },
    bridge: {
      port: BRIDGE_PORT,
      tokenRequired: Boolean(BRIDGE_TOKEN),
    },
    bots: botManager.getAllStates(),
    chatLog: botManager.chatLog,
  });
});

app.post('/api/bots/:username/stop', checkToken, (req, res) => {
  const { username } = req.params;
  const ok = botManager.disconnectBot(username, 'stopped_from_dashboard');
  res.json({ ok, username });
});

app.post('/api/bots/stop-all', checkToken, (_req, res) => {
  const stopped = botManager.disconnectAll('stopped_from_dashboard');
  res.json({ ok: true, stopped });
});

app.post('/api/bots/:username/chat', checkToken, async (req, res) => {
  try {
    const { username } = req.params;
    const { message } = req.body || {};
    const data = await botManager.runAction(username, 'chat', { message });
    res.json({ ok: true, data });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

const server = http.createServer(app);
const wss = new WebSocketServer({ server });

const dashboardClients = new Set();

botManager.on('dashboard_event', (payload) => {
  const encoded = JSON.stringify(payload);
  for (const client of dashboardClients) {
    if (client.readyState === WebSocket.OPEN) {
      client.send(encoded);
    }
  }
});

wss.on('connection', (ws, req) => {
  const url = new URL(req.url || '/', `http://${req.headers.host || 'localhost'}`);

  // Browser dashboard live stream: /dashboard-ws
  if (url.pathname === '/dashboard-ws') {
    dashboardClients.add(ws);
    ws.send(JSON.stringify({
      type: 'snapshot',
      data: {
        minecraft: { host: detectLanIp(), port: MC_PORT, version: MC_VERSION },
        bots: botManager.getAllStates(),
        chatLog: botManager.chatLog,
      },
    }));
    ws.on('close', () => dashboardClients.delete(ws));
    return;
  }

  // Python Bot SDK client: /ws (or /)
  if (BRIDGE_TOKEN) {
    const token = url.searchParams.get('token') || req.headers['x-bridge-token'] || '';
    if (token !== BRIDGE_TOKEN) {
      ws.send(JSON.stringify({ type: 'error', error: 'Invalid or missing BRIDGE_TOKEN' }));
      ws.close(4001, 'Unauthorized');
      return;
    }
  }

  let ownedUsername = null;

  const sendJson = (obj) => {
    if (ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(obj));
    }
  };

  ws.on('message', async (raw) => {
    let msg;
    try {
      msg = JSON.parse(raw.toString());
    } catch {
      sendJson({ type: 'error', error: 'Invalid JSON message' });
      return;
    }

    if (msg.type !== 'rpc') return;
    const { id, action, params } = msg;

    try {
      if (action === 'spawn') {
        if (ownedUsername) {
          throw new Error(`This connection already owns bot '${ownedUsername}'`);
        }
        const entry = botManager.spawnBot(params || {}, (eventName, data) => {
          sendJson({ type: 'event', event: eventName, data });
        });
        ownedUsername = entry.username;
        sendJson({ type: 'rpc_result', id, ok: true, data: { username: ownedUsername } });
        return;
      }

      if (action === 'disconnect') {
        if (ownedUsername) {
          botManager.disconnectBot(ownedUsername, 'client_requested');
          ownedUsername = null;
        }
        sendJson({ type: 'rpc_result', id, ok: true, data: { disconnected: true } });
        return;
      }

      if (!ownedUsername) {
        throw new Error('No bot spawned on this connection yet');
      }

      const data = await botManager.runAction(ownedUsername, action, params || {});
      sendJson({ type: 'rpc_result', id, ok: true, data });
    } catch (err) {
      sendJson({ type: 'rpc_result', id, ok: false, error: err.message || String(err) });
    }
  });

  ws.on('close', () => {
    if (ownedUsername) {
      console.log(`[bridge] Python client disconnected; quitting bot '${ownedUsername}'`);
      botManager.disconnectBot(ownedUsername, 'python_client_closed');
      ownedUsername = null;
    }
  });
});

function shutdown() {
  console.log('\n[bridge] Shutting down and disconnecting all bots...');
  botManager.disconnectAll('bridge_shutdown');
  server.close(() => process.exit(0));
  setTimeout(() => process.exit(0), 2000).unref();
}

process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);

server.listen(BRIDGE_PORT, BRIDGE_HOST, () => {
  const lanIp = detectLanIp();
  console.log(`[bridge] Bot Bridge + Web Dashboard listening on http://${BRIDGE_HOST}:${BRIDGE_PORT}`);
  console.log(`[bridge] LAN Dashboard: http://${lanIp}:${BRIDGE_PORT}`);
  console.log(`[bridge] Target PaperMC: ${MC_HOST}:${MC_PORT} (Minecraft ${MC_VERSION})`);
});
