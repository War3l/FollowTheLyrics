from collections.abc import Iterator

UI_SLOT_TYPES = {
    "display.placement": "rows",
    "display.highlights": "rows",
    "display.now_playing": "rows",
    "style.colors": "colors",
    "style.animation": "rows",
    "style.font": "rows",
    "music.sources": "rows",
    "music.web": "rows",
    "music.lyrics": "rows",
    "games.current": "rows",
    "games.setup": "rows",
    "games.tips": "rows",
    "general.startup": "rows",
    "general.language": "rows",
    "general.installation": "rows",
    "general.updates": "rows",
    "general.about": "rows",
}


class UISlotRegistry[T]:
    def __init__(self) -> None:
        self._targets: dict[str, T] = {}

    def register(self, slot: str, target: T) -> T:
        if slot not in UI_SLOT_TYPES:
            raise ValueError(f"Unknown UI slot: {slot}")
        if slot in self._targets:
            raise ValueError(f"UI slot already registered: {slot}")
        self._targets[slot] = target
        return target

    def get(self, slot: str) -> T | None:
        return self._targets.get(slot)

    def entries(self) -> Iterator[tuple[str, T]]:
        return iter(self._targets.items())
