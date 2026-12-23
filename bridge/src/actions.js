'use strict';

const { Vec3 } = require('vec3');
const { Movements, goals } = require('mineflayer-pathfinder');

const { GoalNear, GoalFollow, GoalGetToBlock, GoalPlaceBlock } = goals;

const HOSTILE_MOB_NAMES = new Set([
  'zombie', 'skeleton', 'creeper', 'spider', 'cave_spider', 'enderman',
  'witch', 'slime', 'drowned', 'husk', 'stray', 'pillager', 'vindicator',
  'evoker', 'phantom', 'blaze', 'ghast', 'magma_cube', 'hoglin', 'piglin_brute',
  'wither_skeleton', 'silverfish', 'vex', 'ravager', 'breeze', 'bogged',
  'zombie_villager', 'zombified_piglin', 'warden',
]);

const WEAPON_PRIORITY = [
  'netherite_sword', 'diamond_sword', 'iron_sword', 'stone_sword', 'golden_sword', 'wooden_sword',
  'netherite_axe', 'diamond_axe', 'iron_axe', 'stone_axe', 'golden_axe', 'wooden_axe',
];

const FALLBACK_BUILDING_BLOCKS = [
  'cobblestone', 'dirt', 'oak_planks', 'spruce_planks', 'birch_planks',
  'stone', 'deepslate', 'cobbled_deepslate', 'sandstone', 'oak_log', 'bricks',
  'stone_bricks', 'glass', 'white_wool',
];

const CARDINAL_DIRS = [
  new Vec3(1, 0, 0),
  new Vec3(-1, 0, 0),
  new Vec3(0, 0, 1),
  new Vec3(0, 0, -1),
  new Vec3(0, -1, 0),
  new Vec3(0, 1, 0),
];

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/**
 * Runs bot.pathfinder.goto(goal) with a hard timeout and automatic snag recovery
 * so bots never hang forever if caught on a tree leaf or block corner.
 */
async function gotoWithTimeout(bot, goal, timeoutMs = 15000) {
  let timer = null;
  let stuckTimer = null;
  let lastPos = bot.entity ? bot.entity.position.clone() : null;
  let stuckCount = 0;

  try {
    await new Promise((resolve, reject) => {
      let settled = false;
      const done = (fn, arg) => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        clearInterval(stuckTimer);
        fn(arg);
      };

      timer = setTimeout(() => {
        try { bot.pathfinder.setGoal(null); } catch { /* ignore */ }
        done(reject, new Error(`Pathfinding timed out after ${Math.round(timeoutMs / 1000)}s`));
      }, timeoutMs);

      stuckTimer = setInterval(() => {
        if (!bot.entity) return;
        const now = bot.entity.position;
        if (lastPos && now.distanceTo(lastPos) < 0.15 && !bot.targetDigBlock) {
          stuckCount += 1;
          if (stuckCount >= 2) {
            // Brief jump + back-step to unhook from corners/leaves
            bot.setControlState('back', true);
            bot.setControlState('jump', true);
            setTimeout(() => {
              bot.setControlState('back', false);
              bot.setControlState('jump', false);
            }, 350);
          }
        } else {
          stuckCount = 0;
        }
        lastPos = now.clone();
      }, 1500);

      bot.pathfinder
        .goto(goal)
        .then((res) => done(resolve, res))
        .catch((err) => done(reject, err));
    });
  } finally {
    clearTimeout(timer);
    clearInterval(stuckTimer);
  }
}

function roundPos(pos) {
  if (!pos) return null;
  return {
    x: Number(pos.x.toFixed(2)),
    y: Number(pos.y.toFixed(2)),
    z: Number(pos.z.toFixed(2)),
  };
}

function createMovements(bot, allowDig = true, allowPlace = true) {
  const m = new Movements(bot);
  m.canDig = allowDig;
  m.allow1by1towers = allowPlace;
  m.allowParkour = true;
  m.allowSprinting = true;
  m.maxDropDown = 6;
  return m;
}

function findPlayerEntity(bot, playerName) {
  if (!playerName) return null;
  const targetLower = String(playerName).toLowerCase();
  for (const [name, player] of Object.entries(bot.players || {})) {
    if (name.toLowerCase() === targetLower && player && player.entity) {
      return { name, entity: player.entity };
    }
  }
  return null;
}

function isHostileMob(entity) {
  if (!entity || !entity.position) return false;
  if (entity.type === 'player') return false;
  const name = (entity.name || '').toLowerCase();
  if (HOSTILE_MOB_NAMES.has(name)) return true;
  if (entity.kind && String(entity.kind).toLowerCase().includes('hostile')) return true;
  return false;
}

function serializeInventory(bot) {
  if (!bot.inventory) return [];
  const counts = new Map();
  for (const item of bot.inventory.items()) {
    const key = item.name;
    const prev = counts.get(key) || { name: item.name, displayName: item.displayName, count: 0 };
    prev.count += item.count;
    counts.set(key, prev);
  }
  return Array.from(counts.values()).sort((a, b) => b.count - a.count);
}

function getNearbyPlayers(bot, radius = 32) {
  if (!bot.entity) return [];
  const origin = bot.entity.position;
  const out = [];
  for (const [name, p] of Object.entries(bot.players || {})) {
    if (name === bot.username || !p || !p.entity) continue;
    const dist = origin.distanceTo(p.entity.position);
    if (dist <= radius) {
      out.push({
        name,
        type: 'player',
        position: roundPos(p.entity.position),
        distance: Number(dist.toFixed(2)),
      });
    }
  }
  return out.sort((a, b) => a.distance - b.distance);
}

function getNearbyMobs(bot, radius = 24, hostileOnly = false) {
  if (!bot.entity) return [];
  const origin = bot.entity.position;
  const out = [];
  for (const entity of Object.values(bot.entities || {})) {
    if (!entity || entity === bot.entity || !entity.position) continue;
    if (entity.type !== 'mob' && entity.type !== 'hostile' && entity.type !== 'animal') continue;
    const hostile = isHostileMob(entity);
    if (hostileOnly && !hostile) continue;
    const dist = origin.distanceTo(entity.position);
    if (dist <= radius) {
      out.push({
        id: entity.id,
        name: entity.name || entity.displayName || 'mob',
        type: hostile ? 'hostile' : 'mob',
        hostile,
        position: roundPos(entity.position),
        distance: Number(dist.toFixed(2)),
      });
    }
  }
  return out.sort((a, b) => a.distance - b.distance);
}

function resolveBlockIds(bot, blockSpec) {
  const rawList = Array.isArray(blockSpec) ? blockSpec : [blockSpec];
  const names = rawList.map((n) => String(n || '').trim().toLowerCase()).filter(Boolean);
  const defs = [];
  for (const name of names) {
    const def = bot.registry.blocksByName[name];
    if (def) defs.push(def);
  }
  if (defs.length === 0) {
    throw new Error(`Unknown block name(s) '${names.join(', ')}'. Example names: oak_log, birch_log, stone, dirt, coal_ore.`);
  }
  return {
    ids: defs.map((d) => d.id),
    idSet: new Set(defs.map((d) => d.id)),
    label: names.length === 1 ? names[0] : `${names[0]}(+${names.length - 1})`,
  };
}

function getNearbyBlocks(bot, blockSpec, radius = 32, maxCount = 16) {
  if (!bot.entity) return [];
  const { ids } = resolveBlockIds(bot, blockSpec);
  const positions = bot.findBlocks({
    matching: ids.length === 1 ? ids[0] : ids,
    maxDistance: Math.min(Number(radius) || 32, 64),
    count: Math.min(Number(maxCount) || 16, 64),
  });
  const origin = bot.entity.position;
  return positions.map((pos) => {
    const blk = bot.blockAt(pos);
    return {
      name: blk ? blk.name : String(Array.isArray(blockSpec) ? blockSpec[0] : blockSpec),
      position: { x: pos.x, y: pos.y, z: pos.z },
      distance: Number(origin.distanceTo(pos).toFixed(2)),
    };
  });
}

function getBotState(entry) {
  const { bot } = entry;
  const timeOfDay = bot.time && typeof bot.time.timeOfDay === 'number' ? bot.time.timeOfDay : 0;
  const isDay = bot.time && typeof bot.time.isDay === 'boolean' ? bot.time.isDay : (timeOfDay < 12542 || timeOfDay > 23460);
  let blockLight = 15;
  try {
    if (bot.entity) {
      const b = bot.blockAt(bot.entity.position.floored());
      if (b && typeof b.light === 'number') {
        blockLight = b.light;
      }
    }
  } catch { /* ignore */ }

  return {
    username: entry.username,
    connected: entry.connected,
    spawned: entry.spawned,
    task: entry.task,
    health: typeof bot.health === 'number' ? Number(bot.health.toFixed(1)) : 20,
    food: typeof bot.food === 'number' ? Number(bot.food.toFixed(1)) : 20,
    position: bot.entity ? roundPos(bot.entity.position) : null,
    yaw: bot.entity ? Number(bot.entity.yaw.toFixed(2)) : 0,
    dimension: bot.game ? bot.game.dimension : 'overworld',
    gameMode: bot.game ? bot.game.gameMode : 'survival',
    timeOfDay,
    isDay,
    isRaining: Boolean(bot.isRaining),
    blockLight,
    inventory: serializeInventory(bot),
    nearbyPlayers: getNearbyPlayers(bot, 48),
    nearbyMobs: getNearbyMobs(bot, 24, false).slice(0, 20),
    viewerPort: entry.viewerPort || null,
  };
}

async function equipBestWeapon(bot) {
  const items = bot.inventory.items();
  for (const weaponName of WEAPON_PRIORITY) {
    const match = items.find((i) => i.name === weaponName);
    if (match) {
      try {
        await bot.equip(match, 'hand');
        return match.name;
      } catch {
        return null;
      }
    }
  }
  return null;
}

function clearLoops(entry) {
  entry.cancelToken += 1;
  if (entry.guardTimer) {
    clearInterval(entry.guardTimer);
    entry.guardTimer = null;
  }
}

function stopEverything(entry) {
  clearLoops(entry);
  const { bot } = entry;
  try {
    if (bot.pathfinder) bot.pathfinder.setGoal(null);
  } catch { /* ignore */ }
  try {
    if (bot.pvp) bot.pvp.stop();
  } catch { /* ignore */ }
  try {
    bot.clearControlStates();
  } catch { /* ignore */ }
  entry.task = 'Idle';
}

async function tryPlaceAt(bot, targetPos, itemName) {
  const existing = bot.blockAt(targetPos);
  if (existing && existing.boundingBox === 'block' && existing.name !== 'air') {
    return false; // Already solid
  }

  // Find the requested item (or a solid fallback building block)
  const items = bot.inventory.items();
  let item = itemName ? items.find((i) => i.name === itemName) : null;
  if (!item && !itemName) {
    for (const candidate of FALLBACK_BUILDING_BLOCKS) {
      item = items.find((i) => i.name === candidate);
      if (item) break;
    }
  }
  if (!item) {
    throw new Error(
      itemName
        ? `No '${itemName}' left in inventory`
        : 'No building blocks in inventory (give the bot cobblestone, dirt, or oak_planks)'
    );
  }

  // Find a solid adjacent reference block to place against
  let refBlock = null;
  let faceVec = null;
  for (const offset of CARDINAL_DIRS) {
    const neighborPos = targetPos.plus(offset);
    const neighbor = bot.blockAt(neighborPos);
    if (neighbor && neighbor.boundingBox === 'block' && neighbor.name !== 'air') {
      refBlock = neighbor;
      faceVec = offset.scaled(-1);
      break;
    }
  }
  if (!refBlock) {
    return false;
  }

  // Move close enough without standing directly inside targetPos
  const dist = bot.entity.position.distanceTo(targetPos);
  if (dist > 4.2 || dist < 1.3) {
    const m = createMovements(bot, false, false);
    bot.pathfinder.setMovements(m);
    try {
      await gotoWithTimeout(bot, new GoalPlaceBlock(targetPos, bot.world, { range: 4 }), 10000);
    } catch {
      try {
        await gotoWithTimeout(bot, new GoalNear(targetPos.x, targetPos.y, targetPos.z, 3), 10000);
      } catch {
        return false;
      }
    }
  }

  // Avoid self-suffocation if standing inside target block
  const botFoot = bot.entity.position.floored();
  if (
    (botFoot.x === targetPos.x && botFoot.z === targetPos.z) &&
    (botFoot.y === targetPos.y || botFoot.y + 1 === targetPos.y)
  ) {
    return false;
  }

  await bot.equip(item, 'hand');
  await bot.placeBlock(refBlock, faceVec);
  return true;
}

async function executeAction(entry, action, params = {}) {
  const { bot } = entry;
  if (!entry.spawned && action !== 'get_state' && action !== 'disconnect') {
    throw new Error('Bot has not finished spawning yet');
  }

  switch (action) {
    case 'get_state':
      return getBotState(entry);

    case 'get_inventory':
      return serializeInventory(bot);

    case 'nearby_players':
      return getNearbyPlayers(bot, params.radius ?? 32);

    case 'nearby_mobs':
      return getNearbyMobs(bot, params.radius ?? 24, Boolean(params.hostile_only));

    case 'nearby_blocks':
      return getNearbyBlocks(bot, params.block, params.radius ?? 32, params.count ?? 16);

    case 'chat': {
      const msg = String(params.message ?? '').trim();
      if (!msg) return { sent: false };
      // Minecraft caps chat messages at 256 chars; split gently if needed
      const chunks = msg.match(/.{1,240}(\s|$)|.{1,240}/g) || [msg.slice(0, 240)];
      for (const chunk of chunks.slice(0, 3)) {
        bot.chat(chunk.trim());
        if (chunks.length > 1) await sleep(250);
      }
      return { sent: true };
    }

    case 'look_at': {
      const target = new Vec3(Number(params.x), Number(params.y), Number(params.z));
      await bot.lookAt(target, true);
      return { ok: true };
    }

    case 'look_at_player': {
      const found = findPlayerEntity(bot, params.player);
      if (!found) throw new Error(`Cannot see player '${params.player}' nearby`);
      await bot.lookAt(found.entity.position.offset(0, 1.62, 0), true);
      return { player: found.name };
    }

    case 'jump': {
      const times = Math.max(1, Math.min(Number(params.times) || 1, 10));
      for (let i = 0; i < times; i += 1) {
        bot.setControlState('jump', true);
        await sleep(250);
        bot.setControlState('jump', false);
        if (i + 1 < times) await sleep(350);
      }
      return { jumped: times };
    }

    case 'stop': {
      stopEverything(entry);
      return { stopped: true };
    }

    case 'goto': {
      stopEverything(entry);
      const x = Number(params.x);
      const y = Number(params.y);
      const z = Number(params.z);
      const range = Number(params.range ?? 1);
      entry.task = `Walking to (${Math.round(x)}, ${Math.round(y)}, ${Math.round(z)})`;
      bot.pathfinder.setMovements(createMovements(bot, true, true));
      try {
        await gotoWithTimeout(bot, new GoalNear(x, y, z, range), 45000);
      } finally {
        entry.task = 'Idle';
      }
      return { arrived: true, position: roundPos(bot.entity.position) };
    }

    case 'come_to': {
      stopEverything(entry);
      const found = findPlayerEntity(bot, params.player);
      if (!found) {
        throw new Error(`Player '${params.player}' is not nearby or not online`);
      }
      const dist = Number(params.distance ?? 2);
      entry.task = `Coming to ${found.name}`;
      bot.pathfinder.setMovements(createMovements(bot, true, true));
      const p = found.entity.position;
      try {
        await gotoWithTimeout(bot, new GoalNear(p.x, p.y, p.z, dist), 45000);
      } finally {
        entry.task = 'Idle';
      }
      return { arrived: true, player: found.name, position: roundPos(bot.entity.position) };
    }

    case 'follow': {
      stopEverything(entry);
      const found = findPlayerEntity(bot, params.player);
      if (!found) {
        throw new Error(`Player '${params.player}' is not nearby or not online`);
      }
      const dist = Number(params.distance ?? 3);
      entry.task = `Following ${found.name}`;
      bot.pathfinder.setMovements(createMovements(bot, true, true));
      bot.pathfinder.setGoal(new GoalFollow(found.entity, dist), true);
      return { following: found.name, distance: dist };
    }

    case 'mine': {
      stopEverything(entry);
      const myToken = entry.cancelToken;
      const blockSpec = params.block || 'oak_log';
      const targetCount = Math.max(1, Math.min(Number(params.count) || 1, 64));
      const maxDistance = Math.max(4, Math.min(Number(params.max_distance) || 48, 64));

      const { ids, idSet, label } = resolveBlockIds(bot, blockSpec);

      entry.task = `Mining ${targetCount}x ${label}`;
      let mined = 0;
      const skippedKeys = new Set();
      let attempts = 0;
      const maxAttempts = targetCount * 4 + 6;
      const minedCounts = {};

      try {
        while (mined < targetCount && attempts < maxAttempts) {
          if (entry.cancelToken !== myToken) break;
          attempts += 1;

          const candidates = bot.findBlocks({
            matching: ids.length === 1 ? ids[0] : ids,
            maxDistance,
            count: 32,
          });
          const nextPos = candidates.find((p) => !skippedKeys.has(`${p.x},${p.y},${p.z}`));
          if (!nextPos) break;
          const posKey = `${nextPos.x},${nextPos.y},${nextPos.z}`;

          let block = bot.blockAt(nextPos);
          const alreadyInReach =
            block &&
            idSet.has(block.type) &&
            bot.entity.position.distanceTo(nextPos) <= 4.3 &&
            bot.canDigBlock(block);

          if (!alreadyInReach) {
            bot.pathfinder.setMovements(createMovements(bot, true, true));
            try {
              await gotoWithTimeout(bot, new GoalNear(nextPos.x, nextPos.y, nextPos.z, 3), 12000);
            } catch {
              try {
                await gotoWithTimeout(bot, new GoalGetToBlock(nextPos.x, nextPos.y, nextPos.z), 10000);
              } catch {
                skippedKeys.add(posKey);
                continue;
              }
            }
          }

          if (entry.cancelToken !== myToken) break;

          block = bot.blockAt(nextPos);
          if (!block || !idSet.has(block.type) || !bot.canDigBlock(block)) {
            skippedKeys.add(posKey);
            continue;
          }

          const dugName = block.name;

          // Equip best harvesting tool if we have one
          try {
            const bestTool = bot.pathfinder.bestHarvestTool(block);
            if (bestTool) await bot.equip(bestTool, 'hand');
          } catch { /* continue bare-handed */ }

          try {
            await bot.dig(block);
          } catch {
            skippedKeys.add(posKey);
            continue;
          }
          mined += 1;
          minedCounts[dugName] = (minedCounts[dugName] || 0) + 1;

          // Step over briefly to collect dropped item entity
          await sleep(300);
          if (entry.cancelToken !== myToken) break;
          const drop = Object.values(bot.entities || {}).find(
            (e) => e && e.name === 'item' && e.position && e.position.distanceTo(nextPos) < 4
          );
          if (drop) {
            try {
              await gotoWithTimeout(bot, new GoalNear(drop.position.x, drop.position.y, drop.position.z, 1), 4000);
            } catch { /* ignore pickup path failure */ }
          }
        }
      } finally {
        if (entry.cancelToken === myToken) entry.task = 'Idle';
      }

      return { block: label, requested: targetCount, mined, breakdown: minedCounts };
    }

    case 'equip': {
      const itemName = String(params.item || '').trim().toLowerCase();
      const dest = params.destination || 'hand';
      const items = bot.inventory.items();
      const match =
        items.find((i) => i.name === itemName) ||
        items.find((i) => i.name.includes(itemName));
      if (!match) {
        throw new Error(`Item '${itemName}' not found in inventory`);
      }
      await bot.equip(match, dest);
      return { equipped: match.name, destination: dest };
    }

    case 'drop': {
      const itemName = String(params.item || '').trim().toLowerCase();
      const count = params.count ? Number(params.count) : null;
      const match = bot.inventory.items().find((i) => i.name === itemName || i.name.includes(itemName));
      if (!match) throw new Error(`Item '${itemName}' not found in inventory`);
      if (count) {
        await bot.toss(match.type, null, Math.min(count, match.count));
      } else {
        await bot.tossStack(match);
      }
      return { dropped: match.name, count: count || match.count };
    }

    case 'drop_all': {
      const items = [...bot.inventory.items()];
      let total = 0;
      for (const item of items) {
        try {
          await bot.tossStack(item);
          total += item.count;
          await sleep(100);
        } catch { /* ignore */ }
      }
      return { dropped_items: total };
    }

    case 'place_block': {
      const targetPos = new Vec3(Math.floor(Number(params.x)), Math.floor(Number(params.y)), Math.floor(Number(params.z)));
      const placed = await tryPlaceAt(bot, targetPos, params.block || null);
      return { placed, position: { x: targetPos.x, y: targetPos.y, z: targetPos.z } };
    }

    case 'place_torch': {
      const torch = bot.inventory.items().find((i) => i.name === 'torch' || i.name === 'soul_torch');
      if (!torch) {
        return { placed: false, reason: 'No torches in inventory' };
      }
      const foot = bot.entity.position.floored();
      const candidates = [foot, foot.offset(1, 0, 0), foot.offset(-1, 0, 0), foot.offset(0, 0, 1), foot.offset(0, 0, -1)];
      for (const spot of candidates) {
        const at = bot.blockAt(spot);
        const below = bot.blockAt(spot.offset(0, -1, 0));
        if (
          at && at.name === 'air' &&
          below && below.boundingBox === 'block' && below.name !== 'air'
        ) {
          try {
            await bot.equip(torch, 'hand');
            await bot.placeBlock(below, new Vec3(0, 1, 0));
            return { placed: true, position: { x: spot.x, y: spot.y, z: spot.z } };
          } catch (err) {
            return { placed: false, reason: err.message };
          }
        }
      }
      return { placed: false, reason: 'No solid ground spot right here for a torch' };
    }

    case 'build': {
      stopEverything(entry);
      const myToken = entry.cancelToken;
      const shape = String(params.shape || 'tower').toLowerCase();
      const size = Math.max(1, Math.min(Number(params.size) || 5, 16));
      const blockName = params.block ? String(params.block).trim().toLowerCase() : null;

      // Snap bot's facing direction to nearest cardinal horizontal vector
      const yaw = bot.entity.yaw;
      const rawX = -Math.sin(yaw);
      const rawZ = -Math.cos(yaw);
      let fwd;
      if (Math.abs(rawX) >= Math.abs(rawZ)) {
        fwd = new Vec3(rawX >= 0 ? 1 : -1, 0, 0);
      } else {
        fwd = new Vec3(0, 0, rawZ >= 0 ? 1 : -1);
      }
      const right = new Vec3(-fwd.z, 0, fwd.x);
      const botFloor = bot.entity.position.floored();

      // Helper: find an open spot resting on solid ground (tries facing dir first, then other cardinals)
      const findSolidGroundBase = (preferredDir) => {
        const dirs = [
          preferredDir,
          new Vec3(-preferredDir.z, 0, preferredDir.x),
          new Vec3(preferredDir.z, 0, -preferredDir.x),
          preferredDir.scaled(-1),
        ];
        for (const d of dirs) {
          for (const dist of [2, 3]) {
            const col = botFloor.plus(d.scaled(dist));
            for (const dy of [0, 1, -1]) {
              const cand = col.offset(0, dy, 0);
              const below = bot.blockAt(cand.offset(0, -1, 0));
              const at = bot.blockAt(cand);
              if (
                below && below.boundingBox === 'block' && below.name !== 'air' &&
                at && at.boundingBox === 'empty'
              ) {
                return { base: cand, dir: d };
              }
            }
          }
        }
        return { base: botFloor.plus(preferredDir.scaled(2)), dir: preferredDir };
      };

      const plan = [];
      if (shape === 'tower') {
        const { base } = findSolidGroundBase(fwd);
        for (let y = 0; y < size; y += 1) {
          plan.push(base.offset(0, y, 0));
        }
      } else if (shape === 'bridge') {
        // Start 1 block ahead at foot-floor level so block 1 attaches to the block under the bot
        for (let i = 1; i <= size; i += 1) {
          plan.push(botFloor.plus(fwd.scaled(i)).offset(0, -1, 0));
        }
      } else if (shape === 'wall') {
        const { base, dir } = findSolidGroundBase(fwd);
        const side = new Vec3(-dir.z, 0, dir.x);
        const height = Math.min(size, 5);
        const width = Math.min(size, 10);
        for (let y = 0; y < height; y += 1) {
          for (let w = 0; w < width; w += 1) {
            plan.push(base.plus(side.scaled(w - Math.floor(width / 2))).offset(0, y, 0));
          }
        }
      } else if (shape === 'shelter') {
        // 5x5 footprint, 3 blocks tall, doorway on near side, flat roof
        const { base, dir } = findSolidGroundBase(fwd);
        const half = 2;
        const origin = base.plus(dir.scaled(2));
        for (let y = 0; y < 3; y += 1) {
          for (let dx = -half; dx <= half; dx += 1) {
            for (let dz = -half; dz <= half; dz += 1) {
              const isEdge = Math.abs(dx) === half || Math.abs(dz) === half;
              if (!isEdge) continue;
              // Leave a 1x2 doorway facing the bot
              const doorOffset = dir.scaled(-half);
              if (dx === doorOffset.x && dz === doorOffset.z && y < 2) continue;
              plan.push(origin.offset(dx, y, dz));
            }
          }
        }
        // Roof
        for (let dx = -half; dx <= half; dx += 1) {
          for (let dz = -half; dz <= half; dz += 1) {
            plan.push(origin.offset(dx, 3, dz));
          }
        }
      } else {
        throw new Error(`Unknown shape '${shape}'. Supported shapes: tower, bridge, wall, shelter.`);
      }

      entry.task = `Building ${shape}`;
      let placed = 0;
      let lastError = null;
      try {
        for (const pos of plan) {
          if (entry.cancelToken !== myToken) break;
          try {
            const ok = await tryPlaceAt(bot, pos, blockName);
            if (ok) placed += 1;
          } catch (err) {
            lastError = err.message;
            if (err.message.includes('inventory')) break;
          }
        }
      } finally {
        if (entry.cancelToken === myToken) entry.task = 'Idle';
      }

      return {
        shape,
        attempted: plan.length,
        placed,
        note: lastError,
      };
    }

    case 'attack_nearest_mob': {
      const radius = Number(params.radius ?? 16);
      const origin = bot.entity.position;
      let nearest = null;
      let bestDist = radius;
      for (const e of Object.values(bot.entities || {})) {
        if (!isHostileMob(e)) continue;
        const d = origin.distanceTo(e.position);
        if (d <= bestDist) {
          bestDist = d;
          nearest = e;
        }
      }
      if (!nearest) return { attacked: false, mob: null };
      await equipBestWeapon(bot);
      entry.task = `Fighting ${nearest.name}`;
      bot.pvp.attack(nearest);
      return { attacked: true, mob: nearest.name, distance: Number(bestDist.toFixed(2)) };
    }

    case 'guard': {
      stopEverything(entry);
      const radius = Math.max(4, Math.min(Number(params.radius) || 12, 32));
      const post = bot.entity.position.clone();
      entry.task = `Guarding (${Math.round(post.x)}, ${Math.round(post.y)}, ${Math.round(post.z)})`;

      entry.guardTimer = setInterval(async () => {
        if (!entry.spawned || !bot.entity) return;
        let nearest = null;
        let bestDist = radius;
        for (const e of Object.values(bot.entities || {})) {
          if (!isHostileMob(e)) continue;
          const d = post.distanceTo(e.position);
          if (d <= bestDist) {
            bestDist = d;
            nearest = e;
          }
        }
        if (nearest) {
          entry.task = `Fighting ${nearest.name}`;
          await equipBestWeapon(bot);
          bot.pvp.attack(nearest);
        } else if (!bot.pvp.target) {
          entry.task = `Guarding (${Math.round(post.x)}, ${Math.round(post.y)}, ${Math.round(post.z)})`;
          if (bot.entity.position.distanceTo(post) > 3) {
            bot.pathfinder.setMovements(createMovements(bot, false, false));
            bot.pathfinder.setGoal(new GoalNear(post.x, post.y, post.z, 2));
          }
        }
      }, 1000);

      return { guarding: true, post: roundPos(post), radius };
    }

    case 'defend': {
      stopEverything(entry);
      const targetName = String(params.player || '');
      const radius = Math.max(4, Math.min(Number(params.radius) || 12, 32));
      const found = findPlayerEntity(bot, targetName);
      if (!found) throw new Error(`Player '${targetName}' is not nearby or not online`);

      entry.task = `Defending ${found.name}`;
      entry.guardTimer = setInterval(async () => {
        if (!entry.spawned || !bot.entity) return;
        const current = findPlayerEntity(bot, found.name);
        if (!current) return;
        const center = current.entity.position;

        let nearest = null;
        let bestDist = radius;
        for (const e of Object.values(bot.entities || {})) {
          if (!isHostileMob(e)) continue;
          const d = center.distanceTo(e.position);
          if (d <= bestDist) {
            bestDist = d;
            nearest = e;
          }
        }
        if (nearest) {
          entry.task = `Defending ${found.name} vs ${nearest.name}`;
          await equipBestWeapon(bot);
          bot.pvp.attack(nearest);
        } else if (!bot.pvp.target) {
          entry.task = `Defending ${found.name}`;
          bot.pathfinder.setMovements(createMovements(bot, true, true));
          bot.pathfinder.setGoal(new GoalFollow(current.entity, 3), true);
        }
      }, 1000);

      return { defending: found.name, radius };
    }

    default:
      throw new Error(`Unknown action '${action}'`);
  }
}

module.exports = {
  executeAction,
  getBotState,
  stopEverything,
};
