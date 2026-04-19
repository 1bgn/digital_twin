from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from models.components import Status
from models.network import Network


@dataclass
class BusResult:
    bus_id: str
    bus_name: str
    voltage_kv: float
    generation_mw: float = 0.0
    aux_mw: float = 0.0
    net_generation_mw: float = 0.0
    export_mw: float = 0.0
    is_energized: bool = True
    has_stranded_power: bool = False


@dataclass
class ComponentWarning:
    component_id: str
    component_name: str
    message: str
    severity: str  # "WARN" or "ERROR"


@dataclass
class SimulationResult:
    total_generation_mw: float
    total_aux_mw: float
    net_export_mw: float
    bus_results: Dict[str, BusResult]
    warnings: List[ComponentWarning] = field(default_factory=list)
    is_balanced: bool = True

    @property
    def active_generator_count(self) -> int:
        return sum(
            1 for br in self.bus_results.values() if br.generation_mw > 0
        )


def solve(network: Network) -> SimulationResult:
    """
    Simplified power-balance solver for Novosverdlovsk CHPP topology.

    Algorithm:
      1. Generator injections per bus (via block transformers and AT tertiary)
      2. Sectional breaker: proportional redistribution between 110L and 110R
      3. Auto-transformer: proportional balance between 110R and 220 kV
      4. Distribute remaining bus power equally across active external lines
      5. Check overloads and connectivity
    """
    warnings: List[ComponentWarning] = []

    # ── Phase 1: generator injections ────────────────────────────────────────
    bus_gross: Dict[str, float] = defaultdict(float)
    bus_aux: Dict[str, float] = defaultdict(float)

    for tr in network.transformers.values():
        tr.power_flow_mw = 0.0
        if not tr.is_active:
            continue
        gen = network.generators.get(tr.generator_id)
        bus = network.buses.get(tr.bus_id)
        if gen and gen.is_active and bus and bus.is_active:
            tr.power_flow_mw = gen.gross_output_mw
            bus_gross[tr.bus_id] += gen.gross_output_mw
            bus_aux[tr.bus_id] += gen.aux_mw

    for at in network.auto_transformers.values():
        at.power_flow_mw = 0.0
        if not at.is_active or not at.generator_id:
            continue
        gen = network.generators.get(at.generator_id)
        if gen and gen.is_active:
            bus_gross[at.bus_lv_id] += gen.gross_output_mw
            bus_aux[at.bus_lv_id] += gen.aux_mw

    bus_net: Dict[str, float] = {
        bus_id: max(0.0, bus_gross[bus_id] - bus_aux[bus_id])
        for bus_id in network.buses
    }

    # ── Phase 2: line capacity index ─────────────────────────────────────────
    lines_by_bus: Dict[str, list] = defaultdict(list)
    for line in network.external_lines.values():
        if line.is_active:
            lines_by_bus[line.bus_id].append(line)

    bus_line_cap: Dict[str, float] = {
        bus_id: sum(l.rated_mw for l in ls)
        for bus_id, ls in lines_by_bus.items()
    }

    # ── Phase 3: sectional breaker ────────────────────────────────────────────
    sb = _get_sectional_breaker(network)
    if sb:
        sb.power_flow_mw = 0.0

    if sb and sb.is_active:
        bus_a, bus_b = sb.bus_a_id, sb.bus_b_id
        gen_a = bus_net.get(bus_a, 0.0)
        gen_b = bus_net.get(bus_b, 0.0)
        cap_a = bus_line_cap.get(bus_a, 0.0)
        cap_b = bus_line_cap.get(bus_b, 0.0)
        combined = gen_a + gen_b
        total_cap = cap_a + cap_b

        if total_cap > 0:
            target_a = combined * cap_a / total_cap
            target_b = combined * cap_b / total_cap
        else:
            target_a = target_b = combined / 2.0

        # positive sb.power_flow_mw = flows A → B
        sb.power_flow_mw = gen_a - target_a
        bus_net[bus_a] = target_a
        bus_net[bus_b] = target_b

    # ── Phase 4: auto-transformer flow ───────────────────────────────────────
    for at in network.auto_transformers.values():
        if not at.is_active:
            continue
        bus_lv = at.bus_lv_id   # 110 kV side
        bus_hv = at.bus_hv_id   # 220 kV side

        gen_lv = bus_net.get(bus_lv, 0.0)
        gen_hv = bus_net.get(bus_hv, 0.0)
        cap_lv = bus_line_cap.get(bus_lv, 0.0)
        cap_hv = bus_line_cap.get(bus_hv, 0.0)
        total_gen = gen_lv + gen_hv
        total_cap = cap_lv + cap_hv

        if total_cap > 0:
            target_hv = total_gen * cap_hv / total_cap
        else:
            target_hv = total_gen / 2.0

        at_flow = target_hv - gen_hv   # positive = 110 → 220
        at_flow = max(-at.rated_mva, min(at.rated_mva, at_flow))
        at.power_flow_mw = at_flow

        bus_net[bus_hv] = gen_hv + at_flow
        bus_net[bus_lv] = gen_lv - at_flow

    # ── Phase 5: distribute power to external lines ───────────────────────────
    for bus_id, lines in lines_by_bus.items():
        p = bus_net.get(bus_id, 0.0)
        per_line = p / len(lines)
        for line in lines:
            line.power_flow_mw = per_line

    for line in network.external_lines.values():
        if not line.is_active:
            line.power_flow_mw = 0.0

    # ── Phase 6: stranded generation detection ────────────────────────────────
    for bus_id, bus in network.buses.items():
        if not bus.is_active:
            continue
        p = bus_net.get(bus_id, 0.0)
        has_outlet = bool(lines_by_bus.get(bus_id))
        if p > 1.0 and not has_outlet:
            warnings.append(ComponentWarning(
                component_id=bus_id,
                component_name=bus.name,
                message=f"Выработка {p:.1f} МВт не имеет пути в сеть — нет активных линий",
                severity="ERROR",
            ))

    # ── Phase 7: overload checks ──────────────────────────────────────────────
    for tr in network.transformers.values():
        if tr.is_active and tr.is_overloaded:
            warnings.append(ComponentWarning(
                component_id=tr.id,
                component_name=tr.name,
                message=f"Перегруз {tr.loading_pct:.1f}% (лимит {tr.rated_mva:.0f} МВА)",
                severity="ERROR",
            ))

    for at in network.auto_transformers.values():
        if at.is_active and at.is_overloaded:
            direction = "110→220" if at.power_flow_mw >= 0 else "220→110"
            warnings.append(ComponentWarning(
                component_id=at.id,
                component_name=at.name,
                message=f"Перегруз {at.loading_pct:.1f}% [{direction}] (лимит {at.rated_mva:.0f} МВА)",
                severity="ERROR",
            ))

    for line in network.external_lines.values():
        if line.is_active and line.is_overloaded:
            warnings.append(ComponentWarning(
                component_id=line.id,
                component_name=line.name,
                message=f"Перегруз {line.loading_pct:.1f}% (лимит {line.rated_mw:.0f} МВт)",
                severity="ERROR",
            ))

    # ── Phase 8: connectivity warnings for generators ─────────────────────────
    for gen in network.generators.values():
        if gen.is_active and not _is_gen_connected(gen.id, network):
            warnings.append(ComponentWarning(
                component_id=gen.id,
                component_name=gen.name,
                message="Работает, но изолирован от сети — проверьте трансформатор",
                severity="WARN",
            ))

    # ── Aggregate ─────────────────────────────────────────────────────────────
    connected_gen_ids = {
        g.id for g in network.generators.values()
        if g.is_active and _is_gen_connected(g.id, network)
    }
    total_gross = sum(
        network.generators[gid].gross_output_mw for gid in connected_gen_ids
    )
    total_aux = sum(
        network.generators[gid].aux_mw for gid in connected_gen_ids
    )
    net_export = sum(
        l.power_flow_mw for l in network.external_lines.values() if l.is_active
    )

    bus_results: Dict[str, BusResult] = {}
    for bus_id, bus in network.buses.items():
        lines_here = [l for l in network.external_lines.values() if l.bus_id == bus_id]
        export = sum(l.power_flow_mw for l in lines_here if l.is_active)
        stranded = bus_net.get(bus_id, 0.0) > 1.0 and not lines_by_bus.get(bus_id)
        bus_results[bus_id] = BusResult(
            bus_id=bus_id,
            bus_name=bus.name,
            voltage_kv=bus.voltage_kv,
            generation_mw=bus_gross.get(bus_id, 0.0),
            aux_mw=bus_aux.get(bus_id, 0.0),
            net_generation_mw=bus_net.get(bus_id, 0.0),
            export_mw=export,
            is_energized=bus.is_active,
            has_stranded_power=stranded,
        )

    return SimulationResult(
        total_generation_mw=total_gross,
        total_aux_mw=total_aux,
        net_export_mw=net_export,
        bus_results=bus_results,
        warnings=warnings,
        is_balanced=not any(w.severity == "ERROR" for w in warnings),
    )


def _get_sectional_breaker(network: Network):
    if network.sectional_breakers:
        return next(iter(network.sectional_breakers.values()))
    return None


def _is_gen_connected(gen_id: str, network: Network) -> bool:
    for tr in network.transformers.values():
        if tr.generator_id == gen_id and tr.is_active:
            bus = network.buses.get(tr.bus_id)
            if bus and bus.is_active:
                return True
    for at in network.auto_transformers.values():
        if at.generator_id == gen_id and at.is_active:
            return True
    return False
