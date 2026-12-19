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

  function runCurtainOut(href, eyebrowText, titleText) {
    if (prefersReduced) {
      window.location.href = href;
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
      window.location.href = href;
    }, 520);
  }

  // Intercept About / Back navigation links for seamless cinema curtain transition.
  document.addEventListener("click", (ev) => {
    const link = ev.target.closest("a[href]");
    if (!link) return;
    if (ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey || ev.button !== 0) return;
    if (link.target === "_blank") return;

    const rawHref = link.getAttribute("href") || "";
    const isAboutPage = document.body.classList.contains("about-page");

    if (rawHref === "/about" && !isAboutPage) {
      ev.preventDefault();
      sessionStorage.setItem("nd_transition", "to-about");
      runCurtainOut("/about", "01 / PROFILE", "MAHESH");
    } else if (rawHref === "/" && isAboutPage) {
      ev.preventDefault();
      sessionStorage.setItem("nd_transition", "to-feed");
      runCurtainOut("/", "DAILY BRIEFING", "N DROP");
    }
  });

  // Reveal animation on arrival.
  window.addEventListener("DOMContentLoaded", () => {
    const pending = sessionStorage.getItem("nd_transition");
    if (pending) sessionStorage.removeItem("nd_transition");

    const isAboutPage = document.body.classList.contains("about-page");

    if (isAboutPage && !prefersReduced) {
      // Skip plain loader flash when arriving with the full curtain transition.
      const loader = document.getElementById("appLoader");
      if (loader) loader.classList.add("is-hidden");

      const curtain = ensureCurtain("01 / PROFILE", "MAHESH");
      curtain.classList.add("is-active", "is-cover");
      requestAnimationFrame(() => {
        requestAnimationFrame(() => {
          setTimeout(() => {
            curtain.classList.add("is-leaving");
            document.body.classList.add("about-entered");
            setTimeout(() => {
              curtain.classList.remove("is-active", "is-cover", "is-leaving");
            }, 640);
          }, pending === "to-about" ? 120 : 60);
        });
      });

      initAboutCards();
    } else if (isAboutPage) {
      document.body.classList.add("about-entered");
      initAboutCards();
    }
  });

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
