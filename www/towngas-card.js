/* Towngas Home Assistant Lovelace Card — Theme-Adaptive & Auto-Registered */

const CARD_VERSION = "0.13.0";
const SENSOR_KEYS = [
  "account_balance",
  "arrears",
  "latest_bill",
  "bill_history",
  "gas_meter_reading",
  "current_gas_price",
  "daily_gas_usage",
  "previous_gas_usage",
  "previous_gas_cost",
  "previous_gas_unit_price",
  "recent_year_gas_usage",
  "recent_year_gas_cost",
  "current_year_gas_usage",
  "current_year_gas_cost",
];

const HTML_ESCAPE_MAP = {
  "\x26": "\x26amp;",
  "\x3c": "\x26lt;",
  "\x3e": "\x26gt;",
  "\x22": "\x26quot;",
  "\x27": "\x26#39;",
};

function escapeHtml(value) {
  return String(value ?? "").replace(
    /[\x26\x3c\x3e\x22\x27]/g,
    (ch) => HTML_ESCAPE_MAP[ch]
  );
}

function toNumber(val) {
  if (val === null || val === undefined || val === "" || val === "unknown" || val === "unavailable") {
    return null;
  }
  const num = Number(val);
  return Number.isFinite(num) ? num : null;
}

function fmtMoney(val) {
  const num = toNumber(val);
  return num === null ? "--" : `¥${num.toFixed(2)}`;
}

function fmtNum(val, digits = 2) {
  const num = toNumber(val);
  return num === null ? "--" : num.toFixed(digits);
}

function fmtMonth(raw) {
  const digits = String(raw || "").replace(/\D/g, "");
  if (digits.length >= 6) {
    return `${digits.slice(0, 4)}-${digits.slice(4, 6)}`;
  }
  return String(raw || "--");
}

function fmtShortMonth(raw) {
  const digits = String(raw || "").replace(/\D/g, "");
  if (digits.length >= 6) {
    return `${Number(digits.slice(4, 6))}月`;
  }
  return String(raw || "");
}

function fmtShortDate(raw) {
  const text = String(raw || "");
  if (/^\d{4}-\d{2}-\d{2}/.test(text)) {
    return text.slice(5, 10);
  }
  return text;
}

function inferSensorKey(entityId, stateObj) {
  if (stateObj?.attributes?.sensor_key) {
    return stateObj.attributes.sensor_key;
  }
  const lowerId = String(entityId || "").toLowerCase();
  for (const key of SENSOR_KEYS) {
    if (lowerId.endsWith(`_${key}`)) {
      return key;
    }
  }
  const attrs = stateObj?.attributes || {};
  if ("chart_history" in attrs || "summary" in attrs) return "bill_history";
  if ("daily_usage" in attrs) return "daily_gas_usage";
  if ("steps" in attrs && "current_step_name" in attrs) return "current_gas_price";
  if ("meter_number" in attrs || "reading_date" in attrs) return "gas_meter_reading";
  if ("has_arrears" in attrs) return "arrears";
  if ("latest_bill" in attrs && "history" in attrs) return "latest_bill";
  if ("arrears" in attrs && "fee_types" in attrs) return "account_balance";
  if ("tariff_tiers" in attrs) return "previous_gas_unit_price";
  if ("unpaid_amount" in attrs && "balance_deduction" in attrs) return "previous_gas_cost";
  if ("current_reading_m3" in attrs && "previous_reading_m3" in attrs) return "previous_gas_usage";
  return null;
}

function discoverTowngasDevices(hass) {
  if (!hass) return [];
  const byDevice = new Map();
  const entities = hass.entities || {};
  const devices = hass.devices || {};

  const registerEntity = (entityId, deviceId) => {
    const stateObj = hass.states?.[entityId];
    if (!stateObj) return;
    const key = inferSensorKey(entityId, stateObj);
    if (!key) return;
    const groupId =
      deviceId ||
      (stateObj.attributes?.account_number
        ? `acct_${stateObj.attributes.organisation_code || ""}_${stateObj.attributes.account_number}`
        : null);
    if (!groupId) return;

    if (!byDevice.has(groupId)) {
      const dev = deviceId ? devices[deviceId] : null;
      const devName =
        dev?.name_by_user ||
        dev?.name ||
        (stateObj.attributes?.friendly_name || "")
          .replace(/\s*(账户余额|欠费金额|表读数|最新账单金额|账单汇总|日用气量|当前阶梯气价|上期.*|本年.*|近一年.*)$/, "")
          .trim() ||
        "港华燃气";
      byDevice.set(groupId, {
        id: groupId,
        device_id: deviceId || "",
        name: devName,
        orgName: stateObj.attributes?.organisation_name || dev?.model || "港华燃气",
        accountNumber: stateObj.attributes?.account_number || "",
        entities: {},
      });
    }
    const entry = byDevice.get(groupId);
    entry.entities[key] = entityId;
    if (!entry.orgName && stateObj.attributes?.organisation_name) {
      entry.orgName = stateObj.attributes.organisation_name;
    }
    if (!entry.accountNumber && stateObj.attributes?.account_number) {
      entry.accountNumber = stateObj.attributes.account_number;
    }
  };

  for (const [entityId, meta] of Object.entries(entities)) {
    if (meta?.platform === "towngas" && entityId.startsWith("sensor.")) {
      registerEntity(entityId, meta.device_id);
    }
  }

  // Fallback scan if hass.entities registry is restricted
  if (byDevice.size === 0 && hass.states) {
    for (const [entityId, stateObj] of Object.entries(hass.states)) {
      if (
        entityId.startsWith("sensor.") &&
        stateObj?.attributes?.account_number &&
        stateObj?.attributes?.organisation_code
      ) {
        registerEntity(entityId, entities[entityId]?.device_id || "");
      }
    }
  }

  return Array.from(byDevice.values());
}

function parseBillsFromState(billHistoryState) {
  if (!billHistoryState) return [];
  const attrs = billHistoryState.attributes || {};
  if (Array.isArray(attrs.bills) && attrs.bills.length > 0) {
    return attrs.bills
      .filter((b) => !b.fee_type || b.fee_type === "G" || b.gas_usage_m3 !== undefined)
      .map((b) => ({
        month: String(b.billing_month || ""),
        usage: toNumber(b.gas_usage_m3),
        amount: toNumber(b.amount),
        unitPrice: toNumber(b.weighted_average_price_cny_per_m3 ?? b.unit_price_cny_per_m3),
        status: b.status || "",
      }));
  }

  const rawText = String(attrs.summary || billHistoryState.state || "");
  const rows = [];
  const regex = /(\d{6})[：:]\s*([\d.]+)\/m³\s*[x×]\s*([\d.]+)m³\s*=\s*[¥￥]([\d.]+)/g;
  let match;
  while ((match = regex.exec(rawText)) !== null) {
    rows.push({
      month: match[1],
      unitPrice: toNumber(match[2]),
      usage: toNumber(match[3]),
      amount: toNumber(match[4]),
      status: "",
    });
  }
  return rows;
}

class TowngasCard extends HTMLElement {
  static getConfigElement() {
    return document.createElement("towngas-card-editor");
  }

  static getStubConfig(hass) {
    const devices = discoverTowngasDevices(hass);
    return {
      device_id: devices[0]?.id || "",
      low_balance_threshold: 30,
      show_chart: true,
      show_bill_list: true,
      bill_limit: 6,
    };
  }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._activeTab = "bills"; // "bills" | "daily"
    this._selectedBarIndex = null;
    this._listExpanded = false;
    this._lastFingerprint = "";
  }

  setConfig(config) {
    this._config = {
      low_balance_threshold: 30,
      show_chart: true,
      show_bill_list: true,
      bill_limit: 6,
      ...config,
    };
    this._lastFingerprint = "";
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  getCardSize() {
    return this._config.show_chart ? 6 : 4;
  }

  getGridOptions() {
    return {
      columns: 12,
      min_columns: 6,
      rows: "auto",
    };
  }

  _resolveTarget() {
    const devices = discoverTowngasDevices(this._hass);
    if (!devices.length) return null;

    if (this._config.device_id) {
      const found = devices.find(
        (d) => d.id === this._config.device_id || d.device_id === this._config.device_id
      );
      if (found) return found;
    }

    if (this._config.entity) {
      const targetEntity = this._config.entity;
      const found = devices.find((d) =>
        Object.values(d.entities).includes(targetEntity)
      );
      if (found) return found;
    }

    return devices[0];
  }

  _openMoreInfo(entityId) {
    if (!entityId) return;
    this.dispatchEvent(
      new CustomEvent("hass-more-info", {
        bubbles: true,
        composed: true,
        detail: { entityId },
      })
    );
  }

  _computeFingerprint(target) {
    if (!target) return "empty";
    const states = this._hass?.states || {};
    const parts = [
      target.id,
      target.name,
      this._activeTab,
      String(this._selectedBarIndex),
      String(this._listExpanded),
      JSON.stringify(this._config),
    ];
    for (const key of SENSOR_KEYS) {
      const eid = target.entities[key];
      const st = eid ? states[eid] : null;
      parts.push(
        `${key}:${st?.state ?? ""}:${st?.last_updated ?? ""}`
      );
    }
    return parts.join("|");
  }

  _render() {
    if (!this.shadowRoot || !this._hass) return;

    const target = this._resolveTarget();
    const fingerprint = this._computeFingerprint(target);
    if (fingerprint === this._lastFingerprint) return;
    this._lastFingerprint = fingerprint;

    if (!target) {
      this.shadowRoot.innerHTML = `
        <style>${this._styles()}</style>
        <ha-card>
          <div class="empty">
            <ha-icon icon="mdi:fire-off"></ha-icon>
            <div>未找到港华燃气设备，请先在集成中添加或于卡片设置中选择户号。</div>
          </div>
        </ha-card>
      `;
      return;
    }

    const states = this._hass.states || {};
    const getState = (key) => (target.entities[key] ? states[target.entities[key]] : null);

    const sBalance = getState("account_balance");
    const sArrears = getState("arrears");
    const sMeter = getState("gas_meter_reading");
    const sDaily = getState("daily_gas_usage");
    const sCurPrice = getState("current_gas_price");
    const sPrevUsage = getState("previous_gas_usage");
    const sPrevCost = getState("previous_gas_cost");
    const sPrevPrice = getState("previous_gas_unit_price");
    const sLatestBill = getState("latest_bill");
    const sBillHistory = getState("bill_history");
    const sYearUsage = getState("current_year_gas_usage");
    const sYearCost = getState("current_year_gas_cost");
    const sRecentUsage = getState("recent_year_gas_usage");
    const sRecentCost = getState("recent_year_gas_cost");

    const balanceVal = toNumber(sBalance?.state);
    const arrearsVal = toNumber(sArrears?.state) ?? 0;
    const meterVal = toNumber(sMeter?.state);
    const dailyVal = toNumber(sDaily?.state);
    const curPriceVal = toNumber(sCurPrice?.state);
    const prevCostVal = toNumber(sPrevCost?.state ?? sLatestBill?.state);
    const prevUsageVal = toNumber(sPrevUsage?.state);
    const prevPriceVal = toNumber(sPrevPrice?.state);
    const yearCostVal = toNumber(sYearCost?.state);
    const yearUsageVal = toNumber(sYearUsage?.state);
    const recentCostVal = toNumber(sRecentCost?.state);
    const recentUsageVal = toNumber(sRecentUsage?.state);

    const lowThreshold = toNumber(this._config.low_balance_threshold) ?? 30;
    const isArrears = arrearsVal > 0;
    const isLowBalance = !isArrears && balanceVal !== null && balanceVal < lowThreshold;

    let badgeClass = "ok";
    let badgeText = "账户正常";
    let badgeEntity = target.entities.arrears || target.entities.account_balance;
    if (isArrears) {
      badgeClass = "danger";
      badgeText = `欠费 ${fmtMoney(arrearsVal)}`;
      badgeEntity = target.entities.arrears;
    } else if (isLowBalance) {
      badgeClass = "warn";
      badgeText = "余额偏低";
      badgeEntity = target.entities.account_balance;
    }

    const title = this._config.title || target.name.replace(/^港华燃气\s*/, "") || "港华燃气";
    const readingDate = sMeter?.attributes?.reading_date || sDaily?.attributes?.latest_date || "";
    const subtitleParts = [target.orgName];
    if (readingDate) subtitleParts.push(`更新 ${readingDate}`);

    // Tier progress (from current_gas_price attributes)
    const stepName = sCurPrice?.attributes?.current_step_name || "";
    const buyAmount = toNumber(sCurPrice?.attributes?.buy_amount);
    const steps = Array.isArray(sCurPrice?.attributes?.steps)
      ? sCurPrice.attributes.steps
      : [];
    let tierBarHtml = "";
    if (steps.length > 0 && buyAmount !== null) {
      const finiteCaps = steps
        .map((st) => toNumber(st.maxMount ?? st.maxAmount))
        .filter((v) => v !== null && v > 0);
      const topCap = finiteCaps.length ? Math.max(...finiteCaps) : null;
      if (topCap) {
        const pct = Math.min(100, Math.max(2, (buyAmount / topCap) * 100));
        tierBarHtml = `
          <div class="tier-bar-wrap clickable" data-entity="${escapeHtml(target.entities.current_gas_price || "")}">
            <div class="tier-bar-head">
              <span>${escapeHtml(stepName || "当前阶梯")}</span>
              <span>年度已购 ${fmtNum(buyAmount, 1)} m³ / ${fmtNum(topCap, 0)} m³</span>
            </div>
            <div class="tier-track">
              <div class="tier-fill" style="width:${pct.toFixed(1)}%"></div>
            </div>
          </div>
        `;
      }
    }

    // Monthly bills & daily usage data
    const billLimit = Math.max(1, Number(this._config.bill_limit) || 6);
    const allBills = parseBillsFromState(sBillHistory);
    const recentBills = allBills.slice(0, billLimit);
    const chartBills = [...recentBills].reverse();

    const rawDaily = Array.isArray(sDaily?.attributes?.daily_usage)
      ? sDaily.attributes.daily_usage
      : [];
    const recentDaily = rawDaily.slice(-14);
    const hasDaily = recentDaily.length > 0;

    if (this._activeTab === "daily" && !hasDaily) {
      this._activeTab = "bills";
    }

    const showChart = this._config.show_chart !== false && (chartBills.length > 0 || hasDaily);
    const showBillList = this._config.show_bill_list !== false && recentBills.length > 0;

    let chartSectionHtml = "";
    if (showChart) {
      const isBillsTab = this._activeTab === "bills";
      const items = isBillsTab
        ? chartBills.map((b) => ({
            label: fmtShortMonth(b.month),
            fullLabel: fmtMonth(b.month),
            value: b.amount ?? b.usage ?? 0,
            displayTop: b.amount !== null ? `¥${b.amount.toFixed(0)}` : `${fmtNum(b.usage, 1)}`,
            detail: `${fmtMonth(b.month)} · 用气 ${fmtNum(b.usage, 1)} m³ · 单价 ¥${fmtNum(b.unitPrice, 2)}/m³ · 费用 ${fmtMoney(b.amount)}${b.status ? ` · ${b.status}` : ""}`,
          }))
        : recentDaily.map((d) => ({
            label: fmtShortDate(d.date),
            fullLabel: d.date,
            value: toNumber(d.gas_usage_m3) ?? 0,
            displayTop: fmtNum(d.gas_usage_m3, 1),
            detail: `${d.date} · 日用气量 ${fmtNum(d.gas_usage_m3, 2)} m³${d.unit_price_cny_per_m3 ? ` · 单价 ¥${fmtNum(d.unit_price_cny_per_m3, 2)}/m³` : ""}`,
          }));

      const maxVal = Math.max(...items.map((i) => i.value), 0.1);
      const selectedIdx =
        this._selectedBarIndex !== null && this._selectedBarIndex < items.length
          ? this._selectedBarIndex
          : items.length - 1;
      const activeDetail = items[selectedIdx]?.detail || "";

      chartSectionHtml = `
        <div class="section-block">
          <div class="section-header">
            <span class="section-title">${isBillsTab ? "近期账单趋势" : "近 14 日用气量 (m³)"}</span>
            ${
              hasDaily && chartBills.length > 0
                ? `<div class="tabs" role="tablist">
                     <button class="tab ${isBillsTab ? "active" : ""}" data-tab="bills" type="button">月度账单</button>
                     <button class="tab ${!isBillsTab ? "active" : ""}" data-tab="daily" type="button">每日用气</button>
                   </div>`
                : ""
            }
          </div>
          <div class="bar-chart ${!isBillsTab ? "dense" : ""}">
            ${items
              .map((item, idx) => {
                const heightPct = Math.max(6, Math.round((item.value / maxVal) * 100));
                const isSelected = idx === selectedIdx;
                return `
                  <button
                    class="bar-col ${isSelected ? "selected" : ""}"
                    data-bar-idx="${idx}"
                    type="button"
                    title="${escapeHtml(item.detail)}"
                  >
                    <span class="bar-val">${escapeHtml(item.displayTop)}</span>
                    <span class="bar-track">
                      <span class="bar-fill" style="height:${heightPct}%"></span>
                    </span>
                    <span class="bar-lbl">${escapeHtml(item.label)}</span>
                  </button>
                `;
              })
              .join("")}
          </div>
          ${activeDetail ? `<div class="chart-detail">${escapeHtml(activeDetail)}</div>` : ""}
        </div>
      `;
    }

    let billListHtml = "";
    if (showBillList) {
      const visibleBills = this._listExpanded ? recentBills : recentBills.slice(0, 3);
      billListHtml = `
        <div class="section-block bill-list-block">
          <div class="section-header">
            <span class="section-title clickable" data-entity="${escapeHtml(target.entities.bill_history || "")}">账单明细</span>
            ${
              recentBills.length > 3
                ? `<button class="text-btn" data-toggle-list="1" type="button">
                     ${this._listExpanded ? "收起" : `展开全部 (${recentBills.length}期)`}
                   </button>`
                : ""
            }
          </div>
          <div class="bill-rows">
            ${visibleBills
              .map(
                (b) => `
                  <div class="bill-row clickable" data-entity="${escapeHtml(target.entities.bill_history || "")}">
                    <span class="bill-month">${escapeHtml(fmtMonth(b.month))}</span>
                    <span class="bill-meta">${fmtNum(b.usage, 1)} m³ × ¥${fmtNum(b.unitPrice, 2)}</span>
                    <span class="bill-amt">${fmtMoney(b.amount)}</span>
                  </div>
                `
              )
              .join("")}
          </div>
        </div>
      `;
    }

    const prevMonthText = sPrevCost?.attributes?.billing_month || sPrevUsage?.attributes?.billing_month || "";
    const curYearLabel = sYearCost?.attributes?.year || new Date().getFullYear();

    this.shadowRoot.innerHTML = `
      <style>${this._styles()}</style>
      <ha-card>
        <div class="card-wrap">
          <div class="header">
            <div class="title-group">
              <div class="icon-badge">
                <ha-icon icon="mdi:fire"></ha-icon>
              </div>
              <div class="title-text">
                <div class="title">${escapeHtml(title)}</div>
                <div class="subtitle">${escapeHtml(subtitleParts.join(" · "))}</div>
              </div>
            </div>
            <button class="status-pill ${badgeClass}" data-entity="${escapeHtml(badgeEntity || "")}" type="button">
              <span class="dot"></span>
              <span>${escapeHtml(badgeText)}</span>
            </button>
          </div>

          <div class="hero-grid">
            <div class="hero-box clickable" data-entity="${escapeHtml(target.entities.account_balance || "")}">
              <div class="hero-label">
                <ha-icon icon="mdi:wallet-outline"></ha-icon>
                <span>账户余额</span>
              </div>
              <div class="hero-value ${balanceVal !== null && balanceVal < 0 ? "text-danger" : isLowBalance ? "text-warn" : ""}">
                ${fmtMoney(balanceVal)}
              </div>
              <div class="hero-sub clickable" data-entity="${escapeHtml(target.entities.arrears || "")}">
                欠费 ${fmtMoney(arrearsVal)}
              </div>
            </div>

            <div class="hero-box clickable" data-entity="${escapeHtml(target.entities.gas_meter_reading || "")}">
              <div class="hero-label">
                <ha-icon icon="mdi:meter-gas-outline"></ha-icon>
                <span>燃气表读数</span>
              </div>
              <div class="hero-value">
                ${fmtNum(meterVal, 2)}<span class="unit">m³</span>
              </div>
              <div class="hero-sub clickable" data-entity="${escapeHtml(target.entities.daily_gas_usage || "")}">
                日用气量 ${dailyVal !== null ? `${fmtNum(dailyVal, 2)} m³` : "--"}
              </div>
            </div>
          </div>

          <div class="kpi-grid">
            <div class="kpi-item clickable" data-entity="${escapeHtml(target.entities.current_gas_price || "")}">
              <div class="kpi-label">当前阶梯气价</div>
              <div class="kpi-val">${curPriceVal !== null ? `¥${fmtNum(curPriceVal, 2)}` : "--"}<span class="kpi-unit">/m³</span></div>
              <div class="kpi-sub">${escapeHtml(stepName || (prevPriceVal !== null ? `上期 ¥${fmtNum(prevPriceVal, 2)}` : "现行单价"))}</div>
            </div>

            <div class="kpi-item clickable" data-entity="${escapeHtml(target.entities.previous_gas_cost || target.entities.latest_bill || "")}">
              <div class="kpi-label">上期账单${prevMonthText ? ` (${fmtShortMonth(prevMonthText)})` : ""}</div>
              <div class="kpi-val">${fmtMoney(prevCostVal)}</div>
              <div class="kpi-sub">${prevUsageVal !== null ? `${fmtNum(prevUsageVal, 1)} m³` : "--"}${prevPriceVal !== null ? ` · ¥${fmtNum(prevPriceVal, 2)}` : ""}</div>
            </div>

            <div class="kpi-item clickable" data-entity="${escapeHtml(target.entities.current_year_gas_cost || "")}">
              <div class="kpi-label">${escapeHtml(curYearLabel)}年累计</div>
              <div class="kpi-val">${fmtMoney(yearCostVal)}</div>
              <div class="kpi-sub">${yearUsageVal !== null ? `${fmtNum(yearUsageVal, 1)} m³` : "--"}</div>
            </div>

            <div class="kpi-item clickable" data-entity="${escapeHtml(target.entities.recent_year_gas_cost || "")}">
              <div class="kpi-label">近一年累计</div>
              <div class="kpi-val">${fmtMoney(recentCostVal)}</div>
              <div class="kpi-sub">${recentUsageVal !== null ? `${fmtNum(recentUsageVal, 1)} m³` : "--"}</div>
            </div>
          </div>

          ${tierBarHtml}
          ${chartSectionHtml}
          ${billListHtml}
        </div>
      </ha-card>
    `;

    this._bindEvents();
  }

  _bindEvents() {
    this.shadowRoot.querySelectorAll("[data-entity]").forEach((el) => {
      el.addEventListener("click", (ev) => {
        const entityId = el.getAttribute("data-entity");
        if (entityId) {
          ev.stopPropagation();
          this._openMoreInfo(entityId);
        }
      });
    });

    this.shadowRoot.querySelectorAll("[data-tab]").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const nextTab = btn.getAttribute("data-tab");
        if (nextTab && nextTab !== this._activeTab) {
          this._activeTab = nextTab;
          this._selectedBarIndex = null;
          this._render();
        }
      });
    });

    this.shadowRoot.querySelectorAll("[data-bar-idx]").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        this._selectedBarIndex = Number(btn.getAttribute("data-bar-idx"));
        this._render();
      });
    });

    const toggleBtn = this.shadowRoot.querySelector("[data-toggle-list]");
    if (toggleBtn) {
      toggleBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        this._listExpanded = !this._listExpanded;
        this._render();
      });
    }
  }

  _styles() {
    return `
      :host {
        display: block;
        container-type: inline-size;
      }
      ha-card {
        overflow: hidden;
        color: var(--primary-text-color);
        background: var(--ha-card-background, var(--card-background-color, #fff));
      }
      .card-wrap {
        padding: 16px;
        display: flex;
        flex-direction: column;
        gap: 14px;
      }
      .clickable {
        cursor: pointer;
        transition: background-color 0.15s ease, transform 0.1s ease;
      }
      .clickable:active {
        transform: scale(0.99);
      }
      .header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
      }
      .title-group {
        display: flex;
        align-items: center;
        gap: 12px;
        min-width: 0;
      }
      .icon-badge {
        width: 40px;
        height: 40px;
        border-radius: 12px;
        flex-shrink: 0;
        display: flex;
        align-items: center;
        justify-content: center;
        color: var(--primary-color, #03a9f4);
        background: color-mix(in srgb, var(--primary-color, #03a9f4) 14%, transparent);
        --mdc-icon-size: 22px;
      }
      .title-text {
        min-width: 0;
      }
      .title {
        font-size: 15px;
        font-weight: 600;
        line-height: 1.3;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
      }
      .subtitle {
        font-size: 12px;
        color: var(--secondary-text-color);
        margin-top: 2px;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
      }
      .status-pill {
        appearance: none;
        border: none;
        flex-shrink: 0;
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 4px 10px;
        border-radius: 999px;
        font-size: 12px;
        font-weight: 500;
        cursor: pointer;
        font-family: inherit;
      }
      .status-pill .dot {
        width: 6px;
        height: 6px;
        border-radius: 50%;
        background: currentColor;
      }
      .status-pill.ok {
        color: var(--success-color, #4caf50);
        background: color-mix(in srgb, var(--success-color, #4caf50) 14%, transparent);
      }
      .status-pill.warn {
        color: var(--warning-color, #ff9800);
        background: color-mix(in srgb, var(--warning-color, #ff9800) 16%, transparent);
      }
      .status-pill.danger {
        color: var(--error-color, #db4437);
        background: color-mix(in srgb, var(--error-color, #db4437) 16%, transparent);
      }

      .hero-grid {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 10px;
      }
      .hero-box {
        padding: 12px 14px;
        border-radius: 12px;
        background: color-mix(in srgb, var(--primary-text-color) 4%, transparent);
        border: 1px solid color-mix(in srgb, var(--divider-color, #888) 45%, transparent);
      }
      .hero-box:hover {
        background: color-mix(in srgb, var(--primary-color, #03a9f4) 7%, transparent);
      }
      .hero-label {
        display: flex;
        align-items: center;
        gap: 5px;
        font-size: 12px;
        color: var(--secondary-text-color);
        --mdc-icon-size: 15px;
      }
      .hero-value {
        margin-top: 6px;
        font-size: 24px;
        font-weight: 700;
        line-height: 1.15;
        font-variant-numeric: tabular-nums;
        letter-spacing: -0.02em;
      }
      .hero-value .unit {
        font-size: 13px;
        font-weight: 500;
        margin-left: 3px;
        color: var(--secondary-text-color);
      }
      .text-warn {
        color: var(--warning-color, #ff9800);
      }
      .text-danger {
        color: var(--error-color, #db4437);
      }
      .hero-sub {
        margin-top: 6px;
        font-size: 12px;
        color: var(--secondary-text-color);
        font-variant-numeric: tabular-nums;
      }

      .kpi-grid {
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 8px;
      }
      @container (max-width: 440px) {
        .kpi-grid {
          grid-template-columns: repeat(2, minmax(0, 1fr));
        }
        .hero-value {
          font-size: 21px;
        }
      }
      .kpi-item {
        padding: 10px 11px;
        border-radius: 10px;
        background: color-mix(in srgb, var(--primary-text-color) 3%, transparent);
        border: 1px solid color-mix(in srgb, var(--divider-color, #888) 35%, transparent);
        min-width: 0;
      }
      .kpi-item:hover {
        background: color-mix(in srgb, var(--primary-color, #03a9f4) 7%, transparent);
      }
      .kpi-label {
        font-size: 11px;
        color: var(--secondary-text-color);
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
      }
      .kpi-val {
        margin-top: 4px;
        font-size: 15px;
        font-weight: 600;
        font-variant-numeric: tabular-nums;
        white-space: nowrap;
      }
      .kpi-unit {
        font-size: 11px;
        font-weight: 400;
        color: var(--secondary-text-color);
        margin-left: 1px;
      }
      .kpi-sub {
        margin-top: 3px;
        font-size: 11px;
        color: var(--secondary-text-color);
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
        font-variant-numeric: tabular-nums;
      }

      .tier-bar-wrap {
        padding: 9px 12px;
        border-radius: 10px;
        background: color-mix(in srgb, var(--primary-text-color) 3%, transparent);
      }
      .tier-bar-head {
        display: flex;
        justify-content: space-between;
        font-size: 11px;
        color: var(--secondary-text-color);
        margin-bottom: 6px;
        font-variant-numeric: tabular-nums;
      }
      .tier-track {
        height: 6px;
        border-radius: 999px;
        background: color-mix(in srgb, var(--primary-text-color) 10%, transparent);
        overflow: hidden;
      }
      .tier-fill {
        height: 100%;
        border-radius: 999px;
        background: var(--primary-color, #03a9f4);
      }

      .section-block {
        padding-top: 10px;
        border-top: 1px solid var(--divider-color, rgba(127, 127, 127, 0.18));
      }
      .section-header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 8px;
        margin-bottom: 10px;
      }
      .section-title {
        font-size: 13px;
        font-weight: 600;
        color: var(--primary-text-color);
      }
      .tabs {
        display: inline-flex;
        padding: 2px;
        border-radius: 8px;
        background: color-mix(in srgb, var(--primary-text-color) 6%, transparent);
        gap: 2px;
      }
      .tab {
        appearance: none;
        border: none;
        background: transparent;
        color: var(--secondary-text-color);
        font-size: 11px;
        font-weight: 500;
        padding: 4px 9px;
        border-radius: 6px;
        cursor: pointer;
        font-family: inherit;
        transition: all 0.15s ease;
      }
      .tab.active {
        background: var(--ha-card-background, var(--card-background-color, #fff));
        color: var(--primary-color, #03a9f4);
        box-shadow: 0 1px 2px rgba(0, 0, 0, 0.12);
      }

      .bar-chart {
        display: flex;
        align-items: flex-end;
        gap: 8px;
        height: 112px;
        padding: 4px 2px 0;
      }
      .bar-chart.dense {
        gap: 4px;
      }
      .bar-col {
        appearance: none;
        border: none;
        background: transparent;
        padding: 0;
        flex: 1;
        min-width: 0;
        height: 100%;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: flex-end;
        gap: 4px;
        cursor: pointer;
        font-family: inherit;
        color: var(--secondary-text-color);
      }
      .bar-val {
        font-size: 10px;
        line-height: 1;
        font-variant-numeric: tabular-nums;
        white-space: nowrap;
        opacity: 0.85;
      }
      .bar-chart.dense .bar-val {
        font-size: 9px;
      }
      .bar-track {
        width: 100%;
        max-width: 28px;
        height: 70px;
        display: flex;
        align-items: flex-end;
        justify-content: center;
        border-radius: 6px;
        background: color-mix(in srgb, var(--primary-text-color) 5%, transparent);
        overflow: hidden;
      }
      .bar-fill {
        width: 100%;
        border-radius: 6px 6px 2px 2px;
        background: color-mix(in srgb, var(--primary-color, #03a9f4) 55%, transparent);
        transition: height 0.25s ease, background-color 0.15s ease;
      }
      .bar-col:hover .bar-fill,
      .bar-col.selected .bar-fill {
        background: var(--primary-color, #03a9f4);
      }
      .bar-col.selected .bar-val,
      .bar-col.selected .bar-lbl {
        color: var(--primary-color, #03a9f4);
        font-weight: 600;
        opacity: 1;
      }
      .bar-lbl {
        font-size: 10px;
        line-height: 1.1;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
        max-width: 100%;
      }
      .bar-chart.dense .bar-lbl {
        font-size: 9px;
      }
      .chart-detail {
        margin-top: 8px;
        padding: 6px 10px;
        border-radius: 8px;
        font-size: 11px;
        color: var(--secondary-text-color);
        background: color-mix(in srgb, var(--primary-text-color) 4%, transparent);
        text-align: center;
        font-variant-numeric: tabular-nums;
      }

      .text-btn {
        appearance: none;
        border: none;
        background: transparent;
        color: var(--primary-color, #03a9f4);
        font-size: 12px;
        cursor: pointer;
        padding: 2px 4px;
        font-family: inherit;
      }
      .bill-rows {
        display: flex;
        flex-direction: column;
        gap: 6px;
      }
      .bill-row {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 8px;
        padding: 7px 10px;
        border-radius: 8px;
        font-size: 12px;
        background: color-mix(in srgb, var(--primary-text-color) 3%, transparent);
        font-variant-numeric: tabular-nums;
      }
      .bill-row:hover {
        background: color-mix(in srgb, var(--primary-color, #03a9f4) 7%, transparent);
      }
      .bill-month {
        font-weight: 500;
        color: var(--primary-text-color);
      }
      .bill-meta {
        color: var(--secondary-text-color);
        flex: 1;
        text-align: right;
        margin-right: 6px;
      }
      .bill-amt {
        font-weight: 600;
        color: var(--primary-text-color);
        min-width: 58px;
        text-align: right;
      }

      .empty {
        padding: 24px 16px;
        display: flex;
        flex-direction: column;
        align-items: center;
        gap: 8px;
        text-align: center;
        color: var(--secondary-text-color);
        font-size: 13px;
        --mdc-icon-size: 28px;
      }
    `;
  }
}

class TowngasCardEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._rendered = false;
  }

  setConfig(config) {
    this._config = {
      low_balance_threshold: 30,
      show_chart: true,
      show_bill_list: true,
      bill_limit: 6,
      ...config,
    };
    this._render();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first || !this._rendered) {
      this._render();
    }
  }

  _emitChange(patch) {
    this._config = { ...this._config, ...patch };
    this.dispatchEvent(
      new CustomEvent("config-changed", {
        detail: { config: this._config },
        bubbles: true,
        composed: true,
      })
    );
  }

  _render() {
    if (!this.shadowRoot || !this._hass) return;
    this._rendered = true;
    const devices = discoverTowngasDevices(this._hass);
    const selectedId = this._config.device_id || devices[0]?.id || "";

    this.shadowRoot.innerHTML = `
      <style>
        .editor {
          display: flex;
          flex-direction: column;
          gap: 14px;
          padding: 8px 0;
          color: var(--primary-text-color);
        }
        .field {
          display: flex;
          flex-direction: column;
          gap: 6px;
        }
        .field label {
          font-size: 13px;
          font-weight: 500;
          color: var(--secondary-text-color);
        }
        select,
        input[type="text"],
        input[type="number"] {
          width: 100%;
          box-sizing: border-box;
          padding: 9px 10px;
          border-radius: 8px;
          border: 1px solid var(--divider-color, #ccc);
          background: var(--card-background-color, #fff);
          color: var(--primary-text-color);
          font-size: 14px;
          font-family: inherit;
        }
        .switches {
          display: flex;
          flex-direction: column;
          gap: 10px;
          padding-top: 4px;
        }
        .switch-row {
          display: flex;
          align-items: center;
          justify-content: space-between;
          font-size: 14px;
        }
        .switch-row input {
          width: 18px;
          height: 18px;
          accent-color: var(--primary-color, #03a9f4);
        }
      </style>
      <div class="editor">
        <div class="field">
          <label>选择港华燃气户号（设备）</label>
          <select id="device_id">
            ${
              devices.length
                ? devices
                    .map(
                      (d) =>
                        `<option value="${escapeHtml(d.id)}" ${
                          d.id === selectedId ? "selected" : ""
                        }>${escapeHtml(d.name)} (${escapeHtml(d.orgName)})</option>`
                    )
                    .join("")
                : `<option value="">未检测到港华燃气设备</option>`
            }
          </select>
        </div>

        <div class="field">
          <label>自定义卡片标题（留空默认使用户号地址）</label>
          <input id="title" type="text" value="${escapeHtml(this._config.title || "")}" placeholder="例如：自家燃气" />
        </div>

        <div class="field">
          <label>低余额预警阈值（元）</label>
          <input id="low_balance_threshold" type="number" min="0" step="5" value="${escapeHtml(this._config.low_balance_threshold ?? 30)}" />
        </div>

        <div class="field">
          <label>账单显示期数</label>
          <input id="bill_limit" type="number" min="3" max="12" step="1" value="${escapeHtml(this._config.bill_limit ?? 6)}" />
        </div>

        <div class="switches">
          <label class="switch-row">
            <span>显示月度 / 每日趋势图表</span>
            <input id="show_chart" type="checkbox" ${this._config.show_chart !== false ? "checked" : ""} />
          </label>
          <label class="switch-row">
            <span>显示账单明细列表</span>
            <input id="show_bill_list" type="checkbox" ${this._config.show_bill_list !== false ? "checked" : ""} />
          </label>
        </div>
      </div>
    `;

    const bind = (id, handler) => {
      const el = this.shadowRoot.getElementById(id);
      if (el) el.addEventListener("change", handler);
    };
    bind("device_id", (e) => this._emitChange({ device_id: e.target.value }));
    bind("title", (e) => {
      const val = e.target.value.trim();
      const next = { ...this._config };
      if (val) next.title = val;
      else delete next.title;
      this._config = next;
      this.dispatchEvent(
        new CustomEvent("config-changed", {
          detail: { config: this._config },
          bubbles: true,
          composed: true,
        })
      );
    });
    bind("low_balance_threshold", (e) =>
      this._emitChange({ low_balance_threshold: Number(e.target.value) || 0 })
    );
    bind("bill_limit", (e) =>
      this._emitChange({ bill_limit: Math.min(12, Math.max(1, Number(e.target.value) || 6)) })
    );
    bind("show_chart", (e) => this._emitChange({ show_chart: e.target.checked }));
    bind("show_bill_list", (e) => this._emitChange({ show_bill_list: e.target.checked }));
  }
}

if (!customElements.get("towngas-card")) {
  customElements.define("towngas-card", TowngasCard);
}
if (!customElements.get("towngas-card-editor")) {
  customElements.define("towngas-card-editor", TowngasCardEditor);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((card) => card.type === "towngas-card")) {
  window.customCards.push({
    type: "towngas-card",
    name: "港华燃气卡片",
    preview: true,
    description: "主题自适应的港华燃气概览卡片，展示余额、读数、阶梯气价、账单与每日用气趋势。",
  });
}

console.info(
  `%c TOWNGAS-CARD %c v${CARD_VERSION} `,
  "color: #fff; background: #03a9f4; font-weight: 700; padding: 2px 6px; border-radius: 4px 0 0 4px;",
  "color: #03a9f4; background: #e1f5fe; font-weight: 700; padding: 2px 6px; border-radius: 0 4px 4px 0;"
);
