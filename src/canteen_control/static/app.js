const state = {
  accessKey: "",
  config: null,
  record: null,
  records: [],
  currentSection: "date",
  theme: "light",
  expandedProducts: new Set(),
  exportInfo: null,
  saveTimer: null,
  saveStatus: "idle",
  githubMenuOpen: false,
  githubFilterMatches: [],
};

const elements = {
  recordDate: document.getElementById("record-date"),
  responsibleInput: document.getElementById("responsible-input"),
  departmentSupervisorsGrid: document.getElementById("department-supervisors-grid"),
  saveButton: document.getElementById("save-button"),
  exportButton: document.getElementById("export-button"),
  exportResult: document.getElementById("export-result"),
  exportDownloadLink: document.getElementById("export-download-link"),
  exportUrl: document.getElementById("export-url"),
  saveStatus: document.getElementById("save-status"),
  weekdayValue: document.getElementById("weekday-value"),
  productsBody: document.getElementById("products-body"),
  recordsList: document.getElementById("records-list"),
  summaryDiscarded: document.getElementById("summary-discarded"),
  summaryDifference: document.getElementById("summary-difference"),
  countsGrid: document.getElementById("counts-grid"),
  kitchenDiscardsList: document.getElementById("kitchen-discards-list"),
  todayButton: document.getElementById("today-button"),
  githubMenuToggle: document.getElementById("github-menu-toggle"),
  githubMenuClose: document.getElementById("github-menu-close"),
  githubMenuBackdrop: document.getElementById("github-menu-backdrop"),
  githubFilterInput: document.getElementById("github-filter-input"),
  githubFilterResults: document.getElementById("github-filter-results"),
  themeToggle: document.getElementById("theme-toggle"),
  themeToggleIcon: document.getElementById("theme-toggle-icon"),
  themeToggleLabel: document.getElementById("theme-toggle-label"),
  themeModal: document.getElementById("theme-modal"),
  themeModalGrid: document.getElementById("theme-modal-grid"),
  themeModalClose: document.getElementById("theme-modal-close"),
  currentSectionKicker: document.getElementById("current-section-kicker"),
  currentSectionTitle: document.getElementById("current-section-title"),
  sectionTabs: Array.from(document.querySelectorAll("[data-section-tab]")),
  sectionPanels: Array.from(document.querySelectorAll("[data-section-panel]")),
};

const numberFields = new Set([
  "price",
  "previous_day",
  "pause_1",
  "pause_2",
  "pause_3",
  "sold",
  "chilled",
  "discarded",
  "article_report",
  "quantity",
  "garage_cases",
  "marketing_room_cases",
  "mensa_cases",
  "mensa_single_packs",
]);

const accessKeyStorageKey = "canteen-control-access-key";
const themeStorageKey = "canteen-control-theme";
const prefersDarkScheme = window.matchMedia("(prefers-color-scheme: dark)");
const themeModes = ["light", "dark", "github", "ledger", "nord"];
const themeModeMeta = {
  light: {
    label: "Studio Hell",
    description: "Weiche Flaechen, helle Oberflaechen und freundliche Arbeitsansicht.",
    themeColor: "#eff1f5",
    preview: ["#eff1f5", "#bcc0cc", "#8839ef"],
    icon: `
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <circle cx="12" cy="12" r="4.5"></circle>
        <path d="M12 2.75v2.5M12 18.75v2.5M21.25 12h-2.5M5.25 12h-2.5M18.54 5.46l-1.77 1.77M7.23 16.77l-1.77 1.77M18.54 18.54l-1.77-1.77M7.23 7.23L5.46 5.46"></path>
      </svg>
    `,
  },
  dark: {
    label: "Studio Nacht",
    description: "Catppuccin-inspirierte Hauptansicht mit satten Kontrasten und ruhiger Dichte.",
    themeColor: "#1e1e2e",
    preview: ["#1e1e2e", "#585b70", "#89b4fa"],
    icon: `
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M18.5 14.5A7.5 7.5 0 0 1 9.5 5.5a8.75 8.75 0 1 0 9 9Z"></path>
      </svg>
    `,
  },
  github: {
    label: "GitHub Terminal",
    description: "Minimalistischer Dark-Workspace mit linker Navigation und terminalartigen Karten.",
    themeColor: "#0d1117",
    preview: ["#0d1117", "#30363d", "#58a6ff"],
    icon: `
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M4 6.5h16v11H4z"></path>
        <path d="M7.5 10.5 10 13l-2.5 2.5M12.75 15.5H16.5"></path>
      </svg>
    `,
  },
  ledger: {
    label: "Ledger",
    description: "Warme Papieroberflaeche mit Archiv- und Kontorbuch-Charakter.",
    themeColor: "#f4efe6",
    preview: ["#fffaf1", "#ccb79a", "#7b5a3c"],
    icon: `
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M6 3.5h9a3.5 3.5 0 0 1 3.5 3.5v12.5H9A3 3 0 0 0 6 22.5z"></path>
        <path d="M6 3.5v19M9 7.5h6M9 11.5h6M9 15.5h4"></path>
      </svg>
    `,
  },
  nord: {
    label: "Nord",
    description: "Kuehle arktische Oberflaechen mit technischen Kontrasten nach Nord-Palette.",
    themeColor: "#2e3440",
    preview: ["#2e3440", "#4c566a", "#88c0d0"],
    icon: `
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M12 3.5 14.4 8.4 20 9.1l-4 3.8 1 5.6L12 16l-5 2.5 1-5.6-4-3.8 5.6-.7Z"></path>
      </svg>
    `,
  },
};
const countPackSizes = {
  durst: 12,
  milkdrink: 20,
};
const sectionMeta = {
  date: {
    kicker: "Bereich 1",
    title: "Datum und Verantwortliche",
  },
  production: {
    kicker: "Bereich 2",
    title: "Produktion",
  },
  difference: {
    kicker: "Bereich 3",
    title: "Differenz und Zaehlhilfe",
  },
  export: {
    kicker: "Bereich 4",
    title: "Excel Export",
  },
};

function normalizeSearchText(value) {
  return String(value || "")
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .trim();
}

function getGithubFilterTargets() {
  const staticTargets = [
    {
      id: "section-date-overview",
      label: "Datum und Verantwortliche",
      sectionKey: "date",
      selector: "#date-overview-card",
      keywords: ["datum", "verantwortliche", "wochentag", "responsible"],
      type: "section",
    },
    {
      id: "section-departments",
      label: "Abteilungen",
      sectionKey: "date",
      selector: "#departments-card",
      keywords: ["abteilungen", "verantwortliche abteilungen", "fruhverkauf", "produktion", "einkauf", "rewe", "controlling"],
      type: "section",
    },
    {
      id: "section-records",
      label: "Gespeicherte Tage",
      sectionKey: "date",
      selector: "#records-card",
      keywords: ["tage", "gespeicherte tage", "records", "tageliste"],
      type: "section",
    },
    {
      id: "section-production",
      label: "Produktion",
      sectionKey: "production",
      selector: "#production-card",
      keywords: ["produktion", "produkte", "produzierte produkte"],
      type: "section",
    },
    {
      id: "section-difference-summary",
      label: "Differenz Übersicht",
      sectionKey: "difference",
      selector: "#difference-summary-grid",
      keywords: ["differenz", "ubersicht", "abgeschrieben", "summe"],
      type: "section",
    },
    {
      id: "section-counts",
      label: "Zählhilfe",
      sectionKey: "difference",
      selector: "#difference-counts-card",
      keywords: ["zahlhilfe", "zaehlhilfe", "durstloscher", "milchdrinks", "vormittag", "nachmittag", "gesamt"],
      type: "section",
    },
    {
      id: "section-kitchen-discards",
      label: "Abschreibungsliste Küche",
      sectionKey: "difference",
      selector: "#kitchen-discards-card",
      keywords: ["kuche", "kueche", "abschreibungsliste", "abschreibung", "discard"],
      type: "section",
    },
    {
      id: "section-export",
      label: "Excel Export",
      sectionKey: "export",
      selector: "#export-card",
      keywords: ["excel", "export", "download"],
      type: "section",
    },
  ];

  const productTargets = (state.record?.products || []).map((product, index) => ({
    id: `product-${product.id || index}`,
    label: product.name,
    sectionKey: "production",
    selector: `[data-product-index="${index}"]`,
    keywords: [
      product.name,
      product.vortag_only ? "vortag abgeschrieben artikelbericht" : "produktion produkt",
    ],
    type: "product",
    productIndex: index,
  }));

  return [...staticTargets, ...productTargets];
}

function todayIso() {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function makeDate(dateValue) {
  return new Date(`${dateValue}T12:00:00`);
}

function germanWeekday(dateValue) {
  return new Intl.DateTimeFormat("de-DE", { weekday: "long" }).format(makeDate(dateValue));
}

function formatDateLabel(dateValue) {
  return new Intl.DateTimeFormat("de-DE", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  }).format(makeDate(dateValue));
}

function formatDateTime(value) {
  return new Intl.DateTimeFormat("de-DE", {
    dateStyle: "short",
    timeStyle: "short",
  }).format(new Date(value));
}

function fileTimestamp(value = new Date()) {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  const hours = String(value.getHours()).padStart(2, "0");
  const minutes = String(value.getMinutes()).padStart(2, "0");
  const seconds = String(value.getSeconds()).padStart(2, "0");
  return `${year}${month}${day}-${hours}${minutes}${seconds}`;
}

function formatMoney(value) {
  return new Intl.NumberFormat("de-DE", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(value);
}

function formatInteger(value) {
  return new Intl.NumberFormat("de-DE", {
    maximumFractionDigits: 0,
  }).format(value);
}

function normalizeNumber(value) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return 0;
  }
  return parsed;
}

function computeProductMetrics(product) {
  if (product.vortag_only) {
    return {
      previousDay: normalizeNumber(product.previous_day),
      pauseTotal: 0,
      producedTotal: normalizeNumber(product.previous_day),
      sold: 0,
      available: 0,
      differenceUnits: 0,
      differenceEuro: 0,
    };
  }

  const previousDay = normalizeNumber(product.previous_day);
  const pauseTotal =
    normalizeNumber(product.pause_1) +
    normalizeNumber(product.pause_2) +
    normalizeNumber(product.pause_3);
  const producedTotal = previousDay + pauseTotal;
  const chilled = normalizeNumber(product.chilled);
  const discarded = normalizeNumber(product.discarded);
  const sold = producedTotal - chilled - discarded;
  const articleReport = normalizeNumber(product.article_report);
  const available = producedTotal - sold - chilled - discarded;
  const differenceUnits = articleReport - sold;
  const differenceEuro = normalizeNumber(product.price) * differenceUnits;

  return {
    previousDay,
    pauseTotal,
    producedTotal,
    sold,
    available,
    differenceUnits,
    differenceEuro,
  };
}

function computeCountMetrics(section, packSize) {
  const garageCases = normalizeNumber(section.garage_cases);
  const marketingRoomCases = normalizeNumber(section.marketing_room_cases);
  const mensaCases = normalizeNumber(section.mensa_cases);
  const mensaSinglePacks = normalizeNumber(section.mensa_single_packs);
  const garageTotal = garageCases * packSize;
  const marketingRoomTotal = marketingRoomCases * packSize;
  const mensaCasesTotal = mensaCases * packSize;
  const mensaTotal = mensaCasesTotal + mensaSinglePacks;

  return {
    garageTotal,
    marketingRoomTotal,
    mensaCasesTotal,
    mensaTotal,
    total: garageTotal + marketingRoomTotal + mensaTotal,
  };
}

function computeCountOverview() {
  const morningDurst = computeCountMetrics(state.record.counts.morning.durst, countPackSizes.durst);
  const morningMilkdrink = computeCountMetrics(
    state.record.counts.morning.milkdrink,
    countPackSizes.milkdrink,
  );
  const afternoonDurst = computeCountMetrics(
    state.record.counts.afternoon.durst,
    countPackSizes.durst,
  );
  const afternoonMilkdrink = computeCountMetrics(
    state.record.counts.afternoon.milkdrink,
    countPackSizes.milkdrink,
  );

  return {
    morning: {
      durst: morningDurst,
      milkdrink: morningMilkdrink,
    },
    afternoon: {
      durst: afternoonDurst,
      milkdrink: afternoonMilkdrink,
    },
    total: {
      durst: morningDurst.total - afternoonDurst.total,
      milkdrink: morningMilkdrink.total - afternoonMilkdrink.total,
    },
  };
}

function buildKitchenDiscards(products, capacity) {
  return products
    .filter((product) => normalizeNumber(product.discarded) > 0)
    .slice(0, capacity)
    .map((product, index) => ({
      id: `kitchen-${index}`,
      product_name: product.name,
      quantity: normalizeNumber(product.discarded),
    }));
}

async function fetchJson(url, options) {
  const response = await fetch(withAccessKey(url), options);
  if (!response.ok) {
    const errorBody = await response.text();
    throw new Error(errorBody || `Request failed: ${response.status}`);
  }
  return response.json();
}

function readAccessKey() {
  const fromUrl = new URL(window.location.href).searchParams.get("access_key");
  if (fromUrl) {
    window.sessionStorage.setItem(accessKeyStorageKey, fromUrl);
    return fromUrl;
  }
  return window.sessionStorage.getItem(accessKeyStorageKey) || "";
}

function readThemePreference() {
  const storedTheme = window.localStorage.getItem(themeStorageKey);
  if (themeModes.includes(storedTheme)) {
    return storedTheme;
  }
  return prefersDarkScheme.matches ? "dark" : "light";
}

function themeColor(theme) {
  return themeModeMeta[theme]?.themeColor || themeModeMeta.light.themeColor;
}

function applyTheme(theme, { persist = false } = {}) {
  const nextTheme = themeModes.includes(theme) ? theme : "light";
  const previousTheme = state.theme;
  const currentThemeMeta = themeModeMeta[nextTheme];
  state.theme = nextTheme;
  document.documentElement.dataset.theme = nextTheme;
  document
    .querySelector('meta[name="theme-color"]')
    ?.setAttribute("content", themeColor(nextTheme));

  if (elements.themeToggle) {
    elements.themeToggle.setAttribute("aria-label", `Stilfenster öffnen. Aktueller Stil: ${currentThemeMeta.label}`);
    elements.themeToggle.title = `Aktueller Stil: ${currentThemeMeta.label}`;
    elements.themeToggle.dataset.themeMode = nextTheme;
  }

  if (elements.themeToggleIcon) {
    elements.themeToggleIcon.innerHTML = currentThemeMeta.icon;
  }

  if (elements.themeToggleLabel) {
    elements.themeToggleLabel.textContent =
      nextTheme === "github" ? "Styles" : `Stil: ${currentThemeMeta.label}`;
  }

  elements.themeModalGrid
    ?.querySelectorAll("[data-theme-option]")
    .forEach((optionButton) => {
      const isActive = optionButton.dataset.themeOption === nextTheme;
      optionButton.classList.toggle("is-active", isActive);
      optionButton.setAttribute("aria-pressed", isActive ? "true" : "false");
    });

  if (persist) {
    window.localStorage.setItem(themeStorageKey, nextTheme);
  }

  if (nextTheme !== "github") {
    setGithubMenuOpen(false);
  }

  if (state.record && previousTheme !== nextTheme) {
    renderProductsTable();
    renderSummary();
    renderKitchenDiscards();
    setActiveSection(state.currentSection);
  }
}

function setThemeModalOpen(isOpen) {
  if (!elements.themeModal) {
    return;
  }
  elements.themeModal.hidden = !isOpen;
  document.body.classList.toggle("theme-modal-open", isOpen);
}

function setGithubMenuOpen(isOpen) {
  state.githubMenuOpen = Boolean(isOpen);
  document.body.classList.toggle("github-menu-open", state.githubMenuOpen);
  if (elements.githubMenuBackdrop) {
    elements.githubMenuBackdrop.hidden = !state.githubMenuOpen;
  }
}

function renderGithubFilterResults(query = "") {
  if (!elements.githubFilterResults) {
    return;
  }

  const normalizedQuery = normalizeSearchText(query);
  if (!normalizedQuery) {
    state.githubFilterMatches = [];
    elements.githubFilterResults.hidden = true;
    elements.githubFilterResults.innerHTML = "";
    return;
  }

  const matches = getGithubFilterTargets()
    .map((target) => {
      const haystack = normalizeSearchText([target.label, ...(target.keywords || [])].join(" "));
      const position = haystack.indexOf(normalizedQuery);
      return { target, position };
    })
    .filter((item) => item.position !== -1)
    .sort((left, right) => left.position - right.position || left.target.label.localeCompare(right.target.label))
    .slice(0, 8)
    .map((item) => item.target);

  state.githubFilterMatches = matches;
  elements.githubFilterResults.hidden = matches.length === 0;
  elements.githubFilterResults.innerHTML = matches
    .map(
      (match) => `
        <button
          class="github-filter-result"
          type="button"
          data-role="github-filter-result"
          data-search-target="${match.id}"
        >
          <span class="github-filter-result-label">${match.label}</span>
          <span class="github-filter-result-meta">${sectionMeta[match.sectionKey]?.title || match.sectionKey}</span>
        </button>
      `,
    )
    .join("");
}

function closeGithubFilterResults() {
  state.githubFilterMatches = [];
  if (elements.githubFilterResults) {
    elements.githubFilterResults.hidden = true;
    elements.githubFilterResults.innerHTML = "";
  }
}

function navigateToGithubFilterTarget(target) {
  if (!target) {
    return;
  }

  if (typeof target.productIndex === "number") {
    state.expandedProducts.add(target.productIndex);
  }

  setActiveSection(target.sectionKey);
  setGithubMenuOpen(false);
  closeGithubFilterResults();

  window.setTimeout(() => {
    const node = document.querySelector(target.selector);
    node?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, 40);
}

function renderThemeOptions() {
  if (!elements.themeModalGrid) {
    return;
  }

  elements.themeModalGrid.innerHTML = themeModes
    .map((themeKey) => {
      const meta = themeModeMeta[themeKey];
      const isActive = state.theme === themeKey;
      return `
        <button
          class="theme-option-card theme-option-card--${themeKey}${isActive ? " is-active" : ""}"
          type="button"
          data-role="theme-option"
          data-theme-option="${themeKey}"
          aria-pressed="${isActive ? "true" : "false"}"
        >
          <span class="theme-option-preview" aria-hidden="true">
            <span class="theme-option-swatch" style="background:${meta.preview[0]}"></span>
            <span class="theme-option-swatch" style="background:${meta.preview[1]}"></span>
            <span class="theme-option-swatch" style="background:${meta.preview[2]}"></span>
          </span>
          <span class="theme-option-head">
            <span class="theme-option-icon">${meta.icon}</span>
            <span class="theme-option-title">${meta.label}</span>
          </span>
          <span class="theme-option-description">${meta.description}</span>
        </button>
      `;
    })
    .join("");
}

function handleThemeToggle() {
  setThemeModalOpen(true);
}

function handleThemeModalClick(event) {
  if (
    event.target.closest('[data-role="theme-modal-close"]') ||
    event.target === elements.themeModalClose
  ) {
    setThemeModalOpen(false);
    return;
  }

  const themeOption = event.target.closest("[data-theme-option]");
  if (!themeOption) {
    return;
  }

  applyTheme(themeOption.dataset.themeOption, { persist: true });
  setThemeModalOpen(false);
}

function handleGithubMenuToggle() {
  if (state.theme !== "github") {
    return;
  }
  setGithubMenuOpen(!state.githubMenuOpen);
}

function handleGithubFilterInput(event) {
  if (state.theme !== "github") {
    return;
  }
  renderGithubFilterResults(event.target.value);
}

function handleGithubFilterKeydown(event) {
  if (event.key === "Enter" && state.githubFilterMatches.length) {
    event.preventDefault();
    navigateToGithubFilterTarget(state.githubFilterMatches[0]);
    elements.githubFilterInput?.blur();
    return;
  }

  if (event.key === "Escape") {
    closeGithubFilterResults();
    elements.githubFilterInput?.blur();
  }
}

function handleGithubFilterResultsClick(event) {
  const resultButton = event.target.closest("[data-search-target]");
  if (!resultButton) {
    return;
  }

  const target = state.githubFilterMatches.find(
    (item) => item.id === resultButton.dataset.searchTarget,
  );
  navigateToGithubFilterTarget(target);
}

function handleGlobalKeydown(event) {
  if (event.key === "Escape" && elements.themeModal && !elements.themeModal.hidden) {
    setThemeModalOpen(false);
    return;
  }
  if (event.key === "Escape" && state.githubMenuOpen) {
    setGithubMenuOpen(false);
  }
}

function handleDocumentClick(event) {
  if (!elements.githubFilterResults || !elements.githubFilterInput) {
    return;
  }

  const withinFilterUi =
    event.target === elements.githubFilterInput ||
    event.target.closest(".github-filter-shell");
  if (!withinFilterUi) {
    closeGithubFilterResults();
  }
}

function handleSystemThemeChange(event) {
  const storedTheme = window.localStorage.getItem(themeStorageKey);
  if (themeModes.includes(storedTheme)) {
    return;
  }
  applyTheme(event.matches ? "dark" : "light");
}

function stripAccessKeyFromAddressBar() {
  const url = new URL(window.location.href);
  if (!url.searchParams.has("access_key")) {
    return;
  }
  url.searchParams.delete("access_key");
  const cleanUrl = `${url.pathname}${url.search}${url.hash}`;
  window.history.replaceState({}, document.title, cleanUrl || "/");
}

function withAccessKey(urlValue) {
  if (!state.accessKey) {
    return urlValue;
  }
  const url = new URL(urlValue, window.location.origin);
  url.searchParams.set("access_key", state.accessKey);
  return url.toString();
}

async function loadConfig() {
  const payload = await fetchJson("/api/config");
  state.config = payload.template;
}

async function loadRecordsList() {
  const payload = await fetchJson("/api/records");
  state.records = payload.items;
  renderRecordsList();
}

async function loadRecord(dateValue) {
  const payload = await fetchJson(`/api/records/${dateValue}`);
  state.record = payload.record;
  state.expandedProducts = new Set();
  state.exportInfo = null;
  state.saveStatus = "idle";
  renderAll();
}

async function persistDirtyRecord() {
  if (state.saveStatus === "dirty") {
    await saveRecord({ silent: true });
  }
}

async function saveRecord({ silent = false } = {}) {
  if (!state.record) {
    return;
  }

  const payload = await fetchJson(`/api/records/${state.record.date}`, {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(state.record),
  });

  state.record = payload.record;
  state.saveStatus = "saved";
  renderSaveStatus();
  await loadRecordsList();

  if (!silent) {
    window.setTimeout(() => {
      if (state.saveStatus === "saved") {
        state.saveStatus = "idle";
        renderSaveStatus();
      }
    }, 1800);
  }
}

function scheduleSave() {
  state.saveStatus = "dirty";
  state.exportInfo = null;
  renderSaveStatus();
  renderExportResult();
  window.clearTimeout(state.saveTimer);
  state.saveTimer = window.setTimeout(() => {
    saveRecord({ silent: true }).catch((error) => {
      console.error(error);
      state.saveStatus = "error";
      renderSaveStatus();
    });
  }, 850);
}

function renderSaveStatus() {
  const node = elements.saveStatus;
  node.classList.remove("dirty", "saved");

  if (state.saveStatus === "dirty") {
    node.textContent = "Ungespeicherte Änderungen vorhanden.";
    node.classList.add("dirty");
    return;
  }
  if (state.saveStatus === "saved") {
    node.textContent = "Änderungen gespeichert.";
    node.classList.add("saved");
    return;
  }
  if (state.saveStatus === "error") {
    node.textContent = "Speichern fehlgeschlagen. Bitte Serververbindung prüfen.";
    node.classList.add("dirty");
    return;
  }
  node.textContent = "Noch keine Änderungen gespeichert.";
}

function renderHeaderMeta() {
  const record = state.record;
  elements.recordDate.value = record.date;
  elements.responsibleInput.value = record.responsible || "";
  elements.weekdayValue.textContent = record.weekday || germanWeekday(record.date);
}

function renderExportResult() {
  const hasExport = Boolean(state.exportInfo);
  elements.exportResult.hidden = !hasExport;

  if (!hasExport) {
    elements.exportDownloadLink.href = "#";
    elements.exportDownloadLink.download = "";
    elements.exportUrl.value = "";
    return;
  }

  elements.exportDownloadLink.href = state.exportInfo.url;
  elements.exportDownloadLink.download = state.exportInfo.filename;
  elements.exportUrl.value = state.exportInfo.url;
}

function renderRecordsList() {
  const currentDate = state.record?.date;
  if (!state.records.length) {
    elements.recordsList.innerHTML = '<p class="muted">Noch keine Einträge vorhanden.</p>';
    return;
  }

  elements.recordsList.innerHTML = state.records
    .map((item) => {
      const activeClass = item.date === currentDate ? " is-active" : "";
      const responsible = item.responsible || "Keine verantwortliche Person";
      return `
        <article class="record-item${activeClass}">
          <button class="record-item-main" type="button" data-date="${item.date}">
            <strong>${formatDateLabel(item.date)}</strong>
            <span>${responsible}</span>
            <span class="muted">${formatDateTime(item.updated_at)}</span>
          </button>
          <button
            class="record-delete-button"
            type="button"
            data-delete-date="${item.date}"
            aria-label="Eintrag für ${formatDateLabel(item.date)} löschen"
          >
            Löschen
          </button>
        </article>
      `;
    })
    .join("");
}

function renderSupervisors() {
  const supervisors = state.record.supervisors;
  const fields = [
    ["early_sale", "Frühverkauf"],
    ["production", "Produktion"],
    ["purchase", "Einkauf"],
    ["rewe", "Rewe"],
    ["controlling", "Controlling"],
  ];

  elements.departmentSupervisorsGrid.innerHTML = fields
    .map(
      ([key, label]) => `
        <label class="supervisor-field">
          <span>${label}</span>
          <input type="text" data-role="supervisor" data-key="${key}" value="${supervisors[key] || ""}" />
        </label>
      `,
    )
    .join("");
}

function metricClass(value) {
  if (value < 0) {
    return "metric-negative";
  }
  if (value > 0) {
    return "metric-positive";
  }
  return "";
}

function renderProductInput(index, field, label, value, options = {}) {
  const stepAttr = options.step ? ` step="${options.step}"` : "";
  return `
    <label class="product-field">
      <span>${label}</span>
      <input
        class="cell-input number"
        type="number"
        ${stepAttr}
        data-role="product"
        data-index="${index}"
        data-field="${field}"
        value="${value}"
      />
    </label>
  `;
}

function renderProductDisplayField(label, value, metricName, classes = "") {
  return `
    <div class="product-field product-field-static">
      <span>${label}</span>
      <strong class="product-field-value ${classes}" data-metric="${metricName}">${value}</strong>
    </div>
  `;
}

function renderProductsTable() {
  elements.productsBody.innerHTML = state.record.products
    .map((product, index) => {
      const metrics = computeProductMetrics(product);
      const forceExpanded = state.theme === "github";
      const isExpanded = forceExpanded || state.expandedProducts.has(index);
      const isVortagOnly = Boolean(product.vortag_only);
      return `
        <article class="product-card${isExpanded ? " is-open" : ""}" data-product-index="${index}">
          <button
            class="product-toggle"
            type="button"
            data-role="product-toggle"
            data-index="${index}"
            aria-expanded="${isExpanded ? "true" : "false"}"
            aria-controls="product-details-${index}"
          >
            <span class="product-toggle-name">${product.name}</span>
            <span class="product-toggle-icon" aria-hidden="true"></span>
          </button>
          <div
            id="product-details-${index}"
            class="product-details"
            ${isExpanded ? "" : "hidden"}
          >
            <div class="product-grid">
              ${
                isVortagOnly
                  ? `
                    ${renderProductInput(index, "previous_day", "Vortag", product.previous_day)}
                    ${renderProductInput(index, "discarded", "Abgeschrieben", product.discarded)}
                    ${renderProductInput(index, "article_report", "Artikelbericht", product.article_report)}
                  `
                  : `
                    ${renderProductInput(index, "price", "VK-Preis", product.price, { step: "0.1" })}
                    ${renderProductInput(index, "previous_day", "Vortag", product.previous_day)}
                    ${renderProductInput(index, "pause_1", "1. Pause", product.pause_1)}
                    ${renderProductInput(index, "pause_2", "2. Pause", product.pause_2)}
                    ${renderProductInput(index, "pause_3", "3. Pause", product.pause_3)}
                    ${renderProductDisplayField("Verkauft", formatInteger(metrics.sold), "sold", "number")}
                    ${renderProductInput(index, "chilled", "Gekühlt", product.chilled)}
                    ${renderProductInput(index, "discarded", "Abgeschrieben", product.discarded)}
                    ${renderProductInput(index, "article_report", "Artikelbericht", product.article_report)}
                  `
              }
            </div>
            ${
              isVortagOnly
                ? ""
                : `
                  <div class="product-metrics">
                    <article class="product-metric-card">
                      <span class="product-metric-label">Summe</span>
                      <strong class="product-metric-value number" data-metric="produced_total">${formatInteger(metrics.producedTotal)}</strong>
                    </article>
                    <article class="product-metric-card">
                      <span class="product-metric-label">Differenz Stk.</span>
                      <strong class="product-metric-value number ${metricClass(metrics.differenceUnits)}" data-metric="difference_units">${formatInteger(metrics.differenceUnits)}</strong>
                    </article>
                    <article class="product-metric-card">
                      <span class="product-metric-label">Differenz €</span>
                      <strong class="product-metric-value money ${metricClass(metrics.differenceEuro)}" data-metric="difference_euro">${formatMoney(metrics.differenceEuro)} €</strong>
                    </article>
                  </div>
                `
            }
          </div>
        </article>
      `;
    })
    .join("");
}

function renderCountMetric(periodKey, sectionKey, outputKey, value, metricValue = 0) {
  return `
    <span
      class="inline-metric ${metricClass(metricValue)}"
      data-count-output="${outputKey}"
      data-period="${periodKey}"
      data-section="${sectionKey}"
    >
      ${formatInteger(value)}
    </span>
  `;
}

function renderInventoryRow({
  periodKey,
  sectionKey,
  locationLabel,
  casesField,
  casesValue,
  totalOutput,
  totalLabel,
  packSize,
  includeSingles = false,
  singlesValue = 0,
  packageValue = 0,
  finalValue = 0,
}) {
  return `
    <div class="count-location-row${includeSingles ? " is-mensa" : ""}">
      <div class="count-location-name">
        <strong>${locationLabel}</strong>
      </div>
      <div class="count-location-fields${includeSingles ? " is-mensa" : ""}">
        <label class="field-label">
          <span>Kisten</span>
          <input
            type="number"
            data-role="count"
            data-period="${periodKey}"
            data-section="${sectionKey}"
            data-field="${casesField}"
            value="${casesValue}"
          />
        </label>
        <label class="field-label">
          <span>x${packSize}</span>
          ${renderCountMetric(periodKey, sectionKey, totalOutput, packageValue)}
        </label>
        ${
          includeSingles
            ? `
              <label class="field-label">
                <span>einzelne Päckchen</span>
                <input
                  type="number"
                  data-role="count"
                  data-period="${periodKey}"
                  data-section="${sectionKey}"
                  data-field="mensa_single_packs"
                  value="${singlesValue}"
                />
              </label>
              <label class="field-label">
                <span>${totalLabel}</span>
                ${renderCountMetric(periodKey, sectionKey, "mensa_total", finalValue, finalValue)}
              </label>
            `
            : ""
        }
      </div>
    </div>
  `;
}

function renderCountSection(periodKey, sectionKey, title) {
  const section = state.record.counts[periodKey][sectionKey];
  const packSize = countPackSizes[sectionKey];
  const metrics = computeCountMetrics(section, packSize);
  const periodLabel = periodKey === "morning" ? "Vormittag" : "Nachmittag";
  return `
    <article class="count-card">
      <div class="count-card-header">
        <h4>${title}</h4>
        <span>${periodLabel} · x${packSize} pro Kiste</span>
      </div>
      <div class="count-location-list">
        ${renderInventoryRow({
          periodKey,
          sectionKey,
          locationLabel: "Garage",
          casesField: "garage_cases",
          casesValue: section.garage_cases,
          totalOutput: "garage_total",
          totalLabel: `x${packSize}`,
          packSize,
          packageValue: metrics.garageTotal,
        })}
        ${renderInventoryRow({
          periodKey,
          sectionKey,
          locationLabel: "Marketingraum",
          casesField: "marketing_room_cases",
          casesValue: section.marketing_room_cases,
          totalOutput: "marketing_room_total",
          totalLabel: `x${packSize}`,
          packSize,
          packageValue: metrics.marketingRoomTotal,
        })}
        ${renderInventoryRow({
          periodKey,
          sectionKey,
          locationLabel: "Mensa",
          casesField: "mensa_cases",
          casesValue: section.mensa_cases,
          totalOutput: "mensa_cases_total",
          totalLabel: "Gesamt",
          packSize,
          includeSingles: true,
          singlesValue: section.mensa_single_packs,
          packageValue: metrics.mensaCasesTotal,
          finalValue: metrics.mensaTotal,
        })}
      </div>
      <div class="count-total-row">
        <span>Gesamt ${periodLabel}</span>
        <strong
          class="inline-metric"
          data-count-summary="period_total"
          data-period="${periodKey}"
          data-section="${sectionKey}"
        >
          ${formatInteger(metrics.total)}
        </strong>
      </div>
    </article>
  `;
}

function renderOverallCountCard(sectionKey, title) {
  const overview = computeCountOverview();
  const morning = overview.morning[sectionKey].total;
  const afternoon = overview.afternoon[sectionKey].total;
  const total = overview.total[sectionKey];
  return `
    <article class="count-overall-card">
      <h4>${title}</h4>
      <div class="count-overall-grid">
        <div class="count-overall-item">
          <span>Vormittag</span>
          <strong
            class="count-overall-value"
            data-count-summary="period_total"
            data-period="morning"
            data-section="${sectionKey}"
          >
            ${formatInteger(morning)}
          </strong>
        </div>
        <div class="count-overall-item">
          <span>Nachmittag</span>
          <strong
            class="count-overall-value"
            data-count-summary="period_total"
            data-period="afternoon"
            data-section="${sectionKey}"
          >
            ${formatInteger(afternoon)}
          </strong>
        </div>
        <div class="count-overall-item">
          <span>Gesamt</span>
          <strong
            class="count-overall-value ${metricClass(total)}"
            data-count-summary="overall_total"
            data-section="${sectionKey}"
          >
            ${formatInteger(total)}
          </strong>
        </div>
      </div>
    </article>
  `;
}

function renderCounts() {
  elements.countsGrid.innerHTML = `
	    <article class="period-card">
	      <div class="period-card-head">
	        <h3>Vormittag</h3>
	        <span>Durstlöscher und Milchdrinks nach Bereich erfassen</span>
	      </div>
	      <div class="period-grid">
	        ${renderCountSection("morning", "durst", "Durstlöscher")}
	        ${renderCountSection("morning", "milkdrink", "Milchdrinks")}
	      </div>
	    </article>
	    <article class="period-card">
	      <div class="period-card-head">
	        <h3>Nachmittag</h3>
	        <span>Gleiche Struktur wie am Vormittag</span>
	      </div>
	      <div class="period-grid">
	        ${renderCountSection("afternoon", "durst", "Durstlöscher")}
	        ${renderCountSection("afternoon", "milkdrink", "Milchdrinks")}
	      </div>
	    </article>
      <article class="period-card">
	      <div class="period-card-head">
	        <h3>Gesamt</h3>
	        <span>Vormittag minus Nachmittag</span>
	      </div>
        <div class="count-overall-stack">
          ${renderOverallCountCard("durst", "Durstlöscher")}
          ${renderOverallCountCard("milkdrink", "Milchdrinks")}
        </div>
	    </article>
	  `;
}

function updateCountMetricNode(node, text, value = 0) {
  if (!node) {
    return;
  }
  node.textContent = text;
  node.classList.remove("metric-negative", "metric-positive");
  if (value < 0) {
    node.classList.add("metric-negative");
  } else if (value > 0) {
    node.classList.add("metric-positive");
  }
}

function refreshCountViews() {
  if (!state.record) {
    return;
  }

  const overview = computeCountOverview();
  const sections = ["durst", "milkdrink"];
  const outputKeys = [
    ["garage_total", "garageTotal"],
    ["marketing_room_total", "marketingRoomTotal"],
    ["mensa_cases_total", "mensaCasesTotal"],
    ["mensa_total", "mensaTotal"],
  ];

  for (const periodKey of ["morning", "afternoon"]) {
    for (const sectionKey of sections) {
      const metrics = overview[periodKey][sectionKey];
      for (const [outputKey, metricKey] of outputKeys) {
        updateCountMetricNode(
          elements.countsGrid.querySelector(
            `[data-count-output="${outputKey}"][data-period="${periodKey}"][data-section="${sectionKey}"]`,
          ),
          formatInteger(metrics[metricKey]),
          0,
        );
      }

      updateCountMetricNode(
        elements.countsGrid.querySelector(
          `[data-count-summary="period_total"][data-period="${periodKey}"][data-section="${sectionKey}"]`,
        ),
        formatInteger(metrics.total),
        0,
      );
    }
  }

  for (const sectionKey of sections) {
    updateCountMetricNode(
      elements.countsGrid.querySelector(
        `[data-count-summary="overall_total"][data-section="${sectionKey}"]`,
      ),
      formatInteger(overview.total[sectionKey]),
      overview.total[sectionKey],
    );
  }
}

function renderKitchenDiscards() {
  const capacity =
    state.config?.kitchen_discard_capacity || state.record.kitchen_discards?.length || 15;
  const items = buildKitchenDiscards(state.record.products, capacity);

  if (!items.length) {
    elements.kitchenDiscardsList.innerHTML =
      '<p class="muted auto-note">Noch keine Produktabschreibungen eingetragen.</p>';
    return;
  }

  elements.kitchenDiscardsList.innerHTML = items
    .map(
      (item) => `
        <div class="list-row auto-row">
          <div class="pill-label">${item.product_name}</div>
          <div class="pill-value">${formatInteger(item.quantity)}</div>
        </div>
      `,
    )
    .join("");
}

function renderSummary() {
  const discardedTotal = state.record.products.reduce(
    (accumulator, product) => accumulator + normalizeNumber(product.discarded),
    0,
  );
  const differenceTotal = state.record.products.reduce(
    (accumulator, product) => accumulator + computeProductMetrics(product).differenceEuro,
    0,
  );

  elements.summaryDiscarded.textContent = formatInteger(discardedTotal);
  elements.summaryDifference.textContent = `${formatMoney(differenceTotal)} €`;
}

function updateProductMetricNode(node, text, value) {
  if (!node) {
    return;
  }
  node.textContent = text;
  node.classList.remove("metric-negative", "metric-positive");
  if (value < 0) {
    node.classList.add("metric-negative");
  } else if (value > 0) {
    node.classList.add("metric-positive");
  }
}

function updateProductRowMetrics(index) {
  const card = elements.productsBody.querySelector(`[data-product-index="${index}"]`);
  if (!card) {
    return;
  }

  const metrics = computeProductMetrics(state.record.products[index]);
  updateProductMetricNode(
    card.querySelector('[data-metric="sold"]'),
    formatInteger(metrics.sold),
    0,
  );
  updateProductMetricNode(
    card.querySelector('[data-metric="produced_total"]'),
    formatInteger(metrics.producedTotal),
    0,
  );
  updateProductMetricNode(
    card.querySelector('[data-metric="difference_units"]'),
    formatInteger(metrics.differenceUnits),
    metrics.differenceUnits,
  );
  updateProductMetricNode(
    card.querySelector('[data-metric="difference_euro"]'),
    `${formatMoney(metrics.differenceEuro)} €`,
    metrics.differenceEuro,
  );
}

function updateProductExpansion(index) {
  const card = elements.productsBody.querySelector(`[data-product-index="${index}"]`);
  if (!card) {
    return;
  }

  const isExpanded = state.expandedProducts.has(index);
  const toggleButton = card.querySelector('[data-role="product-toggle"]');
  const details = card.querySelector(".product-details");

  card.classList.toggle("is-open", isExpanded);
  toggleButton?.setAttribute("aria-expanded", isExpanded ? "true" : "false");
  if (details) {
    details.hidden = !isExpanded;
  }
}

function setActiveSection(sectionKey) {
  state.currentSection = sectionKey;
  const meta = sectionMeta[sectionKey] || sectionMeta.date;
  elements.sectionTabs.forEach((button) => {
    const isActive = button.dataset.sectionTab === sectionKey;
    button.classList.toggle("is-active", isActive);
    button.setAttribute("aria-selected", isActive ? "true" : "false");
    button.tabIndex = isActive ? 0 : -1;
  });
  elements.sectionPanels.forEach((panel) => {
    const isActive = panel.dataset.sectionPanel === sectionKey;
    panel.classList.toggle("is-active", isActive);
    panel.hidden = !isActive;
    panel.setAttribute("aria-hidden", isActive ? "false" : "true");
  });
  if (elements.currentSectionKicker) {
    elements.currentSectionKicker.textContent = meta.kicker;
  }
  if (elements.currentSectionTitle) {
    elements.currentSectionTitle.textContent = meta.title;
  }
}

function renderAll() {
  renderHeaderMeta();
  renderSaveStatus();
  renderExportResult();
  renderRecordsList();
  renderSupervisors();
  renderProductsTable();
  renderCounts();
  refreshCountViews();
  renderKitchenDiscards();
  renderSummary();
  setActiveSection(state.currentSection);
  if (state.theme === "github" && elements.githubFilterInput?.value) {
    renderGithubFilterResults(elements.githubFilterInput.value);
  }
}

function updateNestedState(target, field, value) {
  target[field] = numberFields.has(field) ? normalizeNumber(value) : value;
}

function handleInput(event) {
  const target = event.target;
  const role = target.dataset.role;

  if (target === elements.responsibleInput) {
    state.record.responsible = target.value;
    scheduleSave();
    return;
  }

  if (!role) {
    return;
  }

  if (role === "product") {
    const index = Number(target.dataset.index);
    const item = state.record.products[index];
    updateNestedState(item, target.dataset.field, target.value);
    updateProductRowMetrics(index);
    renderSummary();
    renderKitchenDiscards();
    scheduleSave();
    return;
  }

  if (role === "supervisor") {
    updateNestedState(state.record.supervisors, target.dataset.key, target.value);
    scheduleSave();
    return;
  }

  if (role === "count") {
    const section = state.record.counts[target.dataset.period][target.dataset.section];
    updateNestedState(section, target.dataset.field, target.value);
    refreshCountViews();
    scheduleSave();
    return;
  }
}

function handleChange(event) {
  const target = event.target;
  if (target.dataset.role === "count") {
    refreshCountViews();
  }
}

function handleProductToggle(event) {
  if (state.theme === "github") {
    return;
  }
  const toggleButton = event.target.closest('[data-role="product-toggle"]');
  if (!toggleButton) {
    return;
  }

  const index = Number(toggleButton.dataset.index);
  if (state.expandedProducts.has(index)) {
    state.expandedProducts.delete(index);
  } else {
    state.expandedProducts.add(index);
  }
  updateProductExpansion(index);
}

async function handleRecordSwitch(event) {
  const button = event.target.closest("[data-date]");
  if (!button) {
    return;
  }
  const nextDate = button.dataset.date;
  await persistDirtyRecord();
  await loadRecord(nextDate);
}

async function handleRecordDelete(event) {
  const button = event.target.closest("[data-delete-date]");
  if (!button) {
    return false;
  }

  const dateValue = button.dataset.deleteDate;
  const confirmed = window.confirm(`Eintrag für ${formatDateLabel(dateValue)} wirklich löschen?`);
  if (!confirmed) {
    return true;
  }

  const deletingCurrentRecord = state.record?.date === dateValue;
  if (!deletingCurrentRecord) {
    await persistDirtyRecord();
  }

  await fetchJson(`/api/records/${dateValue}`, { method: "DELETE" });
  await loadRecordsList();

  if (!deletingCurrentRecord) {
    return true;
  }

  const fallbackDate = state.records[0]?.date;
  const nextDate = fallbackDate && fallbackDate !== dateValue ? fallbackDate : todayIso();
  await loadRecord(nextDate);
  return true;
}

async function handleDateChange() {
  const nextDate = elements.recordDate.value;
  await persistDirtyRecord();
  await loadRecord(nextDate);
}

function handleSectionSwitch(event) {
  const button = event.target.closest("[data-section-tab]");
  if (!button) {
    return;
  }
  setActiveSection(button.dataset.sectionTab);
  if (state.theme === "github") {
    setGithubMenuOpen(false);
  }
  button.blur();
  document.querySelector(".main-panel")?.scrollIntoView({ behavior: "smooth", block: "start" });
}

function handleExportDownloadClick(event) {
  if (!state.exportInfo || window.top === window) {
    return;
  }

  event.preventDefault();
  window.top.postMessage(
    {
      type: "canteen-control-download",
      url: state.exportInfo.url,
      filename: state.exportInfo.filename,
    },
    "*",
  );
}

async function handleExport() {
  await saveRecord({ silent: true });
  const exportUrl = new URL(withAccessKey(`/api/records/${state.record.date}/export`));
  exportUrl.searchParams.set("_download_ts", String(Date.now()));
  state.exportInfo = {
    filename: `Produktionsliste-${state.record.date}-${fileTimestamp()}.xlsx`,
    url: exportUrl.toString(),
  };
  renderExportResult();
}

async function init() {
  state.accessKey = readAccessKey();
  renderThemeOptions();
  applyTheme(readThemePreference());
  stripAccessKeyFromAddressBar();
  await loadConfig();
  await loadRecordsList();

  const initialDate = state.records[0]?.date || todayIso();
  await loadRecord(initialDate);

  elements.recordDate.addEventListener("change", handleDateChange);
  elements.saveButton.addEventListener("click", () => {
    saveRecord().catch((error) => {
      console.error(error);
      state.saveStatus = "error";
      renderSaveStatus();
    });
  });
  elements.exportButton.addEventListener("click", () => {
    handleExport().catch((error) => {
      console.error(error);
      state.saveStatus = "error";
      renderSaveStatus();
    });
  });
  elements.exportDownloadLink.addEventListener("click", handleExportDownloadClick);
  elements.todayButton.addEventListener("click", async () => {
    await persistDirtyRecord();
    await loadRecord(todayIso());
  });
  elements.githubMenuToggle?.addEventListener("click", handleGithubMenuToggle);
  elements.githubMenuClose?.addEventListener("click", () => setGithubMenuOpen(false));
  elements.githubMenuBackdrop?.addEventListener("click", () => setGithubMenuOpen(false));
  elements.githubFilterInput?.addEventListener("input", handleGithubFilterInput);
  elements.githubFilterInput?.addEventListener("focus", (event) => {
    if (event.target.value) {
      renderGithubFilterResults(event.target.value);
    }
  });
  elements.githubFilterInput?.addEventListener("keydown", handleGithubFilterKeydown);
  elements.githubFilterResults?.addEventListener("click", handleGithubFilterResultsClick);
  elements.themeToggle?.addEventListener("click", handleThemeToggle);
  elements.themeModal?.addEventListener("click", handleThemeModalClick);
  elements.themeModalClose?.addEventListener("click", () => setThemeModalOpen(false));
  if (typeof prefersDarkScheme.addEventListener === "function") {
    prefersDarkScheme.addEventListener("change", handleSystemThemeChange);
  } else if (typeof prefersDarkScheme.addListener === "function") {
    prefersDarkScheme.addListener(handleSystemThemeChange);
  }
  window.addEventListener("keydown", handleGlobalKeydown);
  document.addEventListener("click", handleDocumentClick);

  document.body.addEventListener("input", handleInput);
  document.body.addEventListener("change", handleChange);
  elements.productsBody.addEventListener("click", handleProductToggle);
  elements.recordsList.addEventListener("click", (event) => {
    handleRecordDelete(event)
      .then((handled) => {
        if (handled) {
          return;
        }
        return handleRecordSwitch(event);
      })
      .catch((error) => {
        console.error(error);
      });
  });
  elements.sectionTabs.forEach((button) => {
    button.addEventListener("click", handleSectionSwitch);
  });

  if ("serviceWorker" in navigator && !state.accessKey) {
    navigator.serviceWorker.register("/static/sw.js").catch((error) => {
      console.error("Service worker registration failed", error);
    });
  }
}

window.addEventListener("DOMContentLoaded", () => {
  init().catch((error) => {
    console.error(error);
    elements.weekdayValue.textContent = "Laden fehlgeschlagen";
    elements.saveStatus.textContent = String(error);
    elements.saveStatus.classList.add("dirty");
  });
});
