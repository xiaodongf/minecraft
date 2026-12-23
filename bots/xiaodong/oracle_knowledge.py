"""Offline Minecraft Beginner Knowledge Base & Compass Helpers for Xiaodong's Oracle.

Feel free to add your own recipes, mob tips, or milestones right here!
"""

from __future__ import annotations

import difflib
import math
from typing import Any

# Essential beginner crafting recipes (short enough to read cleanly in Minecraft chat)
RECIPES: dict[str, str] = {
    "planks": "Planks: Put 1 Wood Log anywhere in your crafting grid -> 4 Planks.",
    "sticks": "Sticks: Put 2 Planks stacked vertically (1 on top of 1) -> 4 Sticks.",
    "crafting_table": "Crafting Table: Fill all 4 squares (2x2) with Planks.",
    "table": "Crafting Table: Fill all 4 squares (2x2) with Planks.",
    "pickaxe": "Pickaxe (3x3): 3 Planks/Cobblestone/Iron across the TOP row + 2 Sticks down the middle.",
    "axe": "Axe (3x3): 3 Planks/Cobblestone/Iron in top-left L-shape + 2 Sticks down the middle.",
    "shovel": "Shovel (3x3): 1 Plank/Cobblestone/Iron at top-center + 2 Sticks below it.",
    "sword": "Sword (3x3): 2 Planks/Cobblestone/Iron stacked above 1 Stick in the middle column.",
    "hoe": "Hoe (3x3): 2 Planks/Cobblestone/Iron at top-left/top-middle + 2 Sticks down the middle.",
    "torch": "Torch: 1 Coal (or Charcoal) directly above 1 Stick -> 4 Torches.",
    "furnace": "Furnace (3x3): Ring of 8 Cobblestone around the edges (leave the center square empty).",
    "chest": "Chest (3x3): Ring of 8 Planks around the edges (leave the center square empty).",
    "bed": "Bed (3x3): 3 matching Wool across the middle row + 3 Planks across the bottom row.",
    "door": "Door (3x3): 6 Planks filling the left 2 columns (2 wide x 3 tall) -> 3 Doors.",
    "shield": "Shield (3x3): 1 Iron Ingot at top-center, Planks in top-left/top-right, middle row full of Planks, 1 Plank at bottom-center.",
    "helmet": "Helmet (3x3): 5 Iron/Leather/Diamond in an upside-down U (top row + middle left/right).",
    "chestplate": "Chestplate (3x3): 8 Iron/Leather/Diamond filling all squares EXCEPT top-center.",
    "leggings": "Leggings (3x3): 7 Iron/Leather/Diamond in a tall U (top row + left & right columns).",
    "boots": "Boots (3x3): 4 Iron/Leather/Diamond (2 in bottom-left column, 2 in bottom-right column).",
    "bucket": "Bucket (3x3): 3 Iron Ingots in a V shape (middle-left, bottom-center, middle-right).",
    "bow": "Bow (3x3): 3 Sticks in a curved right side + 3 String straight down the left column.",
    "arrow": "Arrow (3x3): Flint on top, Stick in middle, Feather on bottom -> 4 Arrows.",
    "bread": "Bread (3x3): 3 Wheat straight across a single horizontal row.",
    "ladder": "Ladder (3x3): 7 Sticks in an H shape (full left column, full right column, 1 in center).",
    "fence": "Fence (3x3): 2 rows of [Plank, Stick, Plank] -> 3 Fences.",
    "boat": "Boat (3x3): 5 Planks in a U shape (middle-left, middle-right, and full bottom row).",
    "compass": "Compass (3x3): 1 Redstone Dust in the center + 4 Iron Ingots (top, bottom, left, right).",
    "clock": "Clock (3x3): 1 Redstone Dust in the center + 4 Gold Ingots (top, bottom, left, right).",
    "charcoal": "Charcoal (Furnace): Smelt any Wood Log in the top slot using Planks/Wood as fuel below!",
    "glass": "Glass (Furnace): Smelt Sand in the top slot using Coal or Wood as fuel below.",
    "iron_ingot": "Iron Ingot (Furnace): Mine Iron Ore with a Stone Pickaxe, then smelt Raw Iron in a Furnace.",
    "bread_farm": "Wheat Farm: Craft a Hoe, Right-Click dirt near water, plant Seeds, wait for golden wheat!",
    "anvil": "Anvil (3x3): 3 Blocks of Iron across the top row + 1 Iron Ingot in center + 3 Iron Ingots across bottom.",
    "enchanting_table": "Enchanting Table (3x3): 1 Book top-center, Diamond-Obsidian-Diamond middle row, 3 Obsidian bottom row.",
    "stone_tools": "Stone Tools: Use a Wooden Pickaxe to mine Cobblestone, then craft Stone Pickaxe/Sword/Axe!",
}

# Friendly beginner mob guide
MOBS: dict[str, str] = {
    "creeper": "Creeper (Hostile): Silent green mob that hisses and EXPLODES when close! Back up immediately; sprint-hit and retreat, or use a bow.",
    "zombie": "Zombie (Hostile): Slow melee attacker that spawns in dark areas and burns in daylight. Keep moving and hit with a sword.",
    "skeleton": "Skeleton (Hostile): Shoots arrows from a distance and burns in daylight. Hold Right-Click with a Shield to block arrows!",
    "spider": "Spider (Hostile at night): Can climb walls and jumps at you. Neutral in bright daylight unless you hit it first.",
    "enderman": "Enderman (Neutral): Tall black mob with purple eyes. NEVER look directly at its eyes or it will teleport and attack!",
    "phantom": "Phantom (Hostile): Flying mob that spawns if you don't sleep in a bed for 3+ Minecraft days. Sleep in a bed to prevent them!",
    "witch": "Witch (Hostile): Throws poison & harming potions. Keep distance or attack fast while drinking milk if poisoned.",
    "drowned": "Drowned (Hostile): Underwater zombies—some throw tridents! Watch out when swimming at night.",
    "slime": "Slime (Hostile): Bouncy green cube in swamps/deep caves that splits into smaller slimes when defeated.",
    "wolf": "Wolf (Neutral): Give it Bones (Right-Click) to tame it into a loyal pet dog that fights monsters for you!",
    "sheep": "Sheep (Passive): Gives Wool (needed for a Bed!) and Mutton. Shear with Shears so it regrows wool.",
    "cow": "Cow (Passive): Gives Raw Beef (cook in Furnace for Steak—best food!) and Leather for early armor/books.",
    "pig": "Pig (Passive): Gives Porkchops (cook in Furnace for great food).",
    "chicken": "Chicken (Passive): Drops Feathers (for arrows), Eggs, and Chicken (cook before eating).",
    "villager": "Villager (Friendly): Lives in villages and trades Emeralds for tools, food, and enchanted books!",
}

# Ordered Day-1 to Week-1 Beginner Survival Checklist
MILESTONES: list[tuple[str, str]] = [
    ("Gather Wood", "Chop trees (or ask me `!wood 8`), then press E to craft Planks and a Crafting Table."),
    ("Craft Wooden Tools", "Place your Crafting Table (Right-Click) and craft a Wooden Pickaxe (`!recipe pickaxe`)."),
    ("Upgrade to Stone", "Mine Cobblestone (or `!stone 12`) to craft a Stone Pickaxe, Stone Sword, and Furnace."),
    ("Make Light (Torches)", "Mine Coal (or smelt Wood into Charcoal) and craft Torches (`!recipe torch`) to stop monsters spawning."),
    ("Save Your Home Spot", "Pick a nice base location, type `!sethome`, and build a shelter (or toss me blocks and type `!shelter`)."),
    ("Craft a Bed", "Collect 3 Wool from Sheep + 3 Planks (`!recipe bed`) so you can Right-Click at sunset to skip night!"),
    ("Smelt Iron Gear", "Mine Iron Ore in caves with a Stone Pickaxe, smelt it in a Furnace, and craft an Iron Pickaxe + Shield."),
    ("Start a Food Supply", "Cook Beef/Pork in a Furnace or craft a Hoe near water to plant Wheat Seeds for Bread."),
    ("Build Storage Chests", "Craft Chests (`!recipe chest`) inside your base to organize wood, ores, and gear."),
    ("Explore with William!", "Save new landmarks with `!save <name>`, try `!guide home`, and build a custom bot together!"),
]

CONTROLS_SUMMARY = (
    "Controls: WASD=Move | Space=Jump | LeftClick(hold)=Break | RightClick=Place/Use/Eat | "
    "E=Inventory | Q=Drop item | T=Chat | F3=Coords | Esc=Pause"
)

ALL_LOG_BLOCKS = [
    "birch_log",
    "oak_log",
    "spruce_log",
    "dark_oak_log",
    "jungle_log",
    "acacia_log",
    "cherry_log",
    "mangrove_log",
]


def lookup_recipe(query: str) -> str:
    """Return a crafting recipe string using exact, fuzzy, or substring matching."""
    key = query.strip().lower().replace(" ", "_").replace("-", "_")
    if not key:
        sample = ", ".join(["pickaxe", "sword", "torch", "furnace", "bed", "shield", "chest"])
        return f"Try `!recipe <item>` — e.g. {sample}"
    if key in RECIPES:
        return RECIPES[key]
    # Strong fuzzy match first (handles typos like "pikaxe" -> "pickaxe" rather than matching "axe")
    matches = difflib.get_close_matches(key, RECIPES.keys(), n=3, cutoff=0.65)
    if matches:
        return RECIPES[matches[0]]
    # Substring match (e.g. "crafting" -> "crafting_table", "iron" -> "iron_ingot")
    for name, text in RECIPES.items():
        if key in name:
            return text
    # Looser fuzzy fallback
    matches = difflib.get_close_matches(key, RECIPES.keys(), n=2, cutoff=0.45)
    if matches:
        return RECIPES[matches[0]]
    return f"I don't have a recipe for '{query}' yet. Try: pickaxe, sword, torch, furnace, bed, shield, chest, bucket."


def lookup_mob(query: str) -> str:
    """Return a friendly mob survival guide."""
    key = query.strip().lower().replace(" ", "_")
    if not key:
        return "Try `!mob <name>` — e.g. creeper, zombie, skeleton, spider, enderman, sheep, wolf."
    if key in MOBS:
        return MOBS[key]
    matches = difflib.get_close_matches(key, MOBS.keys(), n=2, cutoff=0.5)
    if matches:
        return MOBS[matches[0]]
    return f"No guide for '{query}' yet. Known mobs: creeper, zombie, skeleton, spider, enderman, phantom, wolf, sheep."


def compass_direction(dx: float, dz: float) -> str:
    """Convert Minecraft (dx, dz) delta into a human-friendly 8-point compass direction.

    In Minecraft: -Z is North, +Z is South, +X is East, -X is West.
    """
    if abs(dx) < 0.5 and abs(dz) < 0.5:
        return "right here"
    # Angle where 0 = North (-Z), 90 = East (+X), 180 = South (+Z), 270 = West (-X)
    angle = (math.degrees(math.atan2(dx, -dz)) + 360.0) % 360.0
    sectors = [
        "North",
        "North-East",
        "East",
        "South-East",
        "South",
        "South-West",
        "West",
        "North-West",
    ]
    idx = int(((angle + 22.5) % 360.0) // 45.0)
    return sectors[idx]


def horizontal_distance(a: Any, b: Any) -> float:
    """Horizontal Euclidean distance between two objects/dicts with x and z."""
    ax = a["x"] if isinstance(a, dict) else a.x
    az = a["z"] if isinstance(a, dict) else a.z
    bx = b["x"] if isinstance(b, dict) else b.x
    bz = b["z"] if isinstance(b, dict) else b.z
    return math.hypot(bx - ax, bz - az)
