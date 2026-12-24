/**
 * GrowBox Schematic Card (custom:growbox-schematic-card)
 * Bundled with hass-growbox-companion v1.2.0
 *
 * Interactive 21:9 2.5D isometric cutaway schematic with automatic dome-lid
 * switching by phenological phase and 4-state color-coded telemetry badges.
 */

const CARD_VERSION = "1.2.0";
const STATIC_BASE = "/growbox_companion/static";

const DEFAULT_CONFIG = {
  phase_entity: "select.small_growbox_phase",
  climate_status_entity: "sensor.small_growbox_climate_status",
  dome_phases: ["germination"],
  open_image: `${STATIC_BASE}/schematic_open.webp?v=${CARD_VERSION}`,
  dome_image: `${STATIC_BASE}/schematic_dome.webp?v=${CARD_VERSION}`,
  max_height: 450,

  lamp_switch_entity: "switch.controller_phyto_lamp",
  lamp_auto_entity: "switch.controller_auto_photoperiod",
  illuminance_entity: "sensor.small_growbox_canopy_illuminance_smooth",

  air_vpd_entity: "sensor.controller_air_vpd",

  soil_moisture_entity: "sensor.small_growbox_plant_sensor_bab8_moisture",

  heat_duty_entity: "sensor.controller_heat_mat_ssr_duty",
  heat_switch_entity: "switch.controller_heat_mat",
  heat_auto_entity: "switch.controller_auto_heating_ssr",
  overheat_entity: "binary_sensor.controller_overheat_active",

  humidifier_switch_entity: "switch.controller_humidifiers",
  humidifier_auto_entity: "switch.controller_auto_humidifier_vpd",
  humidifier_tanks_entity: "sensor.controller_humidifier_tanks",
  humidifier_empty_entity: "binary_sensor.controller_humidifier_empty",
  humidifier_lockout_entity: "binary_sensor.controller_humidifier_lockout",

  circulation_fan_entity: "fan.controller_circulation_fan",
  circulation_auto_entity: "switch.controller_auto_circulation",

  exhaust_fan_entity: "fan.controller_exhaust_fan",
  exhaust_auto_entity: "switch.controller_auto_exhaust",

  pump_switch_entity: "switch.controller_pump",
  pump_auto_entity: "switch.controller_auto_watering",
  pump_pulse_entity: "button.controller_manual_pulse",
  daily_pumped_entity: "sensor.controller_daily_pumped",
  watering_lockout_entity: "binary_sensor.controller_watering_lockout",
  fault_lockout_entity: "binary_sensor.controller_fault_lockout",
};

// Coordinates in % of the 21:9 (1680x720) canvas:
// bx/by = badge center %, ax/ay = hardware anchor point %
const NODE_LAYOUT = [
  {
    key: "lamp",
    label: "Phyto Lamp",
    icon: "mdi:white-balance-sunny",
    bx: 35.5,
    by: 13.5,
    ax: 48.5,
    ay: 33.5,
    color: "#f59e0b",
  },
  {
    key: "air",
    label: "Box Air VPD (DHT21)",
    icon: "mdi:water-sync",
    bx: 22.5,
    by: 33.5,
    ax: 42.6,
    ay: 45.5,
    color: "#38bdf8",
  },
  {
    key: "pump",
    label: "Sub-Irrigation Pump (12V R385)",
    icon: "mdi:water-pump",
    bx: 18.5,
    by: 53.0,
    ax: 29.8,
    ay: 52.0,
    color: "#3b82f6",
  },
  {
    key: "cassette",
    label: "Seedling Cassette (BAB8)",
    icon: "mdi:sprout",
    bx: 36.5,
    by: 90.0,
    ax: 46.5,
    ay: 66.0,
    color: "#22c55e",
  },
  {
    key: "heat_mat",
    label: "Root-Zone Heat Mat (SSR)",
    icon: "mdi:heating-coil",
    bx: 57.5,
    by: 90.0,
    ax: 56.5,
    ay: 75.8,
    color: "#f97316",
  },
  {
    key: "exhaust",
    label: "Exhaust Fan (12V)",
    icon: "mdi:fan-chevron-up",
    bx: 75.0,
    by: 27.5,
    ax: 61.2,
    ay: 31.5,
    color: "#14b8a6",
  },
  {
    key: "circulation",
    label: "Mist Blower (12V)",
    icon: "mdi:fan",
    bx: 76.5,
    by: 52.5,
    ax: 61.8,
    ay: 57.5,
    color: "#14b8a6",
    spinWhenActive: true,
  },
  {
    key: "humidifiers",
    label: "2x Ultrasonic Humidifiers",
    icon: "mdi:air-humidifier",
    bx: 77.5,
    by: 75.5,
    ax: 68.5,
    ay: 74.5,
    color: "#06b6d4",
  },
];

const COLOR_OFF = "#64748b";
const COLOR_WARN = "#eab308";
const COLOR_FAULT = "#ef4444";

function isValidState(st) {
  return st && st.state !== "unavailable" && st.state !== "unknown" && st.state !== "";
}

function readNum(st) {
  if (!isValidState(st)) return null;
  const n = Number(st.state);
  return Number.isFinite(n) ? n : null;
}

function asEntityList(entityOrList) {
  if (!entityOrList) return [];
  if (Array.isArray(entityOrList)) return entityOrList.filter(Boolean);
  if (typeof entityOrList === "string") {
    return entityOrList.split(",").map((s) => s.trim()).filter(Boolean);
  }
  return [];
}

function readPoolMedian(states, entityOrList, minValid = -Infinity, maxValid = Infinity) {
  const eids = asEntityList(entityOrList);
  const valid = [];
  for (const eid of eids) {
    const n = readNum(states[eid]);
    if (n !== null && n >= minValid && n <= maxValid) {
      valid.push(n);
    }
  }
  if (valid.length === 0) return null;
  valid.sort((a, b) => a - b);
  const mid = Math.floor(valid.length / 2);
  return valid.length % 2 === 1 ? valid[mid] : 0.5 * (valid[mid - 1] + valid[mid]);
}

class GrowboxSchematicCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = { ...DEFAULT_CONFIG };
    this._hass = null;
    this._built = false;
    this._lastSig = "";
    this._els = {};
  }

  setConfig(config) {
    this._config = {
      ...DEFAULT_CONFIG,
      ...(config || {}),
    };
    this._lastSig = "";
    if (this._built) {
      this._applyConfigAttrs();
      if (this._hass) this._updateStates();
    }
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._built) {
      this._buildDom();
      this._applyConfigAttrs();
    }
    this._updateStates();
  }

  getCardSize() {
    return 5;
  }

  getGridOptions() {
    return {
      columns: "full",
      min_columns: 12,
    };
  }

  _watchedEntityIds() {
    const c = this._config;
    const raw = [
      c.phase_entity,
      c.climate_status_entity,
      c.lamp_switch_entity,
      c.lamp_auto_entity,
      ...asEntityList(c.illuminance_entity),
      ...asEntityList(c.air_vpd_entity),
      ...asEntityList(c.soil_moisture_entity),
      c.heat_duty_entity,
      c.heat_switch_entity,
      c.heat_auto_entity,
      c.overheat_entity,
      c.humidifier_switch_entity,
      c.humidifier_auto_entity,
      c.humidifier_tanks_entity,
      c.humidifier_empty_entity,
      c.humidifier_lockout_entity,
      c.circulation_fan_entity,
      c.circulation_auto_entity,
      c.exhaust_fan_entity,
      c.exhaust_auto_entity,
      c.pump_switch_entity,
      c.pump_auto_entity,
      c.pump_pulse_entity,
      c.daily_pumped_entity,
      c.watering_lockout_entity,
      c.fault_lockout_entity,
    ];
    return raw.filter(Boolean);
  }

  _computeSignature(hass) {
    const parts = [];
    for (const eid of this._watchedEntityIds()) {
      const st = hass.states[eid];
      if (!st) {
        parts.push(`${eid}:~`);
        continue;
      }
      const pct = st.attributes?.percentage ?? "";
      const pid = st.attributes?.phase_id ?? "";
      const ev = eid === this._config.climate_status_entity
        ? JSON.stringify(st.attributes?.evaluations ?? {})
        : "";
      parts.push(`${eid}:${st.state}:${pct}:${pid}:${ev}`);
    }
    return parts.join("|");
  }

  _buildDom() {
    const svgW = 1000;
    const svgH = 428.5714;

    const svgNodes = NODE_LAYOUT.map((n) => {
      const x1 = ((n.bx / 100) * svgW).toFixed(2);
      const y1 = ((n.by / 100) * svgH).toFixed(2);
      const x2 = ((n.ax / 100) * svgW).toFixed(2);
      const y2 = ((n.ay / 100) * svgH).toFixed(2);
      return `
        <g id="g-${n.key}" data-mode="off" style="--c: ${n.color}">
          <circle class="halo" cx="${x2}" cy="${y2}" r="18"></circle>
          <line class="leader" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"></line>
          <circle class="anchor-outer" cx="${x2}" cy="${y2}" r="5.2"></circle>
          <circle class="anchor-core" cx="${x2}" cy="${y2}" r="2.1"></circle>
        </g>
      `;
    }).join("");

    const badgeNodes = NODE_LAYOUT.map((n) => `
      <button
        type="button"
        class="badge"
        id="badge-${n.key}"
        data-key="${n.key}"
        data-mode="off"
        style="left: ${n.bx}%; top: ${n.by}%; --c: ${n.color};"
        aria-label="${n.label}"
      >
        <span class="dot"></span>
        <ha-icon class="icon ${n.spinWhenActive ? "can-spin" : ""}" icon="${n.icon}"></ha-icon>
        <span class="val">--</span>
        <span class="tag">AUTO</span>
      </button>
    `).join("");

    this.shadowRoot.innerHTML = `
      <style>
        :host {
          display: block;
        }
        ha-card {
          background: linear-gradient(90deg, #18202a 0%, #18202b 50%, #19212c 100%);
          overflow: hidden;
          position: relative;
        }
        .viewport {
          width: 100%;
          overflow: hidden;
        }
        .stage {
          position: relative;
          width: 100%;
          max-width: var(--stage-max-w, 1050px);
          aspect-ratio: 21 / 9;
          margin: 0 auto;
          user-select: none;
          -webkit-user-select: none;
          container-type: inline-size;
        }
        .bg {
          position: absolute;
          inset: 0;
          width: 100%;
          height: 100%;
          object-fit: cover;
          display: block;
          pointer-events: none;
          -webkit-mask-image: linear-gradient(90deg, transparent 0%, #000 2.5%, #000 97.5%, transparent 100%);
          mask-image: linear-gradient(90deg, transparent 0%, #000 2.5%, #000 97.5%, transparent 100%);
        }
        .bg-dome {
          opacity: 0;
          transition: opacity 260ms ease;
        }
        .bg-dome.visible {
          opacity: 1;
        }
        svg.leaders {
          position: absolute;
          inset: 0;
          width: 100%;
          height: 100%;
          pointer-events: none;
          overflow: visible;
        }
        svg.leaders .leader {
          stroke: var(--c);
          stroke-width: 1.7;
          stroke-linecap: round;
          opacity: 0.24;
          transition: stroke 200ms ease, opacity 200ms ease, stroke-width 200ms ease;
        }
        svg.leaders g[data-mode="active"] .leader {
          opacity: 0.92;
          stroke-width: 2.1;
        }
        svg.leaders g[data-mode="auto"] .leader {
          opacity: 0.46;
          stroke-dasharray: 4.5 4;
          stroke-width: 1.5;
        }
        svg.leaders g[data-mode="off"] .leader {
          stroke: ${COLOR_OFF};
          opacity: 0.24;
        }
        svg.leaders g[data-mode="warn"] .leader {
          stroke: ${COLOR_WARN};
          opacity: 0.95;
          stroke-width: 2.2;
        }
        svg.leaders g[data-mode="fault"] .leader {
          stroke: ${COLOR_FAULT};
          opacity: 0.98;
          stroke-width: 2.4;
        }
        svg.leaders .halo {
          fill: var(--c);
          opacity: 0;
          transform-box: fill-box;
          transform-origin: center;
          transition: opacity 240ms ease;
        }
        svg.leaders g[data-mode="active"] .halo {
          opacity: 0.24;
          animation: pulse-halo 2.6s ease-in-out infinite;
        }
        svg.leaders g[data-mode="warn"] .halo {
          fill: ${COLOR_WARN};
          opacity: 0.26;
        }
        svg.leaders g[data-mode="fault"] .halo {
          fill: ${COLOR_FAULT};
          opacity: 0.34;
          animation: pulse-halo 1.3s ease-in-out infinite;
        }
        svg.leaders .anchor-outer {
          fill: #0f1724;
          stroke: var(--c);
          stroke-width: 2;
          transition: fill 200ms ease, stroke 200ms ease;
        }
        svg.leaders g[data-mode="active"] .anchor-outer {
          fill: var(--c);
          stroke: #ffffff;
          stroke-width: 1.6;
        }
        svg.leaders g[data-mode="off"] .anchor-outer {
          stroke: ${COLOR_OFF};
        }
        svg.leaders g[data-mode="warn"] .anchor-outer {
          fill: ${COLOR_WARN};
          stroke: #ffffff;
        }
        svg.leaders g[data-mode="fault"] .anchor-outer {
          fill: ${COLOR_FAULT};
          stroke: #ffffff;
        }
        svg.leaders .anchor-core {
          fill: transparent;
          transition: fill 200ms ease;
        }
        svg.leaders g[data-mode="active"] .anchor-core,
        svg.leaders g[data-mode="warn"] .anchor-core,
        svg.leaders g[data-mode="fault"] .anchor-core {
          fill: #ffffff;
        }
        svg.leaders g[data-mode="auto"] .anchor-core {
          fill: var(--c);
        }

        .badges {
          position: absolute;
          inset: 0;
          pointer-events: none;
        }
        .badge {
          position: absolute;
          transform: translate(-50%, -50%);
          pointer-events: auto;
          display: inline-flex;
          align-items: center;
          gap: clamp(4px, 0.65cqw, 7px);
          padding: clamp(3px, 0.5cqw, 6px) clamp(7px, 1.0cqw, 11px);
          border-radius: 999px;
          background: rgba(15, 23, 36, 0.88);
          backdrop-filter: blur(8px);
          -webkit-backdrop-filter: blur(8px);
          border: 1.4px solid rgba(100, 116, 139, 0.36);
          color: #e2e8f0;
          font-family: var(--paper-font-body1_-_font-family, inherit);
          font-size: clamp(10.5px, 1.22cqw, 13px);
          font-weight: 600;
          line-height: 1;
          white-space: nowrap;
          cursor: pointer;
          outline: none;
          box-shadow: 0 3px 10px rgba(0, 0, 0, 0.42);
          transition:
            transform 150ms ease,
            border-color 200ms ease,
            background-color 200ms ease,
            box-shadow 200ms ease,
            color 200ms ease;
          touch-action: manipulation;
        }
        .badge:hover {
          transform: translate(-50%, -50%) scale(1.04);
        }
        .badge:active,
        .badge.pulsed {
          transform: translate(-50%, -50%) scale(0.96);
        }
        .badge .dot {
          width: clamp(6px, 0.72cqw, 8px);
          height: clamp(6px, 0.72cqw, 8px);
          border-radius: 50%;
          flex-shrink: 0;
          box-sizing: border-box;
          background: ${COLOR_OFF};
          transition: background-color 200ms ease, box-shadow 200ms ease, border-color 200ms ease;
        }
        .badge .icon {
          --mdc-icon-size: clamp(13px, 1.5cqw, 16px);
          color: #94a3b8;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          transition: color 200ms ease;
        }
        .badge .val {
          letter-spacing: 0.01em;
          font-variant-numeric: tabular-nums;
        }
        .badge .tag {
          display: none;
          font-size: clamp(8px, 0.85cqw, 9.5px);
          font-weight: 700;
          letter-spacing: 0.05em;
          padding: 1.5px 4px;
          border-radius: 4px;
          background: rgba(148, 163, 184, 0.14);
          color: #cbd5e1;
        }

        /* Mode: ACTIVE (physically conducting / sensor optimal) */
        .badge[data-mode="active"] {
          border-color: var(--c);
          background: color-mix(in srgb, var(--c) 16%, rgba(15, 23, 36, 0.9));
          box-shadow:
            0 3px 12px rgba(0, 0, 0, 0.48),
            0 0 14px color-mix(in srgb, var(--c) 36%, transparent);
          color: #f8fafc;
        }
        .badge[data-mode="active"] .dot {
          background: var(--c);
          box-shadow: 0 0 7px var(--c);
        }
        .badge[data-mode="active"] .icon {
          color: var(--c);
        }
        .badge[data-mode="active"] .icon.can-spin {
          animation: fan-spin 1.8s linear infinite;
        }

        /* Mode: AUTO STANDBY (Auto loop armed, output currently 0% / off) */
        .badge[data-mode="auto"] {
          border-style: dashed;
          border-color: color-mix(in srgb, var(--c) 55%, #475569);
          background: rgba(15, 23, 36, 0.86);
          color: #cbd5e1;
        }
        .badge[data-mode="auto"] .dot {
          background: transparent;
          border: 1.6px solid var(--c);
        }
        .badge[data-mode="auto"] .icon {
          color: color-mix(in srgb, var(--c) 72%, #94a3b8);
        }
        .badge[data-mode="auto"] .tag {
          display: inline-block;
          color: color-mix(in srgb, var(--c) 80%, #e2e8f0);
        }

        /* Mode: OFF (Manual & Auto both off / sensor unavailable) */
        .badge[data-mode="off"] {
          border-color: rgba(100, 116, 139, 0.3);
          background: rgba(15, 23, 36, 0.74);
          color: #94a3b8;
        }
        .badge[data-mode="off"] .dot {
          background: ${COLOR_OFF};
        }
        .badge[data-mode="off"] .icon {
          color: ${COLOR_OFF};
        }

        /* Mode: WARNING (e.g. 1/2 tank empty or climate warning) */
        .badge[data-mode="warn"] {
          border-color: ${COLOR_WARN};
          background: rgba(66, 48, 12, 0.86);
          box-shadow: 0 0 12px rgba(234, 179, 8, 0.34);
          color: #fef9c3;
        }
        .badge[data-mode="warn"] .dot {
          background: ${COLOR_WARN};
          box-shadow: 0 0 7px ${COLOR_WARN};
        }
        .badge[data-mode="warn"] .icon {
          color: ${COLOR_WARN};
        }

        /* Mode: FAULT (e.g. 2/2 empty, pump lockout, overheat, climate stress) */
        .badge[data-mode="fault"] {
          border-color: ${COLOR_FAULT};
          background: rgba(69, 18, 24, 0.88);
          box-shadow: 0 0 14px rgba(239, 68, 68, 0.45);
          color: #fee2e2;
        }
        .badge[data-mode="fault"] .dot {
          background: ${COLOR_FAULT};
          box-shadow: 0 0 8px ${COLOR_FAULT};
          animation: pulse-dot 1.2s ease-in-out infinite;
        }
        .badge[data-mode="fault"] .icon {
          color: ${COLOR_FAULT};
        }

        @media (max-width: 640px) {
          .stage {
            width: 124%;
            max-width: none;
            margin-left: -12%;
          }
          .badge .tag {
            display: none !important;
          }
        }

        @keyframes fan-spin {
          from { transform: rotate(0deg); }
          to { transform: rotate(360deg); }
        }
        @keyframes pulse-halo {
          0%, 100% { opacity: 0.16; transform: scale(0.92); }
          50% { opacity: 0.34; transform: scale(1.12); }
        }
        @keyframes pulse-dot {
          0%, 100% { opacity: 1; }
          50% { opacity: 0.35; }
        }
      </style>
      <ha-card>
        <div class="viewport">
          <div class="stage" id="stage">
            <img class="bg bg-open" id="img-open" alt="GrowBox Schematic Open" decoding="async" />
            <img class="bg bg-dome" id="img-dome" alt="GrowBox Schematic With Dome" decoding="async" />
            <svg class="leaders" viewBox="0 0 ${svgW} ${svgH}" preserveAspectRatio="none">
              ${svgNodes}
            </svg>
            <div class="badges">
              ${badgeNodes}
            </div>
          </div>
        </div>
      </ha-card>
    `;

    this._els.stage = this.shadowRoot.getElementById("stage");
    this._els.imgOpen = this.shadowRoot.getElementById("img-open");
    this._els.imgDome = this.shadowRoot.getElementById("img-dome");
    this._els.nodes = {};

    for (const n of NODE_LAYOUT) {
      const badge = this.shadowRoot.getElementById(`badge-${n.key}`);
      const g = this.shadowRoot.getElementById(`g-${n.key}`);
      const val = badge.querySelector(".val");
      this._els.nodes[n.key] = { badge, g, val };
      this._attachInteractions(badge, n.key);
    }

    this._built = true;
  }

  _applyConfigAttrs() {
    if (!this._built) return;
    const maxH = Number(this._config.max_height) || 450;
    const maxW = Math.round((maxH * 21) / 9);
    this._els.stage.style.setProperty("--stage-max-w", `${maxW}px`);

    const openSrc = this._config.open_image || DEFAULT_CONFIG.open_image;
    const domeSrc = this._config.dome_image || DEFAULT_CONFIG.dome_image;
    if (this._els.imgOpen.getAttribute("src") !== openSrc) {
      this._els.imgOpen.setAttribute("src", openSrc);
    }
    if (this._els.imgDome.getAttribute("src") !== domeSrc) {
      this._els.imgDome.setAttribute("src", domeSrc);
    }
  }

  _attachInteractions(badge, key) {
    let holdTimer = null;
    let held = false;
    let moved = false;
    let startX = 0;
    let startY = 0;

    const clearHold = () => {
      if (holdTimer !== null) {
        clearTimeout(holdTimer);
        holdTimer = null;
      }
    };

    badge.addEventListener("pointerdown", (ev) => {
      if (ev.pointerType === "mouse" && ev.button !== 0) return;
      held = false;
      moved = false;
      startX = ev.clientX;
      startY = ev.clientY;
      clearHold();
      holdTimer = setTimeout(() => {
        holdTimer = null;
        if (!moved) {
          held = true;
          badge.classList.add("pulsed");
          setTimeout(() => badge.classList.remove("pulsed"), 220);
          this.dispatchEvent(new CustomEvent("haptic", { detail: "medium", bubbles: true, composed: true }));
          this._handleHold(key);
        }
      }, 520);
    });

    badge.addEventListener("pointermove", (ev) => {
      if (holdTimer === null) return;
      if (Math.hypot(ev.clientX - startX, ev.clientY - startY) > 10) {
        moved = true;
        clearHold();
      }
    });

    badge.addEventListener("pointerup", (ev) => {
      if (ev.pointerType === "mouse" && ev.button !== 0) return;
      const wasHeld = held;
      const wasMoved = moved;
      clearHold();
      if (!wasHeld && !wasMoved) {
        this._handleTap(key);
      }
    });

    badge.addEventListener("pointercancel", clearHold);
    badge.addEventListener("pointerleave", clearHold);
    badge.addEventListener("contextmenu", (ev) => ev.preventDefault());
    badge.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        this._handleTap(key);
      }
    });
  }

  _openMoreInfo(entityId) {
    if (!entityId || !this._hass) return;
    this.dispatchEvent(
      new CustomEvent("hass-more-info", {
        detail: { entityId },
        bubbles: true,
        composed: true,
      })
    );
  }

  _handleTap(key) {
    if (!this._hass) return;
    const c = this._config;
    const map = {
      lamp: c.lamp_switch_entity || asEntityList(c.illuminance_entity)[0],
      air: asEntityList(c.air_vpd_entity)[0],
      pump: c.pump_switch_entity || c.daily_pumped_entity,
      cassette: asEntityList(c.soil_moisture_entity)[0],
      heat_mat: c.heat_duty_entity || c.heat_auto_entity || c.heat_switch_entity,
      exhaust: c.exhaust_fan_entity,
      circulation: c.circulation_fan_entity,
      humidifiers: c.humidifier_switch_entity || c.humidifier_tanks_entity,
    };
    const eid = map[key];
    if (eid) this._openMoreInfo(eid);
  }

  _handleHold(key) {
    if (!this._hass) return;
    const c = this._config;
    const states = this._hass.states;
    switch (key) {
      case "lamp":
        if (c.lamp_switch_entity && states[c.lamp_switch_entity]) {
          this._hass.callService("switch", "toggle", { entity_id: c.lamp_switch_entity });
        }
        break;
      case "heat_mat": {
        const target = (c.heat_auto_entity && states[c.heat_auto_entity])
          ? c.heat_auto_entity
          : c.heat_switch_entity;
        if (target && states[target]) {
          this._hass.callService("switch", "toggle", { entity_id: target });
        }
        break;
      }
      case "humidifiers":
        if (c.humidifier_switch_entity && states[c.humidifier_switch_entity]) {
          this._hass.callService("switch", "toggle", { entity_id: c.humidifier_switch_entity });
        }
        break;
      case "exhaust":
        if (c.exhaust_fan_entity && states[c.exhaust_fan_entity]) {
          this._hass.callService("fan", "toggle", { entity_id: c.exhaust_fan_entity });
        }
        break;
      case "circulation":
        if (c.circulation_fan_entity && states[c.circulation_fan_entity]) {
          this._hass.callService("fan", "toggle", { entity_id: c.circulation_fan_entity });
        }
        break;
      case "pump":
        if (c.pump_pulse_entity && states[c.pump_pulse_entity]) {
          this._hass.callService("button", "press", { entity_id: c.pump_pulse_entity });
        } else if (c.pump_switch_entity && states[c.pump_switch_entity]) {
          this._hass.callService("switch", "toggle", { entity_id: c.pump_switch_entity });
        }
        break;
      case "cassette":
        this._openMoreInfo(c.phase_entity || c.soil_moisture_entity);
        break;
      case "air":
        this._openMoreInfo(c.air_vpd_entity);
        break;
      default:
        break;
    }
  }

  _isDomeInstalled(states) {
    const c = this._config;
    const phObj = c.phase_entity ? states[c.phase_entity] : null;
    if (!isValidState(phObj)) return false;
    const domeList = Array.isArray(c.dome_phases)
      ? c.dome_phases.map((s) => String(s).toLowerCase())
      : ["germination"];
    const phaseId = phObj.attributes?.phase_id;
    if (phaseId) {
      return domeList.includes(String(phaseId).toLowerCase());
    }
    const raw = String(phObj.state).toLowerCase();
    return (
      domeList.some((d) => raw.includes(d)) ||
      raw.includes("прораст") ||
      raw.includes("пророст")
    );
  }

  _setNodeState(key, mode, text, tooltip) {
    const el = this._els.nodes[key];
    if (!el) return;
    if (el.badge.dataset.mode !== mode) el.badge.dataset.mode = mode;
    if (el.g.dataset.mode !== mode) el.g.dataset.mode = mode;
    if (el.val.textContent !== text) el.val.textContent = text;
    if (tooltip && el.badge.getAttribute("title") !== tooltip) {
      el.badge.setAttribute("title", tooltip);
    }
  }

  _updateStates() {
    const hass = this._hass;
    if (!hass || !this._built) return;

    const sig = this._computeSignature(hass);
    if (sig === this._lastSig) return;
    this._lastSig = sig;

    const st = hass.states;
    const c = this._config;

    // 1. Background dome lid visibility
    const hasDome = this._isDomeInstalled(st);
    this._els.imgDome.classList.toggle("visible", hasDome);

    const evals = st[c.climate_status_entity]?.attributes?.evaluations || {};

    // 2. Phyto Lamp
    {
      const sw = st[c.lamp_switch_entity];
      const auto = st[c.lamp_auto_entity];
      const lux = readPoolMedian(st, c.illuminance_entity, 0, 1000000);
      const isOn = sw?.state === "on";
      const isAuto = auto?.state === "on";
      const mode = isOn ? "active" : isAuto ? "auto" : "off";
      const txt = lux !== null ? `${Math.round(lux)} lx` : isOn ? "ON" : "OFF";
      this._setNodeState("lamp", mode, txt, `Phyto Lamp: ${isOn ? "ON" : isAuto ? "AUTO (Standby)" : "OFF"} · Hold to toggle`);
    }

    // 3. Air VPD (DHT21)
    {
      const vpd = readPoolMedian(st, c.air_vpd_entity, 0, 10);
      const vStatus = evals?.vpd?.status;
      let mode = "off";
      if (vpd !== null) {
        mode = vStatus === "stress" ? "fault" : vStatus === "warning" ? "warn" : "active";
      }
      const txt = vpd !== null ? `${vpd.toFixed(2)} kPa` : "-- kPa";
      this._setNodeState("air", mode, txt, `Box Air VPD (DHT21): ${txt}`);
    }

    // 4. Water Pump (12V R385)
    {
      const sw = st[c.pump_switch_entity];
      const auto = st[c.pump_auto_entity];
      const pumped = readNum(st[c.daily_pumped_entity]);
      const fault = st[c.watering_lockout_entity]?.state === "on" || st[c.fault_lockout_entity]?.state === "on";
      const isOn = sw?.state === "on";
      const isAuto = auto?.state === "on";
      const mode = fault ? "fault" : isOn ? "active" : isAuto ? "auto" : "off";
      const txt = fault ? "LOCK" : pumped !== null ? `${Math.round(pumped)} mL` : isOn ? "ON" : "0 mL";
      this._setNodeState(
        "pump",
        mode,
        txt,
        `Sub-Irrigation Pump: ${fault ? "LOCKOUT" : isOn ? "PUMPING" : isAuto ? "AUTO" : "OFF"} · Hold for manual pulse`
      );
    }

    // 5. Seedling Cassette (Multi-Probe Median)
    {
      const moist = readPoolMedian(st, c.soil_moisture_entity, 5, 100);
      const mStatus = evals?.moisture?.status;
      let mode = "off";
      if (moist !== null) {
        mode = mStatus === "stress" ? "fault" : mStatus === "warning" ? "warn" : "active";
      }
      const txt = moist !== null ? `${Math.round(moist)}%` : "--%";
      const domeLabel = hasDome ? "Dome ON" : "Open";
      this._setNodeState("cassette", mode, txt, `Seedling Cassette (${domeLabel}): ${txt} moisture`);
    }

    // 6. Heating Mat (SSR TPI)
    {
      const duty = readNum(st[c.heat_duty_entity]);
      const sw = st[c.heat_switch_entity];
      const auto = st[c.heat_auto_entity];
      const overheat = st[c.overheat_entity]?.state === "on";
      const manualOn = sw?.state === "on";
      const isAuto = auto?.state === "on";
      const effPct = manualOn && (!duty || duty <= 0) ? 100 : Math.max(0, Math.round(duty || 0));
      const mode = overheat ? "fault" : effPct > 0 || manualOn ? "active" : isAuto ? "auto" : "off";
      const txt = overheat ? "HOT" : `${effPct}%`;
      this._setNodeState(
        "heat_mat",
        mode,
        txt,
        `Heat Mat SSR: ${overheat ? "OVERHEAT CUTOFF" : `${effPct}% duty (${isAuto ? "Auto TPI" : manualOn ? "Manual ON" : "OFF"})`} · Hold to toggle Auto`
      );
    }

    // 7. Exhaust Fan (12V)
    {
      const fanObj = st[c.exhaust_fan_entity];
      const auto = st[c.exhaust_auto_entity];
      const isOn = fanObj?.state === "on";
      const isAuto = auto?.state === "on";
      const pct = isOn ? Math.round(Number(fanObj?.attributes?.percentage ?? 100)) : 0;
      const mode = isOn && pct > 0 ? "active" : isAuto ? "auto" : "off";
      const txt = `${pct}%`;
      this._setNodeState("exhaust", mode, txt, `Exhaust Fan: ${isOn ? `${pct}%` : isAuto ? "AUTO (0%)" : "OFF"} · Hold to toggle`);
    }

    // 8. Circulation / Mist Snail Blower (12V)
    {
      const fanObj = st[c.circulation_fan_entity];
      const auto = st[c.circulation_auto_entity];
      const isOn = fanObj?.state === "on";
      const isAuto = auto?.state === "on";
      const pct = isOn ? Math.round(Number(fanObj?.attributes?.percentage ?? 100)) : 0;
      const mode = isOn && pct > 0 ? "active" : isAuto ? "auto" : "off";
      const txt = `${pct}%`;
      this._setNodeState("circulation", mode, txt, `Mist Snail Blower: ${isOn ? `${pct}%` : isAuto ? "AUTO (0%)" : "OFF"} · Hold to toggle`);
    }

    // 9. 2x Ultrasonic Humidifiers
    {
      const sw = st[c.humidifier_switch_entity];
      const auto = st[c.humidifier_auto_entity];
      const tanksObj = st[c.humidifier_tanks_entity];
      const tanks = isValidState(tanksObj) ? String(tanksObj.state) : "";
      const emptyFlag = st[c.humidifier_empty_entity]?.state === "on";
      const lockoutFlag = st[c.humidifier_lockout_entity]?.state === "on";
      const isOn = sw?.state === "on";
      const isAuto = auto?.state === "on";
      const isFault = emptyFlag || lockoutFlag || tanks.includes("2/2 Empty") || tanks.includes("0/2");
      const isWarn = !isFault && tanks.includes("1/2");
      const mode = isFault ? "fault" : isWarn ? "warn" : isOn ? "active" : isAuto ? "auto" : "off";
      const txt = tanks || (isOn ? "ON" : "OFF");
      this._setNodeState(
        "humidifiers",
        mode,
        txt,
        `2x Humidifiers: ${isOn ? "MISTING" : isAuto ? "AUTO (Standby)" : "OFF"} · Tanks: ${txt} · Hold to toggle`
      );
    }
  }
}

if (!customElements.get("growbox-schematic-card")) {
  customElements.define("growbox-schematic-card", GrowboxSchematicCard);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "growbox-schematic-card")) {
  window.customCards.push({
    type: "growbox-schematic-card",
    name: "GrowBox Schematic Card",
    description: "2.5D GrowBox schematic with phase-driven dome lid and live telemetry overlays.",
    preview: true,
  });
}
