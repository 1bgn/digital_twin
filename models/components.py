from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class Status(Enum):
    IN_SERVICE = "В работе"
    OUT_OF_SERVICE = "Отключён"

    def __str__(self) -> str:
        return self.value

    def toggle(self) -> "Status":
        return Status.OUT_OF_SERVICE if self == Status.IN_SERVICE else Status.IN_SERVICE


@dataclass
class Generator:
    id: str
    name: str
    rated_mw: float
    aux_mw: float = 0.0
    status: Status = Status.IN_SERVICE
    dispatch_mw: Optional[float] = None

    @property
    def is_active(self) -> bool:
        return self.status == Status.IN_SERVICE

    @property
    def gross_output_mw(self) -> float:
        if not self.is_active:
            return 0.0
        return self.dispatch_mw if self.dispatch_mw is not None else self.rated_mw

    @property
    def net_output_mw(self) -> float:
        return max(0.0, self.gross_output_mw - self.aux_mw)

    @property
    def loading_pct(self) -> float:
        return (self.gross_output_mw / self.rated_mw * 100.0) if self.rated_mw > 0 else 0.0


@dataclass
class Transformer:
    id: str
    name: str
    rated_mva: float
    hv_kv: float
    lv_kv: float
    generator_id: str
    bus_id: str
    status: Status = Status.IN_SERVICE
    power_flow_mw: float = field(default=0.0, init=False, repr=False)

    @property
    def is_active(self) -> bool:
        return self.status == Status.IN_SERVICE

    @property
    def loading_pct(self) -> float:
        return (abs(self.power_flow_mw) / self.rated_mva * 100.0) if self.rated_mva > 0 else 0.0

    @property
    def is_overloaded(self) -> bool:
        return self.loading_pct > 100.0


@dataclass
class AutoTransformer:
    id: str
    name: str
    rated_mva: float
    hv_kv: float
    lv_kv: float
    bus_hv_id: str
    bus_lv_id: str
    generator_id: Optional[str] = None
    status: Status = Status.IN_SERVICE
    power_flow_mw: float = field(default=0.0, init=False, repr=False)

    @property
    def is_active(self) -> bool:
        return self.status == Status.IN_SERVICE

    @property
    def loading_pct(self) -> float:
        return (abs(self.power_flow_mw) / self.rated_mva * 100.0) if self.rated_mva > 0 else 0.0

    @property
    def is_overloaded(self) -> bool:
        return self.loading_pct > 100.0


@dataclass
class Bus:
    id: str
    name: str
    voltage_kv: float
    status: Status = Status.IN_SERVICE

    @property
    def is_active(self) -> bool:
        return self.status == Status.IN_SERVICE


@dataclass
class SectionalBreaker:
    id: str
    name: str
    bus_a_id: str
    bus_b_id: str
    is_closed: bool = True
    status: Status = Status.IN_SERVICE
    power_flow_mw: float = field(default=0.0, init=False, repr=False)

    @property
    def is_active(self) -> bool:
        return self.status == Status.IN_SERVICE and self.is_closed


@dataclass
class ExternalLine:
    id: str
    name: str
    voltage_kv: float
    rated_mw: float
    bus_id: str
    status: Status = Status.IN_SERVICE
    power_flow_mw: float = field(default=0.0, init=False, repr=False)

    @property
    def is_active(self) -> bool:
        return self.status == Status.IN_SERVICE

    @property
    def loading_pct(self) -> float:
        return (abs(self.power_flow_mw) / self.rated_mw * 100.0) if self.rated_mw > 0 else 0.0

    @property
    def is_overloaded(self) -> bool:
        return self.loading_pct > 100.0
