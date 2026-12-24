"""Pure-Python Lovelace YAML dashboard generator (built-in HA cards only)."""

from __future__ import annotations

from typing import Any


def _q(val: str) -> str:
    """YAML double-quoted scalar escaping."""
    escaped = val.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _indent_lines(text: str, spaces: int) -> str:
    pad = " " * spaces
    return "\n".join(pad + line if line else "" for line in text.splitlines())


def _history_graph_card(title: str, entities: list[tuple[str, str]], hours: int = 24) -> str:
    lines = [
        "- type: history-graph",
        f"  title: {_q(title)}",
        f"  hours_to_show: {hours}",
        "  entities:",
    ]
    for eid, name in entities:
        lines.append(f"    - entity: {eid}")
        lines.append(f"      name: {_q(name)}")
    return "\n".join(lines)


def _tile_card(
    entity_id: str,
    name: str,
    icon: str | None = None,
    color: str | None = None,
    columns: int | None = None,
    select_options: bool = False,
) -> str:
    lines = [
        "- type: tile",
        f"  entity: {entity_id}",
        f"  name: {_q(name)}",
    ]
    if icon:
        lines.append(f"  icon: {icon}")
    if color:
        lines.append(f"  color: {color}")
    if select_options:
        lines.append("  features:")
        lines.append("    - type: select-options")
    if columns is not None:
        lines.append("  grid_options:")
        lines.append(f"    columns: {columns}")
    return "\n".join(lines)


def _as_entity_list(val: Any) -> list[str]:
    if isinstance(val, str) and val.strip():
        return [val.strip()]
    if isinstance(val, (list, tuple)):
        return [str(x).strip() for x in val if isinstance(x, str) and x.strip()]
    return []


def _schematic_section(entity_map: dict[str, Any], companion_prefix: str) -> str:
    p = companion_prefix.strip(".")
    lines = [
        "      - type: grid",
        "        column_span: 3",
        "        cards:",
        "          - type: custom:growbox-schematic-card",
        "            grid_options:",
        "              columns: full",
        f"            phase_entity: select.{p}_phase",
        f"            climate_status_entity: sensor.{p}_climate_status",
    ]
    pool_fallbacks = {
        "illuminance_entity": f"sensor.{p}_illuminance",
        "air_vpd_entity": f"sensor.{p}_air_vpd",
        "soil_moisture_entity": f"sensor.{p}_soil_moisture",
    }
    key_pairs = (
        ("illuminance_entity", "illuminance_entity"),
        ("air_vpd_entity", "air_vpd_entity"),
        ("soil_moisture_entity", "soil_moisture_entity"),
        ("heat_duty_entity", "heat_duty_entity"),
        ("auto_photoperiod_entity", "lamp_auto_entity"),
        ("auto_heating_entity", "heat_auto_entity"),
        ("overheat_active_entity", "overheat_entity"),
        ("auto_humidifier_entity", "humidifier_auto_entity"),
        ("humidifier_tanks_entity", "humidifier_tanks_entity"),
        ("humidifier_empty_entity", "humidifier_empty_entity"),
        ("humidifier_lockout_entity", "humidifier_lockout_entity"),
        ("auto_circulation_entity", "circulation_auto_entity"),
        ("auto_exhaust_entity", "exhaust_auto_entity"),
        ("auto_watering_entity", "pump_auto_entity"),
        ("daily_pumped_entity", "daily_pumped_entity"),
        ("watering_lockout_entity", "watering_lockout_entity"),
        ("fault_lockout_entity", "fault_lockout_entity"),
    )
    for map_key, card_key in key_pairs:
        val = entity_map.get(map_key)
        if isinstance(val, list):
            if len(val) > 1 and map_key in pool_fallbacks:
                lines.append(f"            {card_key}: {pool_fallbacks[map_key]}")
            elif val:
                lines.append(f"            {card_key}: {val[0]}")
        elif isinstance(val, str) and val:
            lines.append(f"            {card_key}: {val}")
    return "\n".join(lines)


def generate_dashboard_yaml(
    title: str,
    entity_map: dict[str, str],
    companion_prefix: str,
    hours_to_show: int = 24,
    include_schematic: bool = False,
) -> str:
    """Generate a Lovelace YAML view using only built-in Home Assistant cards.

    Parameters
    ----------
    title: Dashboard view title.
    entity_map: Mapping of logical keys (e.g. ``soil_temp_entity``) to HA entity IDs.
    companion_prefix: Object-ID prefix of the companion entities (e.g. ``growbox_companion``).
    hours_to_show: History graph window in hours.
    """
    p = companion_prefix.strip(".")
    sel_plant = f"select.{p}_plant"
    sel_phase = f"select.{p}_phase"
    date_sow = f"date.{p}_sow_date"
    btn_apply = f"button.{p}_apply_phase_setpoints"
    btn_advance = f"button.{p}_advance_phase"
    btn_reset = f"button.{p}_reset_cycle"

    s_opt_temp_min = f"sensor.{p}_optimal_temp_min"
    s_opt_temp_max = f"sensor.{p}_optimal_temp_max"
    s_opt_temp_tgt = f"sensor.{p}_optimal_temp_target"
    s_opt_vpd_min = f"sensor.{p}_optimal_vpd_min"
    s_opt_vpd_max = f"sensor.{p}_optimal_vpd_max"
    s_opt_vpd_tgt = f"sensor.{p}_optimal_vpd_target"
    s_opt_moist_min = f"sensor.{p}_optimal_moisture_min"
    s_opt_moist_max = f"sensor.{p}_optimal_moisture_max"
    s_opt_ppfd_min = f"sensor.{p}_optimal_ppfd_min"
    s_opt_ppfd_max = f"sensor.{p}_optimal_ppfd_max"
    s_opt_ec_min = f"sensor.{p}_optimal_ec_min"
    s_opt_ec_max = f"sensor.{p}_optimal_ec_max"

    s_vpd = f"sensor.{p}_air_vpd"
    s_ppfd = f"sensor.{p}_ppfd"
    s_climate_status = f"sensor.{p}_climate_status"
    s_phase_progress = f"sensor.{p}_phase_progress"
    s_phase_eta = f"sensor.{p}_phase_eta_days"
    s_cum_gdd = f"sensor.{p}_cumulative_gdd"
    s_cum_dli = f"sensor.{p}_cumulative_dli"
    s_ptr = f"sensor.{p}_ptr"

    b_phase_ready = f"binary_sensor.{p}_phase_ready"
    b_climate_opt = f"binary_sensor.{p}_climate_optimal"
    b_synced = f"binary_sensor.{p}_setpoints_synced"

    # Section 1 cards: Alerts, switcher, and Live vs Optimal Markdown table
    sec1_cards: list[str] = [
        "\n".join(
            [
                "- type: heading",
                '  heading: "Plant & Phase Control"',
                "  heading_style: title",
                "  icon: mdi:forest",
            ]
        ),
        "\n".join(
            [
                "- type: conditional",
                "  conditions:",
                "    - condition: state",
                f"      entity: {b_phase_ready}",
                '      state: "on"',
                "  card:",
                "    type: tile",
                f"    entity: {btn_advance}",
                '    name: "Next Phase Ready — Click to Advance"',
                "    icon: mdi:skip-next-circle",
                "    color: green",
            ]
        ),
        "\n".join(
            [
                "- type: conditional",
                "  conditions:",
                "    - condition: state",
                f"      entity: {b_climate_opt}",
                '      state: "off"',
                "  card:",
                "    type: tile",
                f"    entity: {s_climate_status}",
                '    name: "Climate Outside Optimal Band"',
                "    icon: mdi:alert-outline",
                "    color: amber",
            ]
        ),
    ]

    if fault_eid := entity_map.get("fault_lockout_entity"):
        status_eid = entity_map.get("watering_status_entity", fault_eid)
        sec1_cards.append(
            "\n".join(
                [
                    "- type: conditional",
                    "  conditions:",
                    "    - condition: state",
                    f"      entity: {fault_eid}",
                    '      state: "on"',
                    "  card:",
                    "    type: tile",
                    f"    entity: {status_eid}",
                    '    name: "Controller Fault Lockout"',
                    "    icon: mdi:water-pump-off",
                    "    color: red",
                ]
            )
        )

    if hum_empty_eid := entity_map.get("humidifier_empty_entity"):
        tanks_eid = entity_map.get("humidifier_tanks_entity", hum_empty_eid)
        sec1_cards.append(
            "\n".join(
                [
                    "- type: conditional",
                    "  conditions:",
                    "    - condition: state",
                    f"      entity: {hum_empty_eid}",
                    '      state: "on"',
                    "  card:",
                    "    type: tile",
                    f"    entity: {tanks_eid}",
                    '    name: "Refill Humidifier Tank"',
                    "    icon: mdi:water-alert",
                    "    color: red",
                ]
            )
        )

    sec1_cards.extend(
        [
            _tile_card(sel_plant, "Plant", icon="mdi:leaf", color="green", select_options=True),
            _tile_card(sel_phase, "Phase", icon="mdi:timeline-clock", color="teal", select_options=True),
            _tile_card(date_sow, "Sow / Start Date", icon="mdi:calendar-start", color="blue", columns=6),
            _tile_card(b_synced, "Setpoints Synced", icon="mdi:sync", color="cyan", columns=6),
            _tile_card(btn_apply, "Apply Phase", icon="mdi:upload", color="indigo", columns=4),
            _tile_card(btn_advance, "Advance Phase", icon="mdi:skip-next", color="green", columns=4),
            _tile_card(btn_reset, "Reset Cycle", icon="mdi:restart", color="red", columns=4),
            _tile_card(s_phase_progress, "Phase Progress", icon="mdi:progress-check", color="green", columns=4),
            _tile_card(s_phase_eta, "Phase ETA", icon="mdi:calendar-clock", color="blue", columns=4),
            _tile_card(s_ptr, "PTR", icon="mdi:scale-balance", color="amber", columns=4),
            _tile_card(s_cum_gdd, "Cumulative GDD", icon="mdi:thermometer-plus", color="orange", columns=6),
            _tile_card(s_cum_dli, "Cumulative DLI", icon="mdi:white-balance-sunny", color="amber", columns=6),
        ]
    )

    markdown_body = f"""{{%- set evals = state_attr('{s_climate_status}', 'evaluations') or {{}} -%}}
{{%- set milestones = state_attr('{s_climate_status}', 'milestones') or [] -%}}
{{%- set t_ev = evals.get('temperature', {{}}) -%}}
{{%- set v_ev = evals.get('vpd', {{}}) -%}}
{{%- set m_ev = evals.get('moisture', {{}}) -%}}
{{%- set p_ev = evals.get('ppfd', {{}}) -%}}
{{%- set e_ev = evals.get('ec', {{}}) -%}}
**Plant:** `{{{{ states('{sel_plant}') }}}}` · **Phase:** `{{{{ states('{sel_phase}') }}}}` · **Status:** `{{{{ states('{s_climate_status}') }}}}`

| Metric | Live | Optimal Range | Dev | Status |
| :--- | :--- | :--- | :--- | :--- |
| **Temp (°C)** | `{{{{ t_ev.get('live', '—') }}}}` | `{{{{ t_ev.get('min_val', '—') }}}}–{{{{ t_ev.get('max_val', '—') }}}}` | `{{{{ t_ev.get('deviation', '—') }}}}` | `{{{{ t_ev.get('status', 'unknown') }}}}` |
| **VPD (kPa)** | `{{{{ v_ev.get('live', '—') }}}}` | `{{{{ v_ev.get('min_val', '—') }}}}–{{{{ v_ev.get('max_val', '—') }}}}` | `{{{{ v_ev.get('deviation', '—') }}}}` | `{{{{ v_ev.get('status', 'unknown') }}}}` |
| **Moisture (%)** | `{{{{ m_ev.get('live', '—') }}}}` | `{{{{ m_ev.get('min_val', '—') }}}}–{{{{ m_ev.get('max_val', '—') }}}}` | `{{{{ m_ev.get('deviation', '—') }}}}` | `{{{{ m_ev.get('status', 'unknown') }}}}` |
| **PPFD (μmol/m²/s)** | `{{{{ p_ev.get('live', '—') }}}}` | `{{{{ p_ev.get('min_val', '—') }}}}–{{{{ p_ev.get('max_val', '—') }}}}` | `{{{{ p_ev.get('deviation', '—') }}}}` | `{{{{ p_ev.get('status', 'unknown') }}}}` |
| **EC (μS/cm)** | `{{{{ e_ev.get('live', '—') }}}}` | `{{{{ e_ev.get('min_val', '—') }}}}–{{{{ e_ev.get('max_val', '—') }}}}` | `{{{{ e_ev.get('deviation', '—') }}}}` | `{{{{ e_ev.get('status', 'unknown') }}}}` |

| Phase | Min Days | GDD Target | DLI Target | Progress |
| :--- | :--- | :--- | :--- | :--- |
{{%- for ms in milestones %}}
| {{{{ '**' if ms.get('active') else '' }}}}{{{{ ms.get('name') }}}}{{{{ '**' if ms.get('active') else '' }}}} | `{{{{ ms.get('min_days') }}}}` | `{{{{ ms.get('gdd_target') }}}}` | `{{{{ ms.get('dli_target') }}}}` | `{{{{ 'Reached' if ms.get('reached') else (ms.get('progress_pct') ~ '%') }}}}` |
{{%- endfor %}}"""

    sec1_cards.append(
        "\n".join(
            [
                "- type: markdown",
                '  title: "Live vs Optimal Ranges"',
                "  content: |",
                _indent_lines(markdown_body, 4),
            ]
        )
    )

    # Section 2 cards: 24h Optimal-Band History Graphs
    sec2_cards: list[str] = [
        "\n".join(
            [
                "- type: heading",
                f'  heading: "{hours_to_show}h Graphs vs Optimal Bands"',
                "  heading_style: title",
                "  icon: mdi:chart-line",
            ]
        )
    ]

    temp_entities: list[tuple[str, str]] = []
    for idx, st in enumerate(_as_entity_list(entity_map.get("soil_temp_entity")), 1):
        lbl = "Soil / Root Temp" if idx == 1 else f"Soil / Root Temp #{idx}"
        temp_entities.append((st, lbl))
    for idx, at in enumerate(_as_entity_list(entity_map.get("air_temp_entity")), 1):
        lbl = "Air Temp" if idx == 1 else f"Air Temp #{idx}"
        temp_entities.append((at, lbl))
    temp_entities.extend(
        [
            (s_opt_temp_min, "Optimal Min"),
            (s_opt_temp_tgt, "Target"),
            (s_opt_temp_max, "Optimal Max"),
        ]
    )
    sec2_cards.append(_history_graph_card("Temperature (°C)", temp_entities, hours_to_show))

    vpd_list = _as_entity_list(entity_map.get("air_vpd_entity"))
    vpd_lead = vpd_list[0] if len(vpd_list) == 1 else s_vpd
    vpd_entities: list[tuple[str, str]] = [
        (vpd_lead, "Live VPD"),
        (s_opt_vpd_min, "Optimal Min"),
        (s_opt_vpd_tgt, "Target"),
        (s_opt_vpd_max, "Optimal Max"),
    ]
    sec2_cards.append(_history_graph_card("VPD (kPa)", vpd_entities, hours_to_show))

    moist_entities: list[tuple[str, str]] = []
    sm_list = _as_entity_list(entity_map.get("soil_moisture_entity"))
    if len(sm_list) > 1:
        moist_entities.append((f"sensor.{p}_soil_moisture", "Soil Moisture (Median)"))
        for idx, sm in enumerate(sm_list, 1):
            moist_entities.append((sm, f"Probe #{idx}"))
    elif len(sm_list) == 1:
        moist_entities.append((sm_list[0], "Soil Moisture"))
    moist_entities.extend(
        [
            (s_opt_moist_min, "Optimal Min"),
            (s_opt_moist_max, "Optimal Max"),
        ]
    )
    sec2_cards.append(_history_graph_card("Substrate Moisture (%)", moist_entities, hours_to_show))

    ppfd_entities: list[tuple[str, str]] = [
        (s_ppfd, "Live PPFD"),
        (s_opt_ppfd_min, "Optimal Min"),
        (s_opt_ppfd_max, "Optimal Max"),
    ]
    sec2_cards.append(_history_graph_card("Light / PPFD (μmol/m²/s)", ppfd_entities, hours_to_show))

    ec_list = _as_entity_list(entity_map.get("ec_entity"))
    if ec_list:
        ec_entities: list[tuple[str, str]] = []
        if len(ec_list) > 1:
            ec_entities.append((f"sensor.{p}_soil_ec", "Live EC (Median)"))
            for idx, ec_eid in enumerate(ec_list, 1):
                ec_entities.append((ec_eid, f"Probe #{idx} EC"))
        else:
            ec_entities.append((ec_list[0], "Live EC"))
        ec_entities.extend(
            [
                (s_opt_ec_min, "Optimal Min"),
                (s_opt_ec_max, "Optimal Max"),
            ]
        )
        sec2_cards.append(_history_graph_card("Nutrient EC (μS/cm)", ec_entities, hours_to_show))

    # Section 3 cards: Optional ESPHome Controller Status & Auto Loops
    sec3_cards: list[str] = []
    optional_tiles: list[tuple[str, str, str, str]] = [
        ("auto_photoperiod_entity", "Auto Photoperiod", "mdi:clock-check-outline", "amber"),
        ("auto_heating_entity", "Auto Heating", "mdi:radiator", "deep-orange"),
        ("auto_humidifier_entity", "Auto Humidifier", "mdi:water-sync", "cyan"),
        ("auto_circulation_entity", "Auto Circulation", "mdi:weather-windy", "teal"),
        ("auto_exhaust_entity", "Auto Exhaust", "mdi:fan-chevron-up", "teal"),
        ("auto_watering_entity", "Auto Watering", "mdi:water-check-outline", "blue"),
        ("heat_duty_entity", "Heat Duty", "mdi:heating-coil", "deep-orange"),
        ("daily_pumped_entity", "Daily Pumped", "mdi:cup-water", "blue"),
        ("watering_status_entity", "Watering Status", "mdi:state-machine", "cyan"),
        ("humidifier_tanks_entity", "Humidifier Tanks", "mdi:water-percent", "light-blue"),
    ]
    for key, label, icon, color in optional_tiles:
        if eid := entity_map.get(key):
            sec3_cards.append(_tile_card(eid, label, icon=icon, color=color, columns=6))

    sections: list[str] = []
    if include_schematic:
        sections.append(_schematic_section(entity_map, p))
    sections.extend(
        [
            "      - type: grid\n        cards:\n" + "\n\n".join(_indent_lines(c, 10) for c in sec1_cards),
            "      - type: grid\n        cards:\n" + "\n\n".join(_indent_lines(c, 10) for c in sec2_cards),
        ]
    )
    if sec3_cards:
        sec3_header = "\n".join(
            [
                "- type: heading",
                '  heading: "ESPHome Controller Status"',
                "  heading_style: title",
                "  icon: mdi:chip",
            ]
        )
        sec3_all = [sec3_header] + sec3_cards
        sections.append(
            "      - type: grid\n        cards:\n" + "\n\n".join(_indent_lines(c, 10) for c in sec3_all)
        )

    slug = "".join(ch.lower() if ch.isalnum() else "-" for ch in title).strip("-") or "growbox"
    header = "\n".join(
        [
            f"title: {_q(title)}",
            "views:",
            f"  - title: {_q(title)}",
            f"    path: {slug}",
            "    icon: mdi:forest",
            "    type: sections",
            "    max_columns: 3",
            "    sections:",
        ]
    )
    return header + "\n" + "\n\n".join(sections) + "\n"
