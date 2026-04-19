from typing import Any, Dict, List, Optional

from .components import (
    AutoTransformer,
    Bus,
    ExternalLine,
    Generator,
    SectionalBreaker,
    Status,
    Transformer,
)


class Network:
    def __init__(self, name: str):
        self.name = name
        self.generators: Dict[str, Generator] = {}
        self.transformers: Dict[str, Transformer] = {}
        self.auto_transformers: Dict[str, AutoTransformer] = {}
        self.buses: Dict[str, Bus] = {}
        self.sectional_breakers: Dict[str, SectionalBreaker] = {}
        self.external_lines: Dict[str, ExternalLine] = {}

    def add(self, *components: Any) -> "Network":
        for c in components:
            if isinstance(c, Generator):
                self.generators[c.id] = c
            elif isinstance(c, Transformer):
                self.transformers[c.id] = c
            elif isinstance(c, AutoTransformer):
                self.auto_transformers[c.id] = c
            elif isinstance(c, Bus):
                self.buses[c.id] = c
            elif isinstance(c, SectionalBreaker):
                self.sectional_breakers[c.id] = c
            elif isinstance(c, ExternalLine):
                self.external_lines[c.id] = c
            else:
                raise TypeError(f"Неизвестный тип компонента: {type(c)}")
        return self

    def get(self, component_id: str) -> Optional[Any]:
        for d in self._all_dicts():
            if component_id in d:
                return d[component_id]
        return None

    def _all_dicts(self) -> List[Dict]:
        return [
            self.generators,
            self.transformers,
            self.auto_transformers,
            self.buses,
            self.sectional_breakers,
            self.external_lines,
        ]

    def all_components(self) -> List[Any]:
        result: List[Any] = []
        for d in self._all_dicts():
            result.extend(d.values())
        return result

    def toggle(self, component_id: str) -> str:
        c = self.get(component_id)
        if c is None:
            raise KeyError(f"Компонент '{component_id}' не найден")
        if isinstance(c, SectionalBreaker):
            c.is_closed = not c.is_closed
            return "Закрыт" if c.is_closed else "Открыт"
        c.status = c.status.toggle()
        return str(c.status)

    def set_dispatch(self, generator_id: str, mw: Optional[float]) -> None:
        if generator_id not in self.generators:
            raise KeyError(f"Генератор '{generator_id}' не найден")
        self.generators[generator_id].dispatch_mw = mw
