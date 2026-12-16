const root = document.documentElement;
const menu = document.querySelector("[data-menu]");
const scrim = document.querySelector("[data-close-menu]");
function setMenu(open) {
  document.body.classList.toggle("menu-open", open);
  document.querySelector(".main-shell")?.toggleAttribute("inert", open);
  menu?.setAttribute("aria-expanded", String(open));
  if (scrim) scrim.hidden = !open;
  if (open) document.querySelector(".sidebar .brand")?.focus();
  else menu?.focus();
}
menu?.addEventListener("click", () =>
  setMenu(!document.body.classList.contains("menu-open")),
);
scrim?.addEventListener("click", () => setMenu(false));
document.addEventListener("keydown", (event) => {
  if (!document.body.classList.contains("menu-open")) return;
  if (event.key === "Escape") setMenu(false);
  if (event.key === "Tab") {
    const focusable = [
      ...document.querySelectorAll(".sidebar a, .sidebar button"),
    ];
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    }
    if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }
});
// Do not leave a scrim over the desktop layout after resizing.
matchMedia("(min-width: 768px)").addEventListener("change", (event) => {
  if (event.matches && document.body.classList.contains("menu-open"))
    setMenu(false);
});
document.querySelectorAll("[data-theme-toggle]").forEach((button) =>
  button.addEventListener("click", () => {
    const current =
      root.dataset.theme ||
      (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    root.dataset.theme = current === "dark" ? "light" : "dark";
    try {
      localStorage.setItem("attendance-theme", root.dataset.theme);
    } catch (_) {}
  }),
);
document.querySelectorAll("[data-submit-form]").forEach((form) => {
  form.addEventListener("submit", () => {
    const button = form.querySelector("button[type=submit]");
    if (!button) return;
    button.dataset.originalText = button.textContent;
    button.disabled = true;
    button.textContent = button.dataset.loadingLabel || "Đang lưu...";
    form.setAttribute("aria-busy", "true");
  });
});
window.addEventListener("pageshow", () => {
  document.querySelectorAll("[data-submit-form]").forEach((form) => {
    form.removeAttribute("aria-busy");
    const button = form.querySelector("button[type=submit]");
    if (button?.dataset.originalText) {
      button.disabled = false;
      button.textContent = button.dataset.originalText;
    }
  });
});
const dialog = document.querySelector("#image-dialog");
const content = document.querySelector("[data-image-content]");
let imageRequest;
let imageBlobUrl;
function cleanupImage() {
  imageRequest?.abort();
  if (imageBlobUrl) {
    URL.revokeObjectURL(imageBlobUrl);
    imageBlobUrl = null;
  }
}
dialog?.addEventListener("close", cleanupImage);
document
  .querySelector("[data-close-dialog]")
  ?.addEventListener("click", () => dialog.close());
document.querySelectorAll("[data-image-url]").forEach((link) =>
  link.addEventListener("click", async (event) => {
    if (!dialog?.showModal) return;
    event.preventDefault();
    cleanupImage();
    imageRequest = new AbortController();
    content.replaceChildren();
    const skeleton = document.createElement("div");
    skeleton.className = "skeleton";
    skeleton.setAttribute("role", "status");
    skeleton.setAttribute("aria-label", "Đang tải ảnh");
    content.append(skeleton);
    dialog.showModal();
    try {
      const response = await fetch(link.dataset.imageUrl, {
        signal: imageRequest.signal,
        cache: "no-store",
      });
      if (!response.ok) {
        const text =
          response.status === 410
            ? "Ảnh đã hết hạn lưu trữ 30 ngày. Metadata nhận diện vẫn được giữ."
            : response.status === 403
              ? "Bạn không có quyền xem ảnh này."
              : response.status === 404
                ? "Bản ghi này không có ảnh."
                : "Ảnh tạm thời không khả dụng. Vui lòng thử lại.";
        content.textContent = text;
        return;
      }
      if (!response.headers.get("Content-Type")?.startsWith("image/"))
        throw new Error("Invalid image response");
      const blob = await response.blob();
      imageBlobUrl = URL.createObjectURL(blob);
      const img = document.createElement("img");
      img.alt = "Ảnh đối chiếu tại thời điểm nhận diện";
      img.addEventListener("error", () => {
        content.textContent = "Ảnh không đọc được. Vui lòng thử mở lại.";
      });
      img.src = imageBlobUrl;
      content.replaceChildren(img);
    } catch (error) {
      if (error.name !== "AbortError")
        content.textContent =
          "Không tải được ảnh. Kiểm tra kết nối và thử mở lại.";
    }
  }),
);

// Public demo credentials only; production templates must omit these controls.
document.querySelectorAll("[data-demo-role]").forEach((button) =>
  button.addEventListener("click", () => {
    document.querySelector("#id_username").value = button.dataset.demoRole;
    document.querySelector("#id_password").value = "demo-attendance";
    document.querySelector("#id_password").focus();
  }),
);
