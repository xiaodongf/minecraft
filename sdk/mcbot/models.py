"""Clean dataclasses returned by the mcbot Python SDK."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Position:
    x: float
    y: float
    z: float

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> Position | None:
        if not data:
            return None
        return cls(float(data["x"]), float(data["y"]), float(data["z"]))

    def __str__(self) -> str:
        return f"({self.x:.1f}, {self.y:.1f}, {self.z:.1f})"


@dataclass(frozen=True)
class Item:
    name: str
    count: int
    display_name: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Item:
        return cls(
            name=str(data["name"]),
            count=int(data["count"]),
            display_name=str(data.get("displayName", data["name"])),
        )

    def __str__(self) -> str:
        return f"{self.name} x{self.count}"


@dataclass(frozen=True)
class Entity:
    name: str
    entity_type: str
    position: Position
    distance: float
    hostile: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Entity:
        pos = Position.from_dict(data.get("position")) or Position(0.0, 0.0, 0.0)
        return cls(
            name=str(data.get("name", "unknown")),
            entity_type=str(data.get("type", "entity")),
            position=pos,
            distance=float(data.get("distance", 0.0)),
            hostile=bool(data.get("hostile", False)),
        )


@dataclass(frozen=True)
class BlockInfo:
    name: str
    position: Position
    distance: float

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BlockInfo:
        pos = Position.from_dict(data.get("position")) or Position(0.0, 0.0, 0.0)
        return cls(
            name=str(data["name"]),
            position=pos,
            distance=float(data.get("distance", 0.0)),
        )


@dataclass
class BotState:
    username: str
    connected: bool
    spawned: bool
    task: str
    health: float
    food: float
    position: Position | None
    game_mode: str = "survival"
    dimension: str = "overworld"
    time_of_day: int = 0
    is_day: bool = True
    is_raining: bool = False
    block_light: int = 15
    viewer_port: int | None = None
    inventory: list[Item] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BotState:
        return cls(
            username=str(data.get("username", "")),
            connected=bool(data.get("connected", False)),
            spawned=bool(data.get("spawned", False)),
            task=str(data.get("task", "Idle")),
            health=float(data.get("health", 20.0)),
            food=float(data.get("food", 20.0)),
            position=Position.from_dict(data.get("position")),
            game_mode=str(data.get("gameMode", "survival")),
            dimension=str(data.get("dimension", "overworld")),
            time_of_day=int(data.get("timeOfDay", 0)),
            is_day=bool(data.get("isDay", True)),
            is_raining=bool(data.get("isRaining", False)),
            block_light=int(data.get("blockLight", 15)),
            viewer_port=data.get("viewerPort"),
            inventory=[Item.from_dict(i) for i in data.get("inventory", [])],
        )
