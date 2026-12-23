'use strict';

const EventEmitter = require('events');
const mineflayer = require('mineflayer');
const { pathfinder } = require('mineflayer-pathfinder');
const pvp = require('mineflayer-pvp').plugin;
const { executeAction, getBotState, stopEverything } = require('./actions');
const { ViewerManager } = require('./viewerManager');

let autoEatPlugin = null;
try {
  const mod = require('mineflayer-auto-eat');
  autoEatPlugin = mod.loader || mod.plugin || mod.default || mod;
} catch (err) {
  console.warn('[bridge] mineflayer-auto-eat could not be loaded:', err.message);
}

class BotManager extends EventEmitter {
  constructor(config) {
    super();
    this.mcHost = config.mcHost || '127.0.0.1';
    this.mcPort = Number(config.mcPort) || 25565;
    this.mcVersion = config.mcVersion || '1.21.11';
    this.viewerManager = new ViewerManager(config.viewerPortStart || 3007);
    this.bots = new Map(); // username -> entry
    this.chatLog = []; // recent chat messages for dashboard
  }

  recordChat(username, message) {
    const item = {
      time: new Date().toISOString(),
      username,
      message,
    };
    this.chatLog.push(item);
    if (this.chatLog.length > 80) this.chatLog.shift();
    this.emit('dashboard_event', { type: 'chat', data: item });
  }

  spawnBot(options, sendEvent) {
    const username = String(options.username || '').trim();
    if (!username) {
      throw new Error('username is required');
    }
    if (this.bots.has(username)) {
      throw new Error(`A bot named '${username}' is already connected!`);
    }

    const host = options.mc_host || this.mcHost;
    const port = Number(options.mc_port || this.mcPort);
    const version = options.version || this.mcVersion;

    const bot = mineflayer.createBot({
      host,
      port,
      username,
      version,
      auth: 'offline',
      hideErrors: false,
    });

    bot.loadPlugin(pathfinder);
    bot.loadPlugin(pvp);
    if (typeof autoEatPlugin === 'function') {
      try {
        bot.loadPlugin(autoEatPlugin);
      } catch (err) {
        console.warn(`[bridge] Auto-eat init skipped for ${username}:`, err.message);
      }
    }

    const entry = {
      username,
      bot,
      connected: true,
      spawned: false,
      task: 'Connecting...',
      cancelToken: 0,
      guardTimer: null,
      stateTimer: null,
      viewerEnabled: Boolean(options.viewer),
      viewerPort: null,
      sendEvent,
    };

    this.bots.set(username, entry);

    bot.once('spawn', async () => {
      try {
        if (typeof bot.waitForChunksToLoad === 'function') {
          await bot.waitForChunksToLoad();
        }
      } catch { /* continue even if chunk wait times out */ }

      entry.spawned = true;
      entry.task = 'Idle';

      // Configure auto-eat safely if present
      try {
        if (bot.autoEat) {
          if (typeof bot.autoEat.setOpts === 'function') {
            bot.autoEat.setOpts({ priority: 'foodPoints', startAt: 14, bannedFood: ['rotten_flesh', 'spider_eye', 'pufferfish'] });
          }
          if (typeof bot.autoEat.enableAuto === 'function') {
            bot.autoEat.enableAuto();
          }
        }
      } catch { /* ignore auto-eat version diffs */ }

      // Optional 3D prismarine-viewer
      if (entry.viewerEnabled) {
        const v = this.viewerManager.startViewer(bot, username, {
          firstPerson: options.first_person !== false,
        });
        entry.viewerPort = v.port;
      }

      const state = getBotState(entry);
      sendEvent('spawn', state);
      this.emit('dashboard_event', { type: 'bots_changed', data: this.getAllStates() });

      // Periodic telemetry push for dashboard
      entry.stateTimer = setInterval(() => {
        if (!entry.connected) return;
        this.emit('dashboard_event', { type: 'bot_state', data: getBotState(entry) });
      }, 1500);
    });

    bot.on('chat', (sender, message) => {
      // Avoid duplicating chat in global dashboard log if multiple bots hear the same message
      const last = this.chatLog[this.chatLog.length - 1];
      const now = Date.now();
      if (!last || last.username !== sender || last.message !== message || now - Date.parse(last.time) > 500) {
        this.recordChat(sender, message);
      }
      sendEvent('chat', { player: sender, message });
    });

    bot.on('health', () => {
      sendEvent('health', {
        health: Number((bot.health ?? 20).toFixed(1)),
        food: Number((bot.food ?? 20).toFixed(1)),
      });
    });

    bot.on('death', () => {
      stopEverything(entry);
      entry.task = 'Respawning...';
      sendEvent('death', { username });
      this.emit('dashboard_event', { type: 'bots_changed', data: this.getAllStates() });
    });

    bot.on('playerJoined', (player) => {
      if (player && player.username && player.username !== username) {
        sendEvent('player_joined', { player: player.username });
      }
    });

    bot.on('playerLeft', (player) => {
      if (player && player.username && player.username !== username) {
        sendEvent('player_left', { player: player.username });
      }
    });

    bot.on('kicked', (reason) => {
      const reasonStr = typeof reason === 'string' ? reason : JSON.stringify(reason);
      console.warn(`[bridge] Bot '${username}' kicked:`, reasonStr);
      sendEvent('kicked', { reason: reasonStr });
      this.recordChat('SERVER', `${username} was kicked: ${reasonStr}`);
    });

    bot.on('error', (err) => {
      console.error(`[bridge] Bot '${username}' error:`, err.message);
      sendEvent('error', { message: err.message });
    });

    bot.on('end', (reason) => {
      this._cleanupEntry(username, reason || 'disconnected');
    });

    return entry;
  }

  _cleanupEntry(username, reason) {
    const entry = this.bots.get(username);
    if (!entry) return;
    entry.connected = false;
    entry.spawned = false;
    stopEverything(entry);
    if (entry.stateTimer) {
      clearInterval(entry.stateTimer);
      entry.stateTimer = null;
    }
    this.viewerManager.stopViewer(entry.bot, entry.viewerPort);
    this.bots.delete(username);
    try {
      entry.sendEvent('end', { reason });
    } catch { /* socket may already be closed */ }
    this.emit('dashboard_event', { type: 'bots_changed', data: this.getAllStates() });
  }

  disconnectBot(username, reason = 'requested') {
    const entry = this.bots.get(username);
    if (!entry) return false;
    stopEverything(entry);
    try {
      entry.bot.quit(reason);
    } catch { /* ignore */ }
    this._cleanupEntry(username, reason);
    return true;
  }

  disconnectAll(reason = 'emergency_stop') {
    const names = Array.from(this.bots.keys());
    for (const name of names) {
      this.disconnectBot(name, reason);
    }
    return names;
  }

  async runAction(username, action, params) {
    const entry = this.bots.get(username);
    if (!entry) {
      throw new Error(`Bot '${username}' is not connected`);
    }
    const result = await executeAction(entry, action, params);
    this.emit('dashboard_event', { type: 'bot_state', data: getBotState(entry) });
    return result;
  }

  getAllStates() {
    return Array.from(this.bots.values()).map((entry) => getBotState(entry));
  }
}

module.exports = { BotManager };
