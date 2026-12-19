const GEMINI_URL = "https://gemini.google.com/";
const TECH_SUBTOPICS = ["AI Tools", "Newly Released AI Tools", "Other News"];
const previewImageCache = new Map();

function safeExternalUrl(raw) {
  if (!raw || typeof raw !== "string") return "";
  try {
    const parsed = new URL(raw.trim());
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return parsed.href;
    }
  } catch {}
  return "";
}

function createExternalIconSvg() {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("width", "12");
  svg.setAttribute("height", "12");
  svg.setAttribute("viewBox", "-2 -2 48 48");
  svg.setAttribute("fill", "none");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("stroke", "currentColor");
  path.setAttribute("stroke-width", "4");
  path.setAttribute(
    "d",
    "M18.333 25.667 40.333 3.667m-14.666 0h14.666v14.666m-5.5 6.417V40.333H3.667V9.167h15.583"
  );
  svg.appendChild(path);
  return svg;
}

function loadEntryPreviewImage(url, wrapEl, imgEl) {
  const safePageUrl = safeExternalUrl(url);
  if (!safePageUrl || !wrapEl || !imgEl) return Promise.resolve();
  const applyUrl = (imageUrl) =>
    new Promise((resolve) => {
      const safeImg = safeExternalUrl(imageUrl);
      if (!safeImg) {
        resolve();
        return;
      }
      let settled = false;
      const finish = () => {
        if (settled) return;
        settled = true;
        clearTimeout(perImageTimer);
        resolve();
      };
      const perImageTimer = setTimeout(finish, 4000);
      const probe = new Image();
      probe.onload = () => {
        imgEl.src = safeImg;
        wrapEl.classList.remove("hidden");
        finish();
      };
      probe.onerror = () => {
        wrapEl.classList.add("hidden");
        finish();
      };
      probe.src = safeImg;
    });

  if (previewImageCache.has(safePageUrl)) {
    return applyUrl(previewImageCache.get(safePageUrl));
  }
  return fetch(`/api/preview-image?url=${encodeURIComponent(safePageUrl)}`)
    .then((r) => (r.ok ? r.json() : { image: null }))
    .then((data) => {
      const imgUrl = safeExternalUrl(data?.image || "");
      previewImageCache.set(safePageUrl, imgUrl || null);
      return applyUrl(imgUrl);
    })
    .catch(() => {
      previewImageCache.set(safePageUrl, null);
    });
}

const previewObserver =
  typeof IntersectionObserver !== "undefined"
    ? new IntersectionObserver(
        (entriesList, obs) => {
          for (const entry of entriesList) {
            if (!entry.isIntersecting) continue;
            const cardEl = entry.target;
            obs.unobserve(cardEl);
            const wrap = cardEl.querySelector(".entry-thumb-wrap");
            const img = wrap?.querySelector(".entry-thumb");
            const url = wrap?.dataset.sourceUrl;
            loadEntryPreviewImage(url, wrap, img);
          }
        },
        { rootMargin: "160px 0px" }
      )
    : null;

function getTodayISO() {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

let entries = [];
let activeTopic = sessionStorage.getItem("nd_active_topic") || "all";
let activeSubtopic = sessionStorage.getItem("nd_active_subtopic") || "all";
let activeMode = "form";
let extraPastDays = 0;
let searchQuery = "";

const notesFeedEl = document.getElementById("notesFeed");
const searchInputEl = document.getElementById("searchInput");
const navItemEls = document.querySelectorAll(".nav-item");
const techSubbar = document.getElementById("techSubbar");
const subnavItemEls = document.querySelectorAll(".subnav-item");

const addNewsBtn = document.getElementById("addNewsBtn");
const addModal = document.getElementById("addModal");
const closeModalBtn = document.getElementById("closeModalBtn");
const cancelModalBtn = document.getElementById("cancelModalBtn");
const addNewsForm = document.getElementById("addNewsForm");

let gateUnlocked = false;
let verifiedGateKey = "";

const gateNameInput = document.getElementById("gateNameInput");
const unlockGateBtn = document.getElementById("unlockGateBtn");
const gateHint = document.getElementById("gateHint");
const detailsSection = document.getElementById("detailsSection");
const openGeminiLink = document.getElementById("openGeminiLink");
const submitBtn = document.getElementById("submitBtn");

const modeTabEls = document.querySelectorAll(".mode-tab");
const formModePanel = document.getElementById("formModePanel");
const jsonModePanel = document.getElementById("jsonModePanel");
const jsonInputEl = document.getElementById("jsonInput");
const jsonErrorEl = document.getElementById("jsonError");

const itemDateInput = document.getElementById("itemDate");
const batchRowsEl = document.getElementById("batchRows");
const addRowBtn = document.getElementById("addRowBtn");
const appLoader = document.getElementById("appLoader");

const loaderBarFill = document.getElementById("loaderBarFill");
const loaderPercentEl = document.getElementById("loaderPercent");
let loaderProgress = 0;
let loaderTickTimer = 0;

function setLoaderProgress(pct) {
  const next = Math.max(loaderProgress, Math.min(100, pct));
  loaderProgress = next;
  if (loaderBarFill) loaderBarFill.style.width = `${loaderProgress.toFixed(0)}%`;
  if (loaderPercentEl) loaderPercentEl.textContent = `${Math.round(loaderProgress)}%`;
}

function hideLoader() {
  if (loaderTickTimer) {
    clearInterval(loaderTickTimer);
    loaderTickTimer = 0;
  }
  if (!appLoader || appLoader.classList.contains("is-hidden")) return;
  setLoaderProgress(100);
  setTimeout(() => {
    appLoader.classList.add("is-hidden");
  }, 100);
}

if (appLoader) {
  setLoaderProgress(8);
  loaderTickTimer = setInterval(() => {
    if (loaderProgress < 88) {
      setLoaderProgress(loaderProgress + (88 - loaderProgress) * 0.08 + 0.5);
    }
  }, 90);
}

function cacheEntriesSnapshot(list) {
  try {
    sessionStorage.setItem("nd_entries_cache", JSON.stringify(list));
  } catch {}
}

function readBootstrappedEntries() {
  const scriptEl = document.getElementById("initialEntriesData");
  if (scriptEl && scriptEl.textContent) {
    try {
      const parsed = JSON.parse(scriptEl.textContent);
      if (Array.isArray(parsed) && parsed.length > 0) {
        return { items: parsed, source: "ssr" };
      }
    } catch {}
  }
  try {
    const raw = sessionStorage.getItem("nd_entries_cache");
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed) && parsed.length > 0) {
        return { items: parsed, source: "cache" };
      }
    }
  } catch {}
  return { items: [], source: "none" };
}

// Hard safety cap so broken third-party image CDNs can never trap the loader.
const loaderTimeout = setTimeout(hideLoader, 5500);

function waitForInitialImages(promises) {
  if (!Array.isArray(promises) || promises.length === 0) {
    return Promise.resolve();
  }
  if (loaderTickTimer) {
    clearInterval(loaderTickTimer);
    loaderTickTimer = 0;
  }
  setLoaderProgress(15);
  let settled = 0;
  const total = promises.length;
  const tracked = promises.map((p) =>
    Promise.resolve(p).then(() => {
      settled += 1;
      setLoaderProgress(15 + (settled / total) * 85);
    })
  );
  const safetyCap = new Promise((resolve) => setTimeout(resolve, 4500));
  return Promise.race([Promise.all(tracked), safetyCap]);
}

async function fetchInitialData() {
  const boot = readBootstrappedEntries();
  let isDirty = false;
  try {
    isDirty = sessionStorage.getItem("nd_entries_dirty") === "1";
  } catch {}

  if (boot.items.length > 0 && boot.source === "ssr" && !isDirty) {
    entries = boot.items;
    cacheEntriesSnapshot(entries);
    const eagerPromises = [];
    renderFeed(eagerPromises);
    await waitForInitialImages(eagerPromises);
    clearTimeout(loaderTimeout);
    hideLoader();
    return;
  }

  try {
    const url = isDirty ? "/api/entries?fresh=1" : "/api/entries";
    const res = await fetch(url, isDirty ? { cache: "no-store" } : {});
    const data = await res.json();
    if (res.ok) {
      entries = data.entries || [];
      cacheEntriesSnapshot(entries);
      if (isDirty) {
        try {
          sessionStorage.removeItem("nd_entries_dirty");
        } catch {}
      }
    } else if (boot.items.length > 0) {
      entries = boot.items;
    }
  } catch {
    if (boot.items.length > 0) entries = boot.items;
  } finally {
    const eagerPromises = [];
    renderFeed(eagerPromises);
    await waitForInitialImages(eagerPromises);
    clearTimeout(loaderTimeout);
    hideLoader();
  }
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

function buildEntryElement(item, eagerImageCollector = null) {
  const detailUrl = `/entry/${encodeURIComponent(item.id)}`;

  const li = document.createElement("li");
  li.className = "entry-item entry-clickable";

  const main = document.createElement("div");
  main.className = "entry-main";
  main.dataset.ndHref = detailUrl;
  main.addEventListener("click", (e) => {
    if (e.target.closest("a, button")) return;
    const selectedText = window.getSelection ? window.getSelection().toString() : "";
    if (selectedText) return;
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
    if (typeof window.ndNavigate === "function") {
      window.ndNavigate(detailUrl);
    } else {
      window.location.href = detailUrl;
    }
  });

  const top = document.createElement("div");
  top.className = "entry-top";

  const nameEl = document.createElement("a");
  nameEl.className = "entry-name entry-title-link";
  nameEl.href = detailUrl;
  nameEl.textContent = item.title;

  top.append(nameEl);
  main.appendChild(top);

  const safeSourceUrl = safeExternalUrl(item.link);
  if (safeSourceUrl) {
    const thumbWrap = document.createElement("div");
    thumbWrap.className = "entry-thumb-wrap hidden";
    thumbWrap.dataset.sourceUrl = safeSourceUrl;
    const thumbImg = document.createElement("img");
    thumbImg.className = "entry-thumb";
    thumbImg.alt = item.title || "";
    thumbWrap.appendChild(thumbImg);
    main.appendChild(thumbWrap);
    if (Array.isArray(eagerImageCollector)) {
      eagerImageCollector.push(loadEntryPreviewImage(safeSourceUrl, thumbWrap, thumbImg));
    } else if (previewObserver) {
      previewObserver.observe(li);
    } else {
      loadEntryPreviewImage(safeSourceUrl, thumbWrap, thumbImg);
    }
  }

  if (item.description) {
    const descEl = document.createElement("p");
    descEl.className = "entry-desc";
    descEl.textContent = item.description;
    main.appendChild(descEl);
  }

  const metaActions = document.createElement("div");
  metaActions.className = "entry-footer-row";

  const readMore = document.createElement("a");
  readMore.className = "entry-read-cue";
  readMore.href = detailUrl;
  readMore.textContent = "READ STORY →";
  metaActions.appendChild(readMore);

  if (safeSourceUrl) {
    const linkEl = document.createElement("a");
    linkEl.className = "entry-link";
    linkEl.href = safeSourceUrl;
    linkEl.target = "_blank";
    linkEl.rel = "noopener noreferrer";
    const linkText = document.createElement("span");
    linkText.textContent = "SOURCE";
    linkEl.appendChild(linkText);
    linkEl.appendChild(createExternalIconSvg());
    metaActions.appendChild(linkEl);
  }

  if (Number(item.priority ?? 50) >= 85) {
    const priorityBadge = document.createElement("span");
    priorityBadge.className = "priority-badge";
    priorityBadge.textContent = "TOP";
    metaActions.prepend(priorityBadge);
  }

  if (item.date) {
    const dateEl = document.createElement("span");
    dateEl.className = "entry-date-stamp";
    const parsed = new Date(`${item.date}T00:00:00`);
    dateEl.textContent = Number.isNaN(parsed.getTime())
      ? item.date
      : parsed.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" }).toUpperCase();
    metaActions.appendChild(dateEl);
  }

  main.appendChild(metaActions);

  li.appendChild(main);

  if (isOlderThan3Months(item.date)) {
    const delBtn = document.createElement("button");
    delBtn.className = "delete-btn";
    delBtn.type = "button";
    delBtn.title = "Remove";
    delBtn.setAttribute("aria-label", `Remove ${item.title}`);
    delBtn.textContent = "×";
    delBtn.addEventListener("click", async () => {
      const gateKey =
        verifiedGateKey || window.prompt("Enter publisher access key to remove this archive item:");
      if (!gateKey || !gateKey.trim()) return;
      const res = await fetch(`/api/entries/${encodeURIComponent(item.id)}`, {
        method: "DELETE",
        headers: { "X-Ndrop-Gate": gateKey.trim() },
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        window.alert(data.error || "Unauthorized.");
        return;
      }
      verifiedGateKey = gateKey.trim();
      if (data.entries) {
        entries = data.entries;
        cacheEntriesSnapshot(entries);
        try {
          sessionStorage.setItem("nd_entries_dirty", "1");
        } catch {}
        renderFeed();
      }
    });
    li.appendChild(delBtn);
  }

  return li;
}

function renderFeed(eagerImageCollector = null) {
  const q = searchQuery.trim().toLowerCase();
  const filtered = entries
    .filter((entry) => {
      if (activeTopic !== "all" && activeTopic !== "top" && entry.topic !== activeTopic) return false;
      if (activeTopic === "Technology" && activeSubtopic !== "all") {
        const sub = entry.subtopic || "Other News";
        if (sub !== activeSubtopic) return false;
      }
      if (!q) return true;
      return (
        entry.title.toLowerCase().includes(q) ||
        entry.topic.toLowerCase().includes(q) ||
        (entry.subtopic && entry.subtopic.toLowerCase().includes(q)) ||
        (entry.description && entry.description.toLowerCase().includes(q)) ||
        (entry.details && entry.details.toLowerCase().includes(q))
      );
    })
    .sort((a, b) => {
      if (a.date !== b.date) return b.date.localeCompare(a.date);
      const priDiff = (Number(b.priority ?? 50) || 50) - (Number(a.priority ?? 50) || 50);
      if (priDiff !== 0) return priDiff;
      return (b.createdAt || 0) - (a.createdAt || 0);
    });

  const displayEntries = (() => {
    if (activeTopic === "top") {
      const seenDates = new Set();
      return filtered.filter((entry) => {
        if (seenDates.has(entry.date)) return false;
        seenDates.add(entry.date);
        return true;
      });
    }
    if (activeTopic === "all" && !q) {
      return filtered.filter((entry) => Number(entry.priority ?? 50) >= 85);
    }
    return filtered;
  })();

  if (displayEntries.length === 0) {
    notesFeedEl.innerHTML =
      activeTopic === "all" && !q && entries.length > 0
        ? `<div class="empty-state">No TOP-tagged entries yet. Open a topic tab to browse all stories.</div>`
        : `<div class="empty-state">No entries yet.</div>`;
    return;
  }

  const isHomeTopGrouped = activeTopic === "all" && !q;
  const byDay = new Map();
  for (const entry of displayEntries) {
    if (!byDay.has(entry.date)) {
      const dayBuckets = new Map();
      if (isHomeTopGrouped) {
        dayBuckets.set("Technology", []);
        dayBuckets.set("Movies", []);
        dayBuckets.set("Other", []);
      }
      byDay.set(entry.date, dayBuckets);
    }
    const byTopic = byDay.get(entry.date);
    let groupKey;
    if (activeTopic === "top") {
      groupKey = `TOP · ${entry.topic}`;
    } else if (isHomeTopGrouped) {
      groupKey = entry.topic === "Technology" || entry.topic === "Movies" ? entry.topic : "Other";
    } else {
      groupKey = entry.topic;
    }
    if (!byTopic.has(groupKey)) byTopic.set(groupKey, []);
    byTopic.get(groupKey).push(entry);
  }

  notesFeedEl.innerHTML = "";
  const today = getTodayISO();
  const allDates = Array.from(byDay.keys());
  let datesToShow = allDates;
  let remainingPastDays = 0;

  if (!q) {
    const futureOrToday = allDates.filter((d) => d >= today);
    const pastDates = allDates.filter((d) => d < today);
    const visiblePast = pastDates.slice(0, extraPastDays);
    datesToShow = [...futureOrToday, ...visiblePast];
    remainingPastDays = Math.max(0, pastDates.length - visiblePast.length);

    if (datesToShow.length === 0 && remainingPastDays > 0) {
      const emptyToday = document.createElement("div");
      emptyToday.className = "empty-state";
      emptyToday.textContent = "No entries for today yet.";
      notesFeedEl.appendChild(emptyToday);
    }
  }

  for (const date of datesToShow) {
    const topicMap = byDay.get(date);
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
    if ((activeTopic === "all" && !q) || activeTopic === "top") {
      dayCount.textContent = `${totalForDay} ${totalForDay === 1 ? "TOP STORY OF THE DAY" : "TOP STORIES OF THE DAY"}`;
    } else {
      dayCount.textContent = `${totalForDay} ${totalForDay === 1 ? "STORY" : "STORIES"}`;
    }

    dayHeader.append(dayTitle, dayCount);
    daySection.appendChild(dayHeader);

    const topicGrid = document.createElement("div");
    topicGrid.className = "topic-grid";

    for (const [topic, items] of topicMap.entries()) {
      if (items.length === 0) continue;
      const topicBlock = document.createElement("div");
      topicBlock.className = "topic-block";

      const topicHeader = document.createElement("div");
      topicHeader.className = "topic-header";
      topicHeader.textContent = topic;
      topicBlock.appendChild(topicHeader);

      const listEl = document.createElement("ul");
      listEl.className = "topic-list";

      if (topic === "Technology") {
        const subGroups = new Map();
        TECH_SUBTOPICS.forEach((s) => subGroups.set(s, []));
        for (const item of items) {
          const sub = TECH_SUBTOPICS.includes(item.subtopic) ? item.subtopic : "Other News";
          subGroups.get(sub).push(item);
        }
        for (const [subName, subItems] of subGroups.entries()) {
          if (subItems.length === 0) continue;
          const subHeader = document.createElement("li");
          subHeader.className = "subtopic-header";
          subHeader.textContent = subName;
          listEl.appendChild(subHeader);
          for (const item of subItems) {
            listEl.appendChild(buildEntryElement(item, eagerImageCollector));
          }
        }
      } else {
        for (const item of items) {
          listEl.appendChild(buildEntryElement(item, eagerImageCollector));
        }
      }

      topicBlock.appendChild(listEl);
      topicGrid.appendChild(topicBlock);
    }

    daySection.appendChild(topicGrid);
    notesFeedEl.appendChild(daySection);
  }

  if (remainingPastDays > 0) {
    const nextBatch = Math.min(2, remainingPastDays);
    const wrap = document.createElement("div");
    wrap.className = "show-more-wrap";

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "show-more-btn";
    btn.textContent = `SHOW MORE (+${nextBatch} ${nextBatch === 1 ? "DAY" : "DAYS"})`;
    btn.addEventListener("click", () => {
      extraPastDays += 2;
      renderFeed();
    });

    wrap.appendChild(btn);
    notesFeedEl.appendChild(wrap);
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
  ["World", "Technology", "Business", "Movies", "General"].forEach((t) => {
    const opt = document.createElement("option");
    opt.value = t;
    opt.textContent = t;
    topicSelect.appendChild(opt);
  });

  const subtopicSelect = document.createElement("select");
  subtopicSelect.className = "input row-subtopic hidden";
  TECH_SUBTOPICS.forEach((s) => {
    const opt = document.createElement("option");
    opt.value = s;
    opt.textContent = s;
    subtopicSelect.appendChild(opt);
  });

  topicSelect.addEventListener("change", () => {
    subtopicSelect.classList.toggle("hidden", topicSelect.value !== "Technology");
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

  row.append(top, subtopicSelect, descInput, detailsInput, linkInput);
  return row;
}

function setMode(mode) {
  activeMode = mode === "json" ? "json" : "form";
  modeTabEls.forEach((tab) => {
    const isActive = tab.dataset.mode === activeMode;
    tab.classList.toggle("active", isActive);
    tab.setAttribute("aria-selected", String(isActive));
  });
  formModePanel.classList.toggle("hidden", activeMode !== "form");
  jsonModePanel.classList.toggle("hidden", activeMode !== "json");
  jsonErrorEl.classList.add("hidden");
  jsonErrorEl.textContent = "";
}

function normalizeJsonEntries(rawText) {
  let parsed;
  try {
    parsed = JSON.parse(rawText);
  } catch (err) {
    throw new Error(`Invalid JSON: ${err.message}`);
  }

  let list;
  if (Array.isArray(parsed)) {
    list = parsed;
  } else if (parsed && typeof parsed === "object" && Array.isArray(parsed.items)) {
    list = parsed.items;
  } else if (parsed && typeof parsed === "object") {
    list = [parsed];
  } else {
    throw new Error("JSON must be an object or an array of objects.");
  }

  const today = getTodayISO();
  const now = Date.now();
  const result = [];

  list.forEach((item, idx) => {
    if (!item || typeof item !== "object") return;
    const title = String(item.title || item.name || item.headline || "").trim();
    if (!title) return;

    result.push({
      id: item.id ? String(item.id) : `entry-${now}-${idx}`,
      title,
      topic: String(item.topic || item.category || "General").trim(),
      subtopic: String(item.subtopic || item.sub_topic || item.subcategory || "").trim(),
      description: String(item.description || item.summary || "").trim(),
      details: String(item.details || item.notes || "").trim(),
      link: String(item.link || item.url || "").trim(),
      date: String(item.date || today).trim() || today,
      slot: "Daily",
      createdAt: Number(item.createdAt || item.created_at || now + idx),
    });
  });

  if (result.length === 0) {
    throw new Error('Each JSON item needs a "title" (or "name") field.');
  }
  return result;
}

function applyGateUI(unlocked, message = "", isError = false) {
  gateUnlocked = Boolean(unlocked);
  if (!gateUnlocked) {
    verifiedGateKey = "";
  }
  if (detailsSection) detailsSection.classList.toggle("hidden", !gateUnlocked);
  if (submitBtn) submitBtn.disabled = !gateUnlocked;
  if (gateHint) {
    gateHint.textContent = message;
    gateHint.classList.toggle("error", Boolean(isError));
  }
}

function updateGateState() {
  const val = gateNameInput ? gateNameInput.value.trim() : "";
  if (!val) {
    applyGateUI(false, "", false);
    return;
  }
  if (!gateUnlocked || val !== verifiedGateKey) {
    applyGateUI(false, "Press Enter or click Unlock to verify.", false);
  }
}

async function verifyGateKey() {
  if (!gateNameInput) return false;
  const candidate = gateNameInput.value.trim();
  if (!candidate) {
    applyGateUI(false, "Enter the access key first.", true);
    gateNameInput.focus();
    return false;
  }
  if (unlockGateBtn) unlockGateBtn.disabled = true;
  try {
    const res = await fetch("/api/gate/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ key: candidate }),
    });
    const data = await res.json().catch(() => ({}));
    if (res.ok && data.ok) {
      verifiedGateKey = candidate;
      applyGateUI(true, "Unlocked.", false);
      return true;
    }
    applyGateUI(false, data.error || "Invalid access key.", true);
    return false;
  } catch {
    applyGateUI(false, "Verification failed. Check connection.", true);
    return false;
  } finally {
    if (unlockGateBtn) unlockGateBtn.disabled = false;
  }
}

function openModal() {
  addNewsForm.reset();
  itemDateInput.value = getTodayISO();
  batchRowsEl.innerHTML = "";
  batchRowsEl.appendChild(createBatchRow());
  setMode("form");
  applyGateUI(false, "", false);
  addModal.classList.remove("hidden");
  gateNameInput.focus();
}

function closeModal() {
  addModal.classList.add("hidden");
}

if (addNewsBtn) addNewsBtn.addEventListener("click", openModal);
if (closeModalBtn) closeModalBtn.addEventListener("click", closeModal);
if (cancelModalBtn) cancelModalBtn.addEventListener("click", closeModal);
if (openGeminiLink) {
  openGeminiLink.addEventListener("click", () => {
    window.open(GEMINI_URL, "_blank", "noopener,noreferrer");
  });
}

if (addModal) {
  addModal.addEventListener("click", (e) => {
    if (e.target === addModal) closeModal();
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !addModal.classList.contains("hidden")) {
      closeModal();
    }
  });
}

if (gateNameInput) {
  gateNameInput.addEventListener("input", updateGateState);
  gateNameInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !gateUnlocked) {
      e.preventDefault();
      verifyGateKey();
    }
  });
}
if (unlockGateBtn) {
  unlockGateBtn.addEventListener("click", verifyGateKey);
}

modeTabEls.forEach((tab) => {
  tab.addEventListener("click", () => {
    setMode(tab.dataset.mode);
    if (tab.dataset.mode === "json" && jsonInputEl) {
      jsonInputEl.focus();
    }
  });
});

if (addRowBtn) {
  addRowBtn.addEventListener("click", () => {
    const row = createBatchRow();
    batchRowsEl.appendChild(row);
    row.querySelector(".row-title").focus();
  });
}

navItemEls.forEach((btn) => {
  const isInitialActive = btn.dataset.topic === activeTopic;
  btn.classList.toggle("active", isInitialActive);
  btn.setAttribute("aria-selected", String(isInitialActive));
  btn.addEventListener("click", () => {
    activeTopic = btn.dataset.topic;
    activeSubtopic = "all";
    extraPastDays = 0;
    try {
      sessionStorage.setItem("nd_active_topic", activeTopic);
      sessionStorage.setItem("nd_active_subtopic", activeSubtopic);
    } catch {}
    navItemEls.forEach((b) => {
      const active = b === btn;
      b.classList.toggle("active", active);
      b.setAttribute("aria-selected", String(active));
    });
    if (techSubbar) techSubbar.classList.toggle("hidden", activeTopic !== "Technology");
    subnavItemEls.forEach((s) => {
      const isAll = s.dataset.subtopic === "all";
      s.classList.toggle("active", isAll);
      s.setAttribute("aria-selected", String(isAll));
    });
    renderFeed();
  });
});

if (techSubbar) techSubbar.classList.toggle("hidden", activeTopic !== "Technology");

subnavItemEls.forEach((btn) => {
  const isInitialSub = btn.dataset.subtopic === activeSubtopic;
  btn.classList.toggle("active", isInitialSub);
  btn.setAttribute("aria-selected", String(isInitialSub));
  btn.addEventListener("click", () => {
    activeSubtopic = btn.dataset.subtopic;
    extraPastDays = 0;
    try {
      sessionStorage.setItem("nd_active_subtopic", activeSubtopic);
    } catch {}
    subnavItemEls.forEach((b) => {
      const active = b === btn;
      b.classList.toggle("active", active);
      b.setAttribute("aria-selected", String(active));
    });
    renderFeed();
  });
});

if (searchInputEl) {
  searchInputEl.addEventListener("input", (e) => {
    searchQuery = e.target.value;
    renderFeed();
  });
}

if (addNewsForm) {
  if (!addModal) {
    if (itemDateInput) itemDateInput.value = getTodayISO();
    if (batchRowsEl && batchRowsEl.children.length === 0) {
      batchRowsEl.appendChild(createBatchRow());
    }
    setMode("form");
    updateGateState();
  }

  addNewsForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!gateUnlocked || !verifiedGateKey) {
      const ok = await verifyGateKey();
      if (!ok) {
        gateNameInput.focus();
        return;
      }
    }

    const addSuccessMsg = document.getElementById("addSuccessMsg");
    if (addSuccessMsg) addSuccessMsg.classList.add("hidden");

    let newEntries = [];

    if (activeMode === "json") {
      const raw = jsonInputEl.value.trim();
      if (!raw) {
        jsonErrorEl.textContent = "Paste JSON before adding.";
        jsonErrorEl.classList.remove("hidden");
        jsonInputEl.focus();
        return;
      }
      try {
        newEntries = normalizeJsonEntries(raw);
        jsonErrorEl.classList.add("hidden");
      } catch (err) {
        jsonErrorEl.textContent = err.message;
        jsonErrorEl.classList.remove("hidden");
        jsonInputEl.focus();
        return;
      }
    } else {
      const rows = Array.from(batchRowsEl.querySelectorAll(".batch-row"));
      const date = itemDateInput.value || getTodayISO();

      rows.forEach((row, idx) => {
        const title = row.querySelector(".row-title").value.trim();
        if (!title) return;
        const topic = row.querySelector(".row-topic").value;
        const subtopic = topic === "Technology" ? row.querySelector(".row-subtopic").value : "";
        newEntries.push({
          id: `entry-${Date.now()}-${idx}`,
          title,
          topic,
          subtopic,
          description: row.querySelector(".row-desc").value.trim(),
          details: row.querySelector(".row-details").value.trim(),
          link: row.querySelector(".row-link").value.trim(),
          date,
          slot: "Daily",
          createdAt: Date.now() + idx,
        });
      });

      if (newEntries.length === 0) {
        const firstTitle = batchRowsEl.querySelector(".row-title");
        if (firstTitle) firstTitle.focus();
        return;
      }
    }

    const res = await fetch("/api/entries", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Ndrop-Gate": verifiedGateKey,
      },
      body: JSON.stringify({ items: newEntries.slice(0, 25) }),
    });
    const data = await res.json().catch(() => ({}));
    if (res.status === 401) {
      applyGateUI(false, "Session expired or unauthorized. Re-verify key.", true);
      return;
    }
    if (!res.ok) {
      const msg = data.error || `Save failed (HTTP ${res.status}).`;
      if (activeMode === "json") {
        jsonErrorEl.textContent = msg;
        jsonErrorEl.classList.remove("hidden");
      } else {
        gateHint.textContent = msg;
        gateHint.classList.add("error");
      }
      return;
    }
    entries = data.entries || entries;
    cacheEntriesSnapshot(entries);
    if (addModal) {
      closeModal();
      renderFeed();
    } else {
      try {
        sessionStorage.setItem("nd_entries_dirty", "1");
      } catch {}
      if (activeMode === "json") {
        jsonInputEl.value = "";
      } else if (batchRowsEl) {
        batchRowsEl.innerHTML = "";
        batchRowsEl.appendChild(createBatchRow());
      }
      if (addSuccessMsg) {
        addSuccessMsg.textContent = `Added ${newEntries.length} ${newEntries.length === 1 ? "entry" : "entries"} successfully.`;
        addSuccessMsg.classList.remove("hidden");
      }
    }
  });
}

if (notesFeedEl) {
  window.ndReadyPromise = fetchInitialData();
}
