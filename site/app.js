"use strict";

/**
 * Motion presets aligned with firmware/include/motions.h (kMotionPresets).
 * Peak joint angles derived from keyframe poses: [base, lower Y, pitch, upper Y, head].
 */
const MOTION_PRESETS = [
  {
    id: "neutral",
    label: "Neutral",
    description: "Rest pose — all five joints at 0°. AMOLED faces −Y toward the user.",
    peaks: [0, 0, 0, 0, 0],
  },
  {
    id: "look",
    label: "Look Around",
    description: "Sweeps base yaw and head yaw together — curious scanning toward ±X.",
    peaks: [32, 0, 0, 0, 38],
  },
  {
    id: "lean",
    label: "Curious Lean",
    description: "S-bend lateral oscillation with coordinated head yaw — playful curiosity.",
    peaks: [12, 22, -6, -22, 28],
  },
  {
    id: "bow",
    label: "Bow",
    description: "Neck pitch forward (~26°) with slight lower lateral — polite acknowledgment.",
    peaks: [0, 8, 26, -6, 0],
  },
  {
    id: "dance",
    label: "Wiggle Dance",
    description: "Rapid multi-joint oscillation across base, laterals, pitch, and head.",
    peaks: [10, 22, 10, -22, 24],
  },
  {
    id: "sleepy",
    label: "Sleepy",
    description: "Drooping pitch and lateral — eyes dim as TIM settles into low energy.",
    peaks: [0, 14, -22, -12, -10],
  },
  {
    id: "look_left",
    label: "Look Left",
    description: "Viewer-left glance: base −22°, head −38° (robot +X / viewer right).",
    peaks: [-22, 0, 0, 0, -38],
  },
  {
    id: "look_right",
    label: "Look Right",
    description: "Viewer-right glance: base +22°, head +38°.",
    peaks: [22, 0, 0, 0, 38],
  },
  {
    id: "lean_left",
    label: "Lean Left",
    description: "Lower lateral −24°, upper +18°, head −12° — viewer-left lean hold.",
    peaks: [0, -24, 0, 18, -12],
  },
  {
    id: "lean_right",
    label: "Lean Right",
    description: "Lower lateral +24°, upper −18°, head +12° — viewer-right lean hold.",
    peaks: [0, 24, 0, -18, 12],
  },
];

const GALLERY_ITEMS = [
  {
    src: "./renders/tim_hero_3q.png",
    caption: "Hero 3/4 Studio View",
    alt: "TIM hero three-quarter studio view",
  },
  {
    src: "./renders/tim_xray_cutaway.png",
    caption: "X-Ray Cutaway — 5× MG90S servo stack, opposing pivots, Ø8.5 mm spine conduit",
    alt: "X-ray cutaway showing internal servo stack",
  },
  {
    src: "./renders/tim_exploded.png",
    caption: "Exploded Assembly — all printable parts from Ø120 mm base to head back cover",
    alt: "Exploded view of TIM printable parts",
  },
  {
    src: "./renders/tim_fit_test.png",
    caption: "Zero-Support Fit-Test Plate — MG90S pocket, horn, pivot pin & LilyGO rail calibration",
    alt: "Fit-test calibration plate render",
  },
];

/** Full lightbox carousel: studio renders, face previews, hardware photo. */
const ALL_LIGHTBOX_ITEMS = [
  ...GALLERY_ITEMS,
  {
    src: "./assets/faces/preview_contact_sheet.png",
    caption: "AMOLED face contact sheet — all presets × personas × themes",
    alt: "Contact sheet of TIM AMOLED face variations",
  },
  {
    src: "./assets/faces/preview_closeup.png",
    caption: "AMOLED face close-up detail",
    alt: "Close-up of TIM AMOLED eye rendering",
  },
  {
    src: "./docs-assets/mg90s-servos.jpg",
    caption: "MG90S micro servos with metric ruler — on-hand verification batch",
    alt: "Five MG90S micro servos with metric ruler for scale",
  },
];

function formatPeaks(peak) {
  const labels = ["base", "lower Y", "pitch", "upper Y", "head"];
  return peak
    .map((deg, i) => `${labels[i]} ${deg > 0 ? "+" : ""}${deg}°`)
    .join(", ");
}

function gifPath(persona, theme, presetId) {
  return `./gifs/${persona}_${theme}/${presetId}.gif`;
}

function cacheBustUrl(url) {
  const sep = url.includes("?") ? "&" : "?";
  return `${url}${sep}t=${Date.now()}`;
}

/** @type {{ src: string, caption: string, alt: string }[]} */
let lightboxItems = [];
let lightboxIndex = 0;

const lightbox = document.getElementById("lightbox");
const lightboxImg = document.getElementById("lightbox-img");
const lightboxCaption = document.getElementById("lightbox-caption");

function openLightbox(items, index) {
  if (!lightbox || !items.length) return;
  lightboxItems = items;
  lightboxIndex = ((index % items.length) + items.length) % items.length;
  showLightboxSlide();
  lightbox.showModal();
  document.body.style.overflow = "hidden";
}

function closeLightbox() {
  if (!lightbox?.open) return;
  lightbox.close();
  document.body.style.overflow = "";
}

function showLightboxSlide() {
  const item = lightboxItems[lightboxIndex];
  if (!item || !lightboxImg || !lightboxCaption) return;
  lightboxImg.src = item.src;
  lightboxImg.alt = item.alt || item.caption;
  lightboxCaption.textContent = item.caption;
}

function stepLightbox(delta) {
  if (!lightboxItems.length) return;
  lightboxIndex = (lightboxIndex + delta + lightboxItems.length) % lightboxItems.length;
  showLightboxSlide();
}

function lightboxIndexForSrc(src) {
  const idx = ALL_LIGHTBOX_ITEMS.findIndex((item) => item.src === src);
  return idx >= 0 ? idx : 0;
}

function initLightbox() {
  const staticTriggers = document.querySelectorAll("[data-lightbox-src]");
  staticTriggers.forEach((el) => {
    el.addEventListener("click", () => {
      const src = el.getAttribute("data-lightbox-src");
      openLightbox(ALL_LIGHTBOX_ITEMS, lightboxIndexForSrc(src));
    });
  });

  const galleryMainBtn = document.getElementById("gallery-main-btn");
  if (galleryMainBtn) {
    galleryMainBtn.addEventListener("click", () => {
      const activeThumb = document.querySelector(".gallery-thumb.is-active");
      const src = activeThumb?.getAttribute("data-src") || GALLERY_ITEMS[0].src;
      openLightbox(ALL_LIGHTBOX_ITEMS, lightboxIndexForSrc(src));
    });
  }

  document.querySelectorAll("[data-lightbox-close]").forEach((el) => {
    el.addEventListener("click", closeLightbox);
  });

  document.querySelector("[data-lightbox-prev]")?.addEventListener("click", () => stepLightbox(-1));
  document.querySelector("[data-lightbox-next]")?.addEventListener("click", () => stepLightbox(1));

  lightbox?.addEventListener("cancel", (e) => {
    e.preventDefault();
    closeLightbox();
  });

  lightbox?.addEventListener("click", (e) => {
    if (e.target === lightbox || e.target.classList.contains("lightbox-backdrop")) {
      closeLightbox();
    }
  });

  document.addEventListener("keydown", (e) => {
    if (!lightbox?.open) return;
    if (e.key === "Escape") closeLightbox();
    if (e.key === "ArrowLeft") stepLightbox(-1);
    if (e.key === "ArrowRight") stepLightbox(1);
  });
}

function initGallery() {
  const mainImg = document.getElementById("gallery-main-img");
  const captionEl = document.getElementById("gallery-caption");
  const thumbs = document.querySelectorAll(".gallery-thumb");

  thumbs.forEach((thumb) => {
    thumb.addEventListener("click", () => {
      const src = thumb.getAttribute("data-src");
      const caption = thumb.getAttribute("data-caption");
      const alt = thumb.getAttribute("data-alt");

      thumbs.forEach((t) => {
        t.classList.remove("is-active");
        t.setAttribute("aria-selected", "false");
      });
      thumb.classList.add("is-active");
      thumb.setAttribute("aria-selected", "true");

      if (mainImg && src) {
        mainImg.src = src;
        mainImg.alt = alt || caption || "";
      }
      if (captionEl && caption) {
        captionEl.textContent = caption;
      }
    });
  });
}

function initFaceSimulator() {
  const faceGif = document.getElementById("face-gif");
  const presetGrid = document.getElementById("preset-grid");
  const presetLabel = document.getElementById("preset-label");
  const presetDesc = document.getElementById("preset-desc");
  const presetAngles = document.getElementById("preset-angles");

  let persona = "male";
  let theme = "dark";
  let activePresetId = "neutral";

  function updateFaceGif() {
    if (!faceGif) return;
    const path = gifPath(persona, theme, activePresetId);
    faceGif.src = cacheBustUrl(path);
    faceGif.alt = `AMOLED face animation — ${persona} ${theme} ${activePresetId}`;
  }

  function updatePresetInfo(preset) {
    if (presetLabel) presetLabel.textContent = preset.label;
    if (presetDesc) presetDesc.textContent = preset.description;
    if (presetAngles) {
      presetAngles.innerHTML = `<strong>Peak joints:</strong> ${formatPeaks(preset.peaks)}`;
    }
  }

  function setPreset(presetId) {
    const preset = MOTION_PRESETS.find((p) => p.id === presetId);
    if (!preset) return;
    activePresetId = presetId;
    updatePresetInfo(preset);
    updateFaceGif();
    presetGrid?.querySelectorAll(".preset-btn").forEach((btn) => {
      btn.classList.toggle("is-active", btn.getAttribute("data-preset") === presetId);
    });
  }

  if (presetGrid) {
    MOTION_PRESETS.forEach((preset) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "preset-btn" + (preset.id === activePresetId ? " is-active" : "");
      btn.setAttribute("data-preset", preset.id);
      btn.innerHTML = `${preset.label}<span class="preset-id">${preset.id}</span>`;
      btn.addEventListener("click", () => setPreset(preset.id));
      presetGrid.appendChild(btn);
    });
  }

  document.querySelectorAll("[data-persona]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const value = btn.getAttribute("data-persona");
      if (!value) return;
      persona = value;
      document.querySelectorAll("[data-persona]").forEach((b) => {
        const on = b.getAttribute("data-persona") === persona;
        b.classList.toggle("is-active", on);
        b.setAttribute("aria-pressed", on ? "true" : "false");
      });
      updateFaceGif();
    });
  });

  document.querySelectorAll("[data-theme]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const value = btn.getAttribute("data-theme");
      if (!value) return;
      theme = value;
      document.querySelectorAll("[data-theme]").forEach((b) => {
        const on = b.getAttribute("data-theme") === theme;
        b.classList.toggle("is-active", on);
        b.setAttribute("aria-pressed", on ? "true" : "false");
      });
      updateFaceGif();
    });
  });

  const initial = MOTION_PRESETS.find((p) => p.id === activePresetId);
  if (initial) updatePresetInfo(initial);
}

function initNav() {
  const toggle = document.querySelector(".nav-toggle");
  const mobile = document.getElementById("nav-menu-mobile");
  if (!toggle || !mobile) return;

  toggle.addEventListener("click", () => {
    const open = mobile.hasAttribute("hidden");
    if (open) {
      mobile.removeAttribute("hidden");
      toggle.setAttribute("aria-expanded", "true");
      toggle.setAttribute("aria-label", "Close menu");
    } else {
      mobile.setAttribute("hidden", "");
      toggle.setAttribute("aria-expanded", "false");
      toggle.setAttribute("aria-label", "Open menu");
    }
  });

  mobile.querySelectorAll("a").forEach((link) => {
    link.addEventListener("click", () => {
      mobile.setAttribute("hidden", "");
      toggle.setAttribute("aria-expanded", "false");
      toggle.setAttribute("aria-label", "Open menu");
    });
  });
}

document.addEventListener("DOMContentLoaded", () => {
  initNav();
  initGallery();
  initLightbox();
  initFaceSimulator();
});