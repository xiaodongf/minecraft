'use strict';

const EventEmitter = require('events');
const http = require('http');
const express = require('express');

/**
 * Manages optional per-bot 3D first-person browser viewers powered by prismarine-viewer.
 * Uses WorldView + setupRoutes directly so no native C++ `canvas` build is needed on the host.
 */
class ViewerManager {
  constructor(startPort = 3007) {
    this.startPort = Number(startPort) || 3007;
    this.usedPorts = new Set();
    this.WorldView = null;
    this.setupRoutes = null;
    this.SocketIOServer = null;

    try {
      this.WorldView = require('prismarine-viewer/viewer/lib/worldView').WorldView;
      this.setupRoutes = require('prismarine-viewer/lib/common').setupRoutes;
      const sio = require('prismarine-viewer/node_modules/socket.io');
      this.SocketIOServer = sio.Server || sio;
    } catch {
      try {
        this.WorldView = require('prismarine-viewer/viewer/lib/worldView').WorldView;
        this.setupRoutes = require('prismarine-viewer/lib/common').setupRoutes;
        const sio = require('socket.io');
        this.SocketIOServer = sio.Server || sio;
      } catch (err) {
        console.warn('[viewer] prismarine-viewer unavailable:', err.message);
      }
    }
  }

  allocatePort() {
    let port = this.startPort;
    while (this.usedPorts.has(port)) {
      port += 1;
    }
    this.usedPorts.add(port);
    return port;
  }

  startViewer(bot, username, options = {}) {
    if (!this.WorldView || !this.setupRoutes || !this.SocketIOServer) {
      return { enabled: false, port: null, error: 'prismarine-viewer components not loaded' };
    }

    const port = this.allocatePort();
    const viewDistance = options.viewDistance || 4;
    const firstPerson = options.firstPerson !== false;

    try {
      const app = express();
      const server = http.createServer(app);
      const io = new this.SocketIOServer(server);
      this.setupRoutes(app, '');

      const sockets = [];
      const WorldView = this.WorldView;
      bot.viewer = new EventEmitter();

      io.on('connection', (socket) => {
        socket.emit('version', bot.version);
        sockets.push(socket);

        const worldView = new WorldView(bot.world, viewDistance, bot.entity.position, socket);
        worldView.init(bot.entity.position);

        function botPosition() {
          if (!bot.entity) return;
          const packet = { pos: bot.entity.position, yaw: bot.entity.yaw, addMesh: true };
          if (firstPerson) {
            packet.pitch = bot.entity.pitch;
          }
          socket.emit('position', packet);
          worldView.updatePosition(bot.entity.position);
        }

        bot.on('move', botPosition);
        worldView.listenToBot(bot);

        socket.on('disconnect', () => {
          bot.removeListener('move', botPosition);
          worldView.removeListenersFromBot(bot);
          const idx = sockets.indexOf(socket);
          if (idx >= 0) sockets.splice(idx, 1);
        });
      });

      server.listen(port, () => {
        console.log(`[viewer] 3D viewer for ${username} running on *:${port}`);
      });

      bot.viewer.close = () => {
        try {
          for (const socket of sockets) socket.disconnect(true);
          io.close();
          server.close();
        } catch {
          // Ignore close errors
        }
      };

      return { enabled: true, port, error: null };
    } catch (err) {
      this.usedPorts.delete(port);
      console.warn(`[viewer] Could not start 3D viewer for ${username}:`, err.message);
      return { enabled: false, port: null, error: err.message };
    }
  }

  stopViewer(bot, port) {
    try {
      if (bot && bot.viewer && typeof bot.viewer.close === 'function') {
        bot.viewer.close();
      }
    } catch {
      // Ignore cleanup errors during shutdown
    }
    if (port) {
      this.usedPorts.delete(port);
    }
  }
}

module.exports = { ViewerManager };
