from models.components import (
    AutoTransformer,
    Bus,
    ExternalLine,
    Generator,
    SectionalBreaker,
    Transformer,
)
from models.network import Network


def build_network() -> Network:
    net = Network("Новосвердловская ТЭЦ — РУ 110/220 кВ")

    # ── Buses ─────────────────────────────────────────────────────────────────
    net.add(
        Bus("bus_110_L", "Шины 110 кВ, секция 1 (левая)", 110.0),
        Bus("bus_110_R", "Шины 110 кВ, секция 2 (правая)", 110.0),
        Bus("bus_220",   "Шины 220 кВ (кольцо)", 220.0),
    )

    # ── Generators — каждый 120 МВт, с/н 16 МВт ──────────────────────────────
    net.add(
        Generator("G1", "Генератор G1", rated_mw=120.0, aux_mw=16.0),
        Generator("G2", "Генератор G2", rated_mw=120.0, aux_mw=16.0),
        Generator("G3", "Генератор G3", rated_mw=120.0, aux_mw=16.0),
        Generator("G4", "Генератор G4 (AT-блок)", rated_mw=120.0, aux_mw=16.0),
        Generator("G5", "Генератор G5", rated_mw=120.0, aux_mw=16.0),
    )

    # ── Блочные трансформаторы 125 МВА ────────────────────────────────────────
    # G1, G2 → секция 1 (110L); G3 → секция 2 (110R); G5 → 220 кВ
    net.add(
        Transformer("T1", "Блочный тр-р Г1 — 125 МВА",
                    rated_mva=125.0, hv_kv=110.0, lv_kv=10.5,
                    generator_id="G1", bus_id="bus_110_L"),
        Transformer("T2", "Блочный тр-р Г2 — 125 МВА",
                    rated_mva=125.0, hv_kv=110.0, lv_kv=10.5,
                    generator_id="G2", bus_id="bus_110_L"),
        Transformer("T3", "Блочный тр-р Г3 — 125 МВА",
                    rated_mva=125.0, hv_kv=110.0, lv_kv=10.5,
                    generator_id="G3", bus_id="bus_110_R"),
        Transformer("T5", "Блочный тр-р Г5 — 125 МВА",
                    rated_mva=125.0, hv_kv=220.0, lv_kv=10.5,
                    generator_id="G5", bus_id="bus_220"),
    )

    # ── Автотрансформатор 250 МВА — связь 110R ↔ 220 кВ; G4 на третичной ─────
    net.add(
        AutoTransformer(
            "AT1", "Автотрансформатор — 250 МВА (110↔220 кВ)",
            rated_mva=250.0, hv_kv=220.0, lv_kv=110.0,
            bus_hv_id="bus_220", bus_lv_id="bus_110_R",
            generator_id="G4",
        )
    )

    # ── Секционный выключатель 110 кВ ─────────────────────────────────────────
    net.add(
        SectionalBreaker(
            "SB1", "Секционный выключатель 110 кВ",
            bus_a_id="bus_110_L", bus_b_id="bus_110_R",
            is_closed=True,
        )
    )

    # ── Внешние линии ─────────────────────────────────────────────────────────
    # По 6 линий от каждой секции 110 кВ (условно 80 МВт каждая)
    for i in range(1, 7):
        net.add(
            ExternalLine(f"L110L{i}", f"Линия 110кВ-Л{i} (сек.1)",
                         voltage_kv=110.0, rated_mw=80.0, bus_id="bus_110_L"),
            ExternalLine(f"L110R{i}", f"Линия 110кВ-П{i} (сек.2)",
                         voltage_kv=110.0, rated_mw=80.0, bus_id="bus_110_R"),
        )

    # Одна линия 220 кВ во внешнюю сеть
    net.add(
        ExternalLine("L220_1", "Линия 220 кВ (внешняя сеть)",
                     voltage_kv=220.0, rated_mw=250.0, bus_id="bus_220")
    )

    return net
