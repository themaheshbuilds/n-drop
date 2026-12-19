(() => {
  const prefersReduced =
    window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function ensureCurtain(eyebrowText, titleText) {
    let curtain = document.getElementById("ndCurtain");
    if (!curtain) {
      curtain = document.createElement("div");
      curtain.id = "ndCurtain";
      curtain.className = "nd-curtain";
      curtain.setAttribute("aria-hidden", "true");
      curtain.innerHTML = `
        <div class="nd-curtain-bg"></div>
        <div class="nd-curtain-panel">
          <div class="nd-curtain-accent"></div>
          <div class="nd-curtain-content">
            <div class="nd-curtain-eyebrow"></div>
            <div class="nd-curtain-title"></div>
            <div class="nd-curtain-track"><div class="nd-curtain-fill"></div></div>
          </div>
        </div>
      `;
      document.body.appendChild(curtain);
    }
    const eye = curtain.querySelector(".nd-curtain-eyebrow");
    const title = curtain.querySelector(".nd-curtain-title");
    if (eye && eyebrowText) eye.textContent = eyebrowText;
    if (title && titleText) title.textContent = titleText;
    return curtain;
  }

  function runCurtainOut(href, eyebrowText, titleText, useHistoryBack = false) {
    if (prefersReduced) {
      if (useHistoryBack) {
        window.history.back();
      } else {
        window.location.href = href;
      }
      return;
    }
    const curtain = ensureCurtain(eyebrowText, titleText);
    curtain.classList.remove("is-leaving");
    curtain.classList.add("is-active");
    // Double rAF guarantees initial hidden transform paints before transition.
    requestAnimationFrame(() => {
      requestAnimationFrame(() => {
        curtain.classList.add("is-cover");
      });
    });
    setTimeout(() => {
      if (useHistoryBack) {
        window.history.back();
      } else {
        window.location.href = href;
      }
    }, 600);
  }

  const prefetchedUrls = new Set();
  function prefetchSameOriginLink(link) {
    if (!link) return;
    const rawHref = (link.getAttribute("href") || "").trim();
    if (!rawHref || rawHref.startsWith("#") || rawHref.startsWith("mailto:") || rawHref.startsWith("tel:")) return;
    let targetUrl;
    try {
      targetUrl = new URL(rawHref, window.location.origin);
    } catch {
      return;
    }
    if (targetUrl.origin !== window.location.origin) return;
    if (targetUrl.pathname === window.location.pathname && targetUrl.search === window.location.search) return;
    if (prefetchedUrls.has(targetUrl.href)) return;
    prefetchedUrls.add(targetUrl.href);
    const hint = document.createElement("link");
    hint.rel = "prefetch";
    hint.as = "document";
    hint.href = targetUrl.href;
    document.head.appendChild(hint);
  }

  document.addEventListener(
    "pointerenter",
    (ev) => {
      const target = ev.target instanceof Element ? ev.target : null;
      if (target) prefetchSameOriginLink(target.closest("a[href]"));
    },
    true
  );
  document.addEventListener(
    "touchstart",
    (ev) => {
      const target = ev.target instanceof Element ? ev.target : null;
      if (target) prefetchSameOriginLink(target.closest("a[href]"));
    },
    { passive: true }
  );
  document.addEventListener("focusin", (ev) => {
    const target = ev.target instanceof Element ? ev.target : null;
    if (target) prefetchSameOriginLink(target.closest("a[href]"));
  });

  function getRouteLabel(pathname) {
    if (pathname === "/about") return { eyebrow: "01 / PROFILE", title: "MAHESH" };
    if (pathname === "/add") return { eyebrow: "MANUAL PUBLISHER", title: "ADD ENTRY" };
    if (pathname.startsWith("/entry/")) return { eyebrow: "FULL BRIEFING", title: "STORY" };
    return { eyebrow: "DAILY BRIEFING", title: "N DROP" };
  }

  // Intercept all internal same-origin navigation links for seamless cinema curtain transitions.
  document.addEventListener("click", (ev) => {
    const link = ev.target.closest("a[href]");
    if (!link) return;
    if (ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey || ev.button !== 0) return;
    if (link.target === "_blank" || link.hasAttribute("download")) return;

    const rawHref = (link.getAttribute("href") || "").trim();
    if (!rawHref || rawHref.startsWith("#") || rawHref.startsWith("mailto:") || rawHref.startsWith("tel:")) return;

    let targetUrl;
    try {
      targetUrl = new URL(rawHref, window.location.origin);
    } catch {
      return;
    }
    if (targetUrl.origin !== window.location.origin) return;
    if (targetUrl.pathname === window.location.pathname && targetUrl.search === window.location.search) return;

    const isBackControl = link.classList.contains("detail-back-link") || link.classList.contains("rail-plus-btn");
    let canGoBack = false;
    if (isBackControl && window.history.length > 1 && document.referrer) {
      try {
        canGoBack = new URL(document.referrer).origin === window.location.origin;
      } catch {
        canGoBack = false;
      }
    }

    const meta = getRouteLabel(targetUrl.pathname);
    ev.preventDefault();
    try {
      sessionStorage.setItem("nd_transition", JSON.stringify(meta));
    } catch {
      // Ignore storage errors in private browsing modes.
    }
    runCurtainOut(targetUrl.href, meta.eyebrow, meta.title, canGoBack);
  });

  function consumeTransitionMeta() {
    try {
      const rawPending = sessionStorage.getItem("nd_transition");
      if (rawPending) {
        sessionStorage.removeItem("nd_transition");
        return JSON.parse(rawPending);
      }
    } catch {
      return null;
    }
    return null;
  }

  function revealWithCurtain(eyebrow, title, isAboutPage, holdMs) {
    const loader = document.getElementById("appLoader");
    if (loader) loader.classList.add("is-hidden");

    const curtain = ensureCurtain(eyebrow, title);
    curtain.classList.remove("is-leaving");
    curtain.classList.add("is-active", "is-cover");
    requestAnimationFrame(() => {
      requestAnimationFrame(() => {
        setTimeout(() => {
          curtain.classList.add("is-leaving");
          if (isAboutPage) document.body.classList.add("about-entered");
          setTimeout(() => {
            curtain.classList.remove("is-active", "is-cover", "is-leaving");
          }, 640);
        }, holdMs);
      });
    });
  }

  // Play the smooth upward curtain reveal even when browser restores from bfcache on Back.
  window.addEventListener("pageshow", (ev) => {
    if (!ev.persisted) return;
    const curtain = document.getElementById("ndCurtain");
    const pendingMeta = consumeTransitionMeta();
    const isAboutPage = document.body.classList.contains("about-page");
    const hadCurtain = Boolean(curtain && curtain.classList.contains("is-active"));

    if (!prefersReduced && (pendingMeta || hadCurtain)) {
      const fallbackMeta = getRouteLabel(window.location.pathname);
      revealWithCurtain(
        pendingMeta?.eyebrow || fallbackMeta.eyebrow,
        pendingMeta?.title || fallbackMeta.title,
        isAboutPage,
        pendingMeta ? 120 : 60
      );
      if (isAboutPage) initAboutCards();
      return;
    }

    if (curtain) {
      curtain.classList.remove("is-active", "is-cover", "is-leaving");
    }
    if (isAboutPage) {
      document.body.classList.add("about-entered");
    }
  });

  function loadDetailHeroImage() {
    const heroWrap = document.getElementById("detailHeroImageWrap");
    const heroImg = document.getElementById("detailHeroImage");
    const sourceUrl = heroWrap?.dataset?.sourceUrl;
    if (!heroWrap || !heroImg || !sourceUrl) return;
    fetch(`/api/preview-image?url=${encodeURIComponent(sourceUrl)}`)
      .then((r) => (r.ok ? r.json() : { image: null }))
      .then((data) => {
        if (!data?.image || !/^https?:\/\//i.test(data.image)) return;
        const probe = new Image();
        probe.onload = () => {
          heroImg.src = data.image;
          heroWrap.classList.remove("hidden");
        };
        probe.onerror = () => heroWrap.classList.add("hidden");
        probe.src = data.image;
      })
      .catch(() => {});
  }

  function handleReady() {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    }

    loadDetailHeroImage();

    const pendingMeta = consumeTransitionMeta();
    const isAboutPage = document.body.classList.contains("about-page");
    const shouldRevealCurtain = !prefersReduced && (isAboutPage || Boolean(pendingMeta));

    if (shouldRevealCurtain) {
      const fallbackMeta = getRouteLabel(window.location.pathname);
      revealWithCurtain(
        pendingMeta?.eyebrow || fallbackMeta.eyebrow,
        pendingMeta?.title || fallbackMeta.title,
        isAboutPage,
        pendingMeta ? 120 : 60
      );
      if (isAboutPage) initAboutCards();
    } else if (isAboutPage) {
      document.body.classList.add("about-entered");
      initAboutCards();
    }
  }

  if (document.readyState === "loading") {
    window.addEventListener("DOMContentLoaded", handleReady);
  } else {
    handleReady();
  }

  function initAboutCards() {
    const cards = Array.from(document.querySelectorAll(".about-card"));
    if (!cards.length) return;

    cards.forEach((card, idx) => {
      card.style.setProperty("--stagger-i", String(idx));
      card.setAttribute("role", "button");
      card.setAttribute("tabindex", "0");
      card.setAttribute("aria-haspopup", "dialog");

      // Subtle 3D tilt & pointer spotlight on fine-pointer desktops.
      if (!prefersReduced && window.matchMedia("(pointer: fine)").matches) {
        card.addEventListener("pointermove", (ev) => {
          const rect = card.getBoundingClientRect();
          const x = ev.clientX - rect.left;
          const y = ev.clientY - rect.top;
          const rx = ((y / rect.height) - 0.5) * -4.2;
          const ry = ((x / rect.width) - 0.5) * 4.2;
          card.style.setProperty("--mx", `${x}px`);
          card.style.setProperty("--my", `${y}px`);
          card.style.setProperty("--rx", `${rx.toFixed(2)}deg`);
          card.style.setProperty("--ry", `${ry.toFixed(2)}deg`);
          card.classList.add("is-tilting");
        });
        card.addEventListener("pointerleave", () => {
          card.style.setProperty("--rx", "0deg");
          card.style.setProperty("--ry", "0deg");
          card.classList.remove("is-tilting");
        });
      }

      const openCard = () => openFocusModal(card);
      card.addEventListener("click", openCard);
      card.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          openCard();
        }
      });
    });
  }

  function openFocusModal(card) {
    let modal = document.getElementById("aboutFocusModal");
    if (!modal) {
      modal = document.createElement("div");
      modal.id = "aboutFocusModal";
      modal.className = "about-focus-backdrop";
      modal.setAttribute("role", "dialog");
      modal.setAttribute("aria-modal", "true");
      modal.innerHTML = `
        <div class="about-focus-card">
          <div class="about-focus-head">
            <span class="about-focus-title-wrap">
              <img class="about-focus-icon" alt="" aria-hidden="true" />
              <span class="about-focus-title"></span>
            </span>
            <span class="about-focus-actions">
              <span class="about-focus-num"></span>
              <button type="button" class="about-focus-close" aria-label="Close">×</button>
            </span>
          </div>
          <div class="about-focus-body"></div>
        </div>
      `;
      document.body.appendChild(modal);

      const closeModal = () => {
        modal.classList.remove("is-open");
        document.body.style.overflow = "";
      };
      modal.querySelector(".about-focus-close").addEventListener("click", closeModal);
      modal.addEventListener("click", (ev) => {
        if (ev.target === modal) closeModal();
      });
      document.addEventListener("keydown", (ev) => {
        if (ev.key === "Escape" && modal.classList.contains("is-open")) closeModal();
      });
    }

    const iconSrc = card.querySelector(".about-header-icon")?.getAttribute("src") || "";
    const titleText = card.querySelector(".about-header-left span")?.textContent || "";
    const numText = card.querySelector(".about-card-num")?.textContent || "";
    const contentEl = card.querySelector(".topic-list, .meta-list");

    const modalIcon = modal.querySelector(".about-focus-icon");
    if (iconSrc) {
      modalIcon.setAttribute("src", iconSrc);
      modalIcon.style.display = "block";
    } else {
      modalIcon.style.display = "none";
    }
    modal.querySelector(".about-focus-title").textContent = titleText;
    modal.querySelector(".about-focus-num").textContent = numText;

    const body = modal.querySelector(".about-focus-body");
    body.innerHTML = "";
    if (contentEl) {
      body.appendChild(contentEl.cloneNode(true));
    }

    document.body.style.overflow = "hidden";
    modal.classList.add("is-open");
  }
})();
