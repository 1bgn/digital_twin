"""
Цифровой двойник РУ 110/220 кВ Новосвердловской ТЭЦ
=====================================================
Запуск: python main.py
"""

import sys
from typing import Optional

from config.novosv_chpp import build_network
from models.components import SectionalBreaker, Status
from models.network import Network
from simulation.solver import SimulationResult, solve

# ── ANSI-цвета ────────────────────────────────────────────────────────────────

_USE_COLOR = sys.stdout.isatty()


def _c(text: str, code: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _USE_COLOR else text


def red(t: str) -> str:    return _c(t, "31")
def green(t: str) -> str:  return _c(t, "32")
def yellow(t: str) -> str: return _c(t, "33")
def cyan(t: str) -> str:   return _c(t, "36")
def bold(t: str) -> str:   return _c(t, "1")
def dim(t: str) -> str:    return _c(t, "2")


def _status_badge(component) -> str:
    if isinstance(component, SectionalBreaker):
        return green("● Закрыт") if component.is_closed else red("○ Открыт")
    return green("● В работе") if component.status == Status.IN_SERVICE else red("○ Отключён")


def _load_bar(pct: float, width: int = 16) -> str:
    filled = min(int(pct / 100 * width), width)
    bar = "█" * filled + "░" * (width - filled)
    if pct > 100:
        return red(bar)
    if pct > 80:
        return yellow(bar)
    return green(bar)


# ── Однолинейная схема ────────────────────────────────────────────────────────

def print_diagram(network: Network) -> None:
    def _g(gen_id: str) -> str:
        g = network.generators[gen_id]
        return green(f"[{gen_id}]") if g.is_active else red(f"[{gen_id}]")

    def _t(tr_id: str) -> str:
        t = network.transformers.get(tr_id) or network.auto_transformers.get(tr_id)
        if t is None:
            return "?"
        return green(f"({tr_id})") if t.is_active else red(f"({tr_id})")

    def _bus(bus_id: str) -> str:
        b = network.buses[bus_id]
        return green("══════════════") if b.is_active else red("══════════════")

    sb = next(iter(network.sectional_breakers.values()))
    sb_sym = green("─СВ─") if sb.is_active else red("╳СВ╳")

    at = next(iter(network.auto_transformers.values()))
    at_sym = green("│АТ│") if at.is_active else red("│АТ│")

    print()
    print(bold("  ОДНОЛИНЕЙНАЯ СХЕМА"))
    print()
    print(f"        {_g('G1')}  {_g('G2')}           {_g('G3')}  {_g('G4')}          {_g('G5')}")
    print(f"         │    │              │    │            │")
    print(f"        {_t('T1')}  {_t('T2')}           {_t('T3')}  AT─{at_sym}        {_t('T5')}")
    print(f"         │    │              │    │            │")
    print(f"  110кВ {_bus('bus_110_L')} {sb_sym} {_bus('bus_110_R')}          │")
    print(f"  (сек.1)  6 линий             6 линий    220кВ {_bus('bus_220')}")
    print(f"                                               1 линия")
    print()


# ── Вывод результатов симуляции ───────────────────────────────────────────────

def print_results(result: SimulationResult, network: Network) -> None:
    W = 68
    print()
    print(bold("─" * W))
    print(bold("  РЕЗУЛЬТАТЫ МОДЕЛИРОВАНИЯ"))
    print(bold("─" * W))

    # Сводка
    print(f"\n  {'Брутто-выработка':<34} {result.total_generation_mw:>8.1f}  МВт")
    print(f"  {'Собственные нужды':<34} {result.total_aux_mw:>8.1f}  МВт")
    print(f"  {'Выдача в сеть (нетто)':<34} {result.net_export_mw:>8.1f}  МВт")
    print(f"  {'Активных генераторов':<34} {result.active_generator_count:>8}  из 5")

    # По шинам
    print(f"\n  {'Шина':<30} {'Выраб.':>8} {'С/Н':>6} {'Нетто':>7} {'Выдача':>8}")
    print(f"  {'─' * 62}")
    for br in result.bus_results.values():
        flag = red("  ⚠ нет выдачи") if br.has_stranded_power else ""
        print(
            f"  {br.bus_name:<30} {br.generation_mw:>7.1f} {br.aux_mw:>5.1f}"
            f" {br.net_generation_mw:>6.1f} {br.export_mw:>7.1f}{flag}"
        )

    # Генераторы
    print(f"\n  {'Генератор':<26} {'Выр. МВт':>9} {'Нагр.%':>7}  Статус")
    print(f"  {'─' * 62}")
    for gen in network.generators.values():
        pct = f"{gen.loading_pct:>5.0f}%" if gen.is_active else "    —"
        bar = _load_bar(gen.loading_pct) if gen.is_active else dim("░" * 16)
        print(f"  {gen.name:<26} {gen.gross_output_mw:>8.1f} {pct}  {bar}  {_status_badge(gen)}")

    # Трансформаторы
    print(f"\n  {'Трансформатор':<30} {'Поток МВт':>10} {'Нагр.%':>7}  Статус")
    print(f"  {'─' * 62}")
    for tr in network.transformers.values():
        pct = f"{tr.loading_pct:>5.0f}%" if tr.is_active else "    —"
        bar = _load_bar(tr.loading_pct) if tr.is_active else dim("░" * 16)
        overload = red("  ПЕРЕГРУЗ") if tr.is_overloaded else ""
        print(f"  {tr.name:<30} {tr.power_flow_mw:>9.1f} {pct}  {bar}  {_status_badge(tr)}{overload}")

    for at in network.auto_transformers.values():
        pct = f"{at.loading_pct:>5.0f}%" if at.is_active else "    —"
        bar = _load_bar(at.loading_pct) if at.is_active else dim("░" * 16)
        direction = dim("(110→220)") if at.power_flow_mw >= 0 else dim("(220→110)")
        overload = red("  ПЕРЕГРУЗ") if at.is_overloaded else ""
        print(
            f"  {at.name:<30} {abs(at.power_flow_mw):>9.1f} {pct}  {bar}  "
            f"{_status_badge(at)} {direction}{overload}"
        )

    # Секционный выключатель
    if network.sectional_breakers:
        sb = next(iter(network.sectional_breakers.values()))
        flow_str = f"{sb.power_flow_mw:+.1f} МВт (Л→П)" if sb.is_active else "—"
        print(f"\n  Секционный выключатель: {_status_badge(sb)}   переток {flow_str}")

    # Линии 110 кВ (агрегировано)
    _print_line_summary(network, "bus_110_L", "Линии 110 кВ сек.1 (6 шт.)")
    _print_line_summary(network, "bus_110_R", "Линии 110 кВ сек.2 (6 шт.)")
    _print_line_summary(network, "bus_220",   "Линия 220 кВ (1 шт.)")

    # Предупреждения
    if result.warnings:
        print(f"\n  {'─' * 62}")
        print(f"  {bold(yellow('ПРЕДУПРЕЖДЕНИЯ / ОШИБКИ'))}")
        for w in result.warnings:
            icon = red("✗") if w.severity == "ERROR" else yellow("⚠")
            print(f"  {icon}  {cyan(w.component_name)}: {w.message}")
    else:
        print(f"\n  {green('✓  Нарушений не обнаружено')}")

    print()


def _print_line_summary(network: Network, bus_id: str, label: str) -> None:
    lines = [l for l in network.external_lines.values() if l.bus_id == bus_id]
    active = [l for l in lines if l.is_active]
    if not lines:
        return
    total_flow = sum(l.power_flow_mw for l in active)
    max_load_pct = max((l.loading_pct for l in active), default=0.0)
    active_str = f"{len(active)}/{len(lines)} активны"
    overload = red("  ПЕРЕГРУЗ") if any(l.is_overloaded for l in active) else ""
    bar = _load_bar(max_load_pct) if active else dim("░" * 16)
    print(
        f"  {label:<30} {total_flow:>9.1f} {max_load_pct:>6.0f}%  {bar}  "
        f"{green(active_str) if active else red(active_str)}{overload}"
    )


# ── Сравнение режимов ─────────────────────────────────────────────────────────

def print_diff(base: SimulationResult, current: SimulationResult) -> None:
    def _d(val: float) -> str:
        if abs(val) < 0.05:
            return dim("   0.0")
        return green(f"{val:+.1f}") if val > 0 else red(f"{val:+.1f}")

    print()
    print(bold("  СРАВНЕНИЕ С БАЗОВЫМ РЕЖИМОМ (все узлы в работе)"))
    print()
    print(f"  {'Показатель':<34} {'Базовый':>10} {'Текущий':>10} {'Δ':>9}")
    print(f"  {'─' * 66}")

    rows = [
        ("Брутто-выработка, МВт",
         base.total_generation_mw, current.total_generation_mw),
        ("Собственные нужды, МВт",
         base.total_aux_mw, current.total_aux_mw),
        ("Выдача в сеть, МВт",
         base.net_export_mw, current.net_export_mw),
    ]
    for label, b_val, c_val in rows:
        delta = c_val - b_val
        print(f"  {label:<34} {b_val:>10.1f} {c_val:>10.1f} {_d(delta):>9}")

    print()
    print(f"  {'Шина':<34} {'Выдача баз.':>10} {'Выдача тек.':>10} {'Δ':>9}")
    print(f"  {'─' * 66}")
    for bus_id in base.bus_results:
        b = base.bus_results[bus_id]
        c = current.bus_results.get(bus_id)
        if c is None:
            continue
        delta = c.export_mw - b.export_mw
        print(f"  {b.bus_name:<34} {b.export_mw:>10.1f} {c.export_mw:>10.1f} {_d(delta):>9}")
    print()


# ── Список компонентов ────────────────────────────────────────────────────────

def print_components(network: Network) -> None:
    sections = [
        ("Генераторы",            list(network.generators.values())),
        ("Блочные трансформаторы", list(network.transformers.values())),
        ("Автотрансформаторы",     list(network.auto_transformers.values())),
        ("Шины",                  list(network.buses.values())),
        ("Секционный выключатель", list(network.sectional_breakers.values())),
        ("Линии 110 кВ (сек.1)",  [l for l in network.external_lines.values() if l.bus_id == "bus_110_L"]),
        ("Линии 110 кВ (сек.2)",  [l for l in network.external_lines.values() if l.bus_id == "bus_110_R"]),
        ("Линии 220 кВ",          [l for l in network.external_lines.values() if l.bus_id == "bus_220"]),
    ]
    print()
    for section_name, items in sections:
        if not items:
            continue
        print(f"  {bold(cyan(section_name))}")
        for c in items:
            print(f"    {cyan(c.id):<16} {c.name:<44} {_status_badge(c)}")
        print()


# ── Справка ───────────────────────────────────────────────────────────────────

def print_help() -> None:
    print()
    print(bold("  КОМАНДЫ"))
    print()
    cmds = [
        ("run  /  r",                 "Запустить симуляцию"),
        ("list  /  l",                "Показать все компоненты со статусами"),
        ("diagram  /  d",             "Показать однолинейную схему"),
        ("toggle <ID>",               "Вкл/Откл компонент (или открыть/закрыть СВ)"),
        ("dispatch <ID> <МВт>",       "Задать уставку генератора"),
        ("dispatch <ID> reset",       "Сбросить уставку к номинальной"),
        ("diff",                      "Сравнить с базовым режимом (все в работе)"),
        ("scenario <название>",       "Загрузить готовый сценарий (см. ниже)"),
        ("reset",                     "Вернуть схему в начальное состояние"),
        ("help  /  h",                "Эта справка"),
        ("quit  /  q",                "Выход"),
    ]
    for cmd, desc in cmds:
        print(f"  {cyan(cmd):<34} {desc}")
    print()
    print(bold("  СЦЕНАРИИ"))
    print()
    for name, desc in SCENARIOS.items():
        print(f"  {cyan(name):<34} {desc}")
    print()


# ── Встроенные сценарии ───────────────────────────────────────────────────────

SCENARIOS = {
    "normal":     "Базовый режим — все узлы в работе",
    "g1_off":     "Отключить G1",
    "g4_off":     "Отключить G4 (АТ-блок)",
    "at_off":     "Отключить автотрансформатор",
    "sb_open":    "Открыть секционный выключатель 110 кВ",
    "g5_off":     "Отключить G5 (220 кВ блок)",
    "t3_off":     "Отключить блочный трансформатор Г3",
    "g3g4_off":   "Отключить G3 и G4 — потеря правой 110 кВ секции",
    "220_fail":   "Отключить T5 + AT1 — изоляция 220 кВ шин",
}


def apply_scenario(name: str, network: Network) -> bool:
    actions = {
        "normal":   [],
        "g1_off":   [("toggle", "G1")],
        "g4_off":   [("toggle", "G4")],
        "at_off":   [("toggle", "AT1")],
        "sb_open":  [("toggle", "SB1")],
        "g5_off":   [("toggle", "G5")],
        "t3_off":   [("toggle", "T3")],
        "g3g4_off": [("toggle", "G3"), ("toggle", "G4")],
        "220_fail": [("toggle", "T5"), ("toggle", "AT1")],
    }
    if name not in actions:
        return False
    for action, cid in actions[name]:
        if action == "toggle":
            network.toggle(cid)
    return True


# ── Главный цикл ──────────────────────────────────────────────────────────────

def main() -> None:
    network = build_network()
    base_network = build_network()
    base_result = solve(base_network)

    print()
    print(bold("═" * 68))
    print(bold(f"  {network.name}"))
    print(bold(f"  Цифровой двойник РУ 110/220 кВ"))
    print(bold("═" * 68))
    print(f"\n  Схема загружена. Введите {cyan('help')} для просмотра команд,")
    print(f"  {cyan('run')} — для запуска симуляции, {cyan('diagram')} — для схемы.\n")

    while True:
        try:
            raw = input(bold("› ")).strip()
        except (EOFError, KeyboardInterrupt):
            print("\n  Выход.")
            break

        if not raw:
            continue

        parts = raw.split()
        cmd = parts[0].lower()
        args = parts[1:]

        if cmd in ("quit", "q", "exit", "выход"):
            print("  Выход.")
            break

        elif cmd in ("help", "h", "?"):
            print_help()

        elif cmd in ("list", "l", "ls"):
            print_components(network)

        elif cmd in ("diagram", "d", "schema"):
            print_diagram(network)

        elif cmd in ("run", "r", "sim", "go"):
            result = solve(network)
            print_diagram(network)
            print_results(result, network)

        elif cmd == "toggle":
            if not args:
                print(red("  Укажите ID. Например: toggle G1"))
                continue
            try:
                new_status = network.toggle(args[0].upper())
                print(f"  {cyan(args[0].upper())} → {new_status}")
                print(f"  (введите {cyan('run')} для обновления результатов)")
            except KeyError as e:
                print(red(f"  {e}"))

        elif cmd == "dispatch":
            if len(args) < 2:
                print(red("  Использование: dispatch <ID> <МВт>  |  dispatch <ID> reset"))
                continue
            gen_id = args[0].upper()
            val_str = args[1]
            try:
                if val_str.lower() == "reset":
                    network.set_dispatch(gen_id, None)
                    print(f"  {cyan(gen_id)}: уставка сброшена к номинальной (120 МВт)")
                else:
                    mw = float(val_str)
                    if mw < 0 or mw > 120:
                        print(yellow(f"  Предупреждение: уставка {mw} МВт вне диапазона [0..120]"))
                    network.set_dispatch(gen_id, mw)
                    print(f"  {cyan(gen_id)}: уставка → {mw:.1f} МВт")
            except KeyError as e:
                print(red(f"  {e}"))
            except ValueError:
                print(red(f"  Некорректное значение: {val_str}"))

        elif cmd == "diff":
            current_result = solve(network)
            print_diff(base_result, current_result)

        elif cmd == "scenario":
            if not args:
                print(red("  Укажите название сценария. Введите 'help' для списка."))
                continue
            name = args[0].lower()
            network = build_network()
            if apply_scenario(name, network):
                desc = SCENARIOS.get(name, "")
                print(green(f"  Сценарий '{name}' применён: {desc}"))
                result = solve(network)
                print_diagram(network)
                print_results(result, network)
                print_diff(base_result, result)
            else:
                print(red(f"  Неизвестный сценарий: {name}. Введите 'help' для списка."))

        elif cmd == "reset":
            network = build_network()
            print(green("  Схема сброшена в начальное состояние."))

        else:
            print(red(f"  Неизвестная команда: '{cmd}'. Введите 'help'."))


if __name__ == "__main__":
    main()
