const GEMINI_URL = "https://gemini.google.com/";

function getTodayISO() {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

let entries = [];
let schedule = { date: getTodayISO(), Morning: false, Evening: false };
let activeTopic = "all";
let searchQuery = "";
let apiError = "";
let isEphemeralStorage = false;

const notesFeedEl = document.getElementById("notesFeed");
const searchInputEl = document.getElementById("searchInput");
const navItemEls = document.querySelectorAll(".nav-item");
const checkinBtnEls = document.querySelectorAll(".checkin-btn");

const addNewsBtn = document.getElementById("addNewsBtn");
const addModal = document.getElementById("addModal");
const closeModalBtn = document.getElementById("closeModalBtn");
const cancelModalBtn = document.getElementById("cancelModalBtn");
const addNewsForm = document.getElementById("addNewsForm");

const gateNameInput = document.getElementById("gateNameInput");
const gateHint = document.getElementById("gateHint");
const detailsSection = document.getElementById("detailsSection");
const openGeminiLink = document.getElementById("openGeminiLink");
const submitBtn = document.getElementById("submitBtn");

const itemSlotInput = document.getElementById("itemSlot");
const itemDateInput = document.getElementById("itemDate");
const batchRowsEl = document.getElementById("batchRows");
const addRowBtn = document.getElementById("addRowBtn");

async function fetchInitialData() {
  try {
    const res = await fetch("/api/entries", { cache: "no-store" });
    const data = await res.json();
    isEphemeralStorage = Boolean(data.ephemeral);
    if (!res.ok) {
      apiError = data.error || `Failed to load entries (HTTP ${res.status}).`;
      entries = [];
    } else {
      apiError = "";
      entries = data.entries || [];
      schedule = data.schedule || schedule;
    }
  } catch (err) {
    apiError = err.message || "Network error while loading entries.";
    entries = [];
  }
  renderSchedule();
  renderFeed();
}

function isOlderThan3Months(isoDate) {
  if (!isoDate) return false;
  const entryTime = new Date(isoDate + "T00:00:00").getTime();
  const nowTime = new Date(getTodayISO() + "T00:00:00").getTime();
  const diffDays = (nowTime - entryTime) / (1000 * 60 * 60 * 24);
  return diffDays >= 90;
}

function formatDayHeading(isoDate) {
  const today = getTodayISO();
  const [y, m, d] = isoDate.split("-").map(Number);
  const dateObj = new Date(y, m - 1, d);
  const formatted = dateObj.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
  return isoDate === today ? `Today, ${formatted}` : formatted;
}

function renderSchedule() {
  checkinBtnEls.forEach((btn) => {
    const slot = btn.dataset.slot;
    btn.classList.toggle("done", Boolean(schedule[slot]));
  });
}

function renderFeed() {
  const q = searchQuery.trim().toLowerCase();
  const filtered = entries
    .filter((entry) => {
      if (activeTopic !== "all" && entry.topic !== activeTopic) return false;
      if (!q) return true;
      return (
        entry.title.toLowerCase().includes(q) ||
        entry.topic.toLowerCase().includes(q) ||
        (entry.description && entry.description.toLowerCase().includes(q)) ||
        (entry.details && entry.details.toLowerCase().includes(q))
      );
    })
    .sort((a, b) => {
      if (a.date !== b.date) return b.date.localeCompare(a.date);
      return (b.createdAt || 0) - (a.createdAt || 0);
    });

  notesFeedEl.innerHTML = "";

  if (apiError) {
    const errBanner = document.createElement("div");
    errBanner.className = "status-banner status-error";
    errBanner.textContent = apiError;
    notesFeedEl.appendChild(errBanner);
    return;
  }

  if (isEphemeralStorage) {
    const warnBanner = document.createElement("div");
    warnBanner.className = "status-banner status-warn";
    warnBanner.textContent =
      "Temporary serverless storage active: set SUPABASE_URL and SUPABASE_KEY in Vercel Environment Variables and redeploy to persist entries across refreshes.";
    notesFeedEl.appendChild(warnBanner);
  }

  if (filtered.length === 0) {
    const emptyEl = document.createElement("div");
    emptyEl.className = "empty-state";
    emptyEl.textContent = "No entries yet.";
    notesFeedEl.appendChild(emptyEl);
    return;
  }

  const byDay = new Map();
  for (const entry of filtered) {
    if (!byDay.has(entry.date)) byDay.set(entry.date, new Map());
    const byTopic = byDay.get(entry.date);
    if (!byTopic.has(entry.topic)) byTopic.set(entry.topic, []);
    byTopic.get(entry.topic).push(entry);
  }

  for (const [date, topicMap] of byDay.entries()) {
    const daySection = document.createElement("section");
    daySection.className = "day-section";

    let totalForDay = 0;
    for (const list of topicMap.values()) totalForDay += list.length;

    const dayHeader = document.createElement("div");
    dayHeader.className = "day-header";

    const dayTitle = document.createElement("h2");
    dayTitle.className = "day-title";
    dayTitle.textContent = formatDayHeading(date);

    const dayCount = document.createElement("span");
    dayCount.className = "day-count";
    dayCount.textContent = `${totalForDay} ${totalForDay === 1 ? "ITEM" : "ITEMS"}`;

    dayHeader.append(dayTitle, dayCount);
    daySection.appendChild(dayHeader);

    const topicGrid = document.createElement("div");
    topicGrid.className = "topic-grid";

    for (const [topic, items] of topicMap.entries()) {
      const topicBlock = document.createElement("div");
      topicBlock.className = "topic-block";

      const topicHeader = document.createElement("div");
      topicHeader.className = "topic-header";
      topicHeader.textContent = topic;
      topicBlock.appendChild(topicHeader);

      const listEl = document.createElement("ul");
      listEl.className = "topic-list";

      for (const item of items) {
        const detailUrl = `/entry/${encodeURIComponent(item.id)}`;

        const li = document.createElement("li");
        li.className = "entry-item entry-clickable";

        const main = document.createElement("div");
        main.className = "entry-main";
        main.addEventListener("click", (e) => {
          if (e.target.closest("a")) return;
          window.location.href = detailUrl;
        });

        const top = document.createElement("div");
        top.className = "entry-top";

        const nameEl = document.createElement("a");
        nameEl.className = "entry-name entry-title-link";
        nameEl.href = detailUrl;
        nameEl.textContent = item.title;

        const slotEl = document.createElement("span");
        slotEl.className = "entry-slot";
        slotEl.textContent = item.slot || "Morning";

        top.append(nameEl, slotEl);
        main.appendChild(top);

        if (item.description) {
          const descEl = document.createElement("p");
          descEl.className = "entry-desc";
          descEl.textContent = item.description;
          main.appendChild(descEl);
        }

        if (item.link && item.link.trim()) {
          const linkEl = document.createElement("a");
          linkEl.className = "entry-link";
          linkEl.href = item.link.trim();
          linkEl.target = "_blank";
          linkEl.rel = "noopener noreferrer";
          const linkText = document.createElement("span");
          linkText.textContent = item.link.trim();
          linkEl.appendChild(linkText);
          linkEl.insertAdjacentHTML(
            "beforeend",
            `<svg width="12" height="12" viewBox="-2 -2 48 48" fill="none"><path stroke="currentColor" d="M18.333 25.667 40.333 3.667m-14.666 0h14.666v14.666m-5.5 6.417V40.333H3.667V9.167h15.583" stroke-width="4" /></svg>`
          );
          main.appendChild(linkEl);
        }

        li.appendChild(main);

        if (isOlderThan3Months(item.date)) {
          const delBtn = document.createElement("button");
          delBtn.className = "delete-btn";
          delBtn.type = "button";
          delBtn.title = "Remove";
          delBtn.setAttribute("aria-label", `Remove ${item.title}`);
          delBtn.textContent = "×";
          delBtn.addEventListener("click", async () => {
            const res = await fetch(`/api/entries/${encodeURIComponent(item.id)}`, {
              method: "DELETE",
            });
            const data = await res.json();
            if (data.entries) {
              entries = data.entries;
              renderFeed();
            }
          });
          li.appendChild(delBtn);
        }

        listEl.appendChild(li);
      }

      topicBlock.appendChild(listEl);
      topicGrid.appendChild(topicBlock);
    }

    daySection.appendChild(topicGrid);
    notesFeedEl.appendChild(daySection);
  }
}

function createBatchRow() {
  const row = document.createElement("div");
  row.className = "batch-row";

  const top = document.createElement("div");
  top.className = "batch-row-top";

  const titleInput = document.createElement("input");
  titleInput.type = "text";
  titleInput.className = "input row-title";
  titleInput.placeholder = "Headline / Title";
  titleInput.autocomplete = "off";

  const topicSelect = document.createElement("select");
  topicSelect.className = "input row-topic";
  ["World", "Technology", "Business", "General"].forEach((t) => {
    const opt = document.createElement("option");
    opt.value = t;
    opt.textContent = t;
    topicSelect.appendChild(opt);
  });

  const removeBtn = document.createElement("button");
  removeBtn.type = "button";
  removeBtn.className = "remove-row-btn";
  removeBtn.title = "Remove row";
  removeBtn.textContent = "×";
  removeBtn.addEventListener("click", () => {
    if (batchRowsEl.children.length > 1) {
      row.remove();
    }
  });

  top.append(titleInput, topicSelect, removeBtn);

  const descInput = document.createElement("input");
  descInput.type = "text";
  descInput.className = "input row-desc";
  descInput.placeholder = "Brief summary";
  descInput.autocomplete = "off";

  const detailsInput = document.createElement("textarea");
  detailsInput.className = "input row-details";
  detailsInput.rows = 2;
  detailsInput.placeholder = "Full details / notes (optional)";

  const linkInput = document.createElement("input");
  linkInput.type = "url";
  linkInput.className = "input row-link";
  linkInput.placeholder = "Link (optional)";
  linkInput.autocomplete = "off";

  row.append(top, descInput, detailsInput, linkInput);
  return row;
}

function updateGateState() {
  const val = gateNameInput.value.trim().toLowerCase();
  const isUnlocked = val === "gemini";

  detailsSection.classList.toggle("hidden", !isUnlocked);
  submitBtn.disabled = !isUnlocked;

  if (val.length > 0 && !isUnlocked) {
    gateHint.textContent = "Invalid name.";
    gateHint.classList.add("error");
  } else {
    gateHint.textContent = "";
    gateHint.classList.remove("error");
  }
}

function openModal() {
  addNewsForm.reset();
  itemDateInput.value = getTodayISO();
  itemSlotInput.value = new Date().getHours() < 14 ? "Morning" : "Evening";
  batchRowsEl.innerHTML = "";
  batchRowsEl.appendChild(createBatchRow());
  updateGateState();
  addModal.classList.remove("hidden");
  gateNameInput.focus();
}

function closeModal() {
  addModal.classList.add("hidden");
}

addNewsBtn.addEventListener("click", openModal);
closeModalBtn.addEventListener("click", closeModal);
cancelModalBtn.addEventListener("click", closeModal);
openGeminiLink.addEventListener("click", () => {
  window.open(GEMINI_URL, "_blank", "noopener,noreferrer");
});

addModal.addEventListener("click", (e) => {
  if (e.target === addModal) closeModal();
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !addModal.classList.contains("hidden")) {
    closeModal();
  }
});

gateNameInput.addEventListener("input", updateGateState);

addRowBtn.addEventListener("click", () => {
  const row = createBatchRow();
  batchRowsEl.appendChild(row);
  row.querySelector(".row-title").focus();
});

navItemEls.forEach((btn) => {
  btn.addEventListener("click", () => {
    activeTopic = btn.dataset.topic;
    navItemEls.forEach((b) => {
      const active = b === btn;
      b.classList.toggle("active", active);
      b.setAttribute("aria-selected", String(active));
    });
    renderFeed();
  });
});

searchInputEl.addEventListener("input", (e) => {
  searchQuery = e.target.value;
  renderFeed();
});

checkinBtnEls.forEach((btn) => {
  btn.addEventListener("click", async () => {
    const slot = btn.dataset.slot;
    const res = await fetch("/api/schedule", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ slot }),
    });
    const data = await res.json();
    if (data.schedule) {
      schedule = data.schedule;
      renderSchedule();
    }
  });
});

addNewsForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (gateNameInput.value.trim().toLowerCase() !== "gemini") {
    updateGateState();
    gateNameInput.focus();
    return;
  }

  const rows = Array.from(batchRowsEl.querySelectorAll(".batch-row"));
  const date = itemDateInput.value || getTodayISO();
  const slot = itemSlotInput.value || "Morning";
  const newEntries = [];

  rows.forEach((row, idx) => {
    const title = row.querySelector(".row-title").value.trim();
    if (!title) return;
    newEntries.push({
      id: `entry-${Date.now()}-${idx}`,
      title,
      topic: row.querySelector(".row-topic").value,
      description: row.querySelector(".row-desc").value.trim(),
      details: row.querySelector(".row-details").value.trim(),
      link: row.querySelector(".row-link").value.trim(),
      date,
      slot,
      createdAt: Date.now() + idx,
    });
  });

  if (newEntries.length === 0) {
    const firstTitle = batchRowsEl.querySelector(".row-title");
    if (firstTitle) firstTitle.focus();
    return;
  }

  try {
    const res = await fetch("/api/entries", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ items: newEntries }),
    });
    const data = await res.json();
    if (!res.ok) {
      gateHint.textContent = data.error || `Save failed (HTTP ${res.status}).`;
      gateHint.classList.add("error");
      return;
    }
    entries = data.entries || entries;
    apiError = "";
    closeModal();
    renderFeed();
  } catch (err) {
    gateHint.textContent = err.message || "Network error while saving.";
    gateHint.classList.add("error");
  }
});

fetchInitialData();
