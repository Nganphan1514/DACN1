/**
 * DACN1 V4.0 — Shared Web UI Kit (Zero alert/confirm/prompt)
 * Primitives: UI.notify, UI.confirmDialog, UI.openDrawer, UI.closeDrawer, UI.confirmAction,
 *             UI.openLightbox, UI.skeletonRows, UI.hasPerm
 */
(function (global) {
  function _ensureContainers() {
    if (!document.getElementById("v4-drawer-root")) {
      const dr = document.createElement("div");
      dr.id = "v4-drawer-root";
      dr.className = "hidden fixed inset-0 z-[9990]";
      document.body.appendChild(dr);
    }
    if (!document.getElementById("v4-lightbox-root")) {
      const lb = document.createElement("div");
      lb.id = "v4-lightbox-root";
      lb.className = "hidden fixed inset-0 z-[9995] bg-black/90 flex flex-col items-center justify-center p-4";
      lb.onclick = () => lb.classList.add("hidden");
      document.body.appendChild(lb);
    }
  }

  function escHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  let dialogQueue = Promise.resolve();

  function showDialog(message, { title, type = "info", confirmLabel } = {}) {
    const open = () => new Promise((resolve) => {
      const dialog = document.createElement("dialog");
      dialog.className = "sa-dialog";
      dialog.dataset.type = type;
      dialog.setAttribute("aria-labelledby", "sa-dialog-title");
      dialog.setAttribute("aria-describedby", "sa-dialog-message");
      dialog.innerHTML = `
        <form method="dialog">
          <span class="sa-dialog-icon" aria-hidden="true"></span>
          <h2 id="sa-dialog-title"></h2>
          <p id="sa-dialog-message"></p>
          <div class="sa-dialog-actions">
            <button class="sa-dialog-cancel" value="cancel" autofocus>Quay lại</button>
            <button class="sa-dialog-confirm" value="confirm">Đóng</button>
          </div>
        </form>
      `;
      dialog.querySelector("h2").textContent = title || ({
        success: "Thành công", error: "Thao tác thất bại", warning: "Cần kiểm tra"
      }[type] || "Thông báo");
      dialog.querySelector("p").textContent = message || "Không có thông tin chi tiết.";
      const cancel = dialog.querySelector(".sa-dialog-cancel");
      const confirm = dialog.querySelector(".sa-dialog-confirm");
      if (confirmLabel) confirm.textContent = confirmLabel;
      else {
        cancel.hidden = true;
        cancel.removeAttribute("autofocus");
        confirm.autofocus = true;
      }
      dialog.addEventListener("close", () => {
        const accepted = dialog.returnValue === "confirm";
        dialog.remove();
        resolve(accepted);
      }, { once: true });
      document.body.appendChild(dialog);
      dialog.showModal();
    });
    const result = dialogQueue.then(open);
    dialogQueue = result.catch(() => {});
    return result;
  }

  const UI = {
    escHtml,

    hasPerm(user, perm) {
      if (!user) return false;
      if (Array.isArray(user.permissions)) return user.permissions.includes(perm);
      return user.vai_tro === "quan_ly" || user.vai_tro === "quan_tri_cong_ty";
    },

    notify(message, type = "info") {
      return showDialog(message, { type });
    },

    confirmDialog(message, { title, confirmLabel = "Xác nhận" } = {}) {
      return showDialog(message, { title, type: "warning", confirmLabel });
    },

    openDrawer({ title = "", subtitle = "", html = "" }) {
      _ensureContainers();
      const root = document.getElementById("v4-drawer-root");
      root.innerHTML = `
        <div class="sa-drawer-scrim" onclick="UI.closeDrawer()"></div>
        <aside class="v4-drawer-panel" aria-label="${escHtml(title || "Bảng thao tác")}">
          <div class="sa-drawer-head">
            <div>
              <h3>${escHtml(title)}</h3>
              ${subtitle ? `<p>${escHtml(subtitle)}</p>` : ""}
            </div>
            <button type="button" onclick="UI.closeDrawer()" aria-label="Đóng" class="ds-btn sa-overlay-close">✕</button>
          </div>
          <div class="sa-drawer-body">${html}</div>
        </aside>
      `;
      root.classList.remove("hidden");
    },

    closeDrawer() {
      const root = document.getElementById("v4-drawer-root");
      if (root) {
        root.classList.add("hidden");
        root.innerHTML = "";
      }
    },

    confirmAction({
      title,
      subtitle = "",
      warning = "",
      chips = [],
      requireReason = false,
      reasonPlaceholder = "Nhập lý do chi tiết...",
      confirmLabel = "Xác nhận",
      danger = false,
      onConfirm,
    }) {
      const chipsHtml = chips.length
        ? `<div class="sa-confirm-chips">${chips
            .map(
              (c) =>
                `<button type="button" class="ds-btn sa-confirm-chip" onclick="document.getElementById('v4-confirm-reason').value = this.dataset.val" data-val="${escHtml(c)}">${escHtml(c)}</button>`
            )
            .join("")}</div>`
        : "";

      const html = `
        <div class="sa-confirm">
          ${warning ? `<div class="sa-confirm-warning"><span aria-hidden="true">⚠</span><span>${escHtml(warning)}</span></div>` : ""}
          ${chipsHtml}
          ${
            requireReason
              ? `<div>
                   <label class="ds-field__label" for="v4-confirm-reason">Lý do / Ghi chú (bắt buộc)</label>
                   <textarea id="v4-confirm-reason" rows="4" placeholder="${escHtml(reasonPlaceholder)}" class="ds-input sa-confirm-reason"></textarea>
                 </div>`
              : ""
          }
          <div class="sa-confirm-actions">
            <button type="button" onclick="UI.closeDrawer()" class="ds-btn">Hủy</button>
            <button type="button" id="v4-confirm-submit" class="ds-btn ${danger ? "ds-btn--danger" : "ds-btn--primary"}">${escHtml(confirmLabel)}</button>
          </div>
        </div>
      `;
      UI.openDrawer({ title, subtitle, html });
      const btn = document.getElementById("v4-confirm-submit");
      btn.onclick = async () => {
        const reasonEl = document.getElementById("v4-confirm-reason");
        const reason = reasonEl ? reasonEl.value.trim() : "";
        if (requireReason && reason.length < 3) {
          UI.notify("Vui lòng nhập lý do chi tiết trước khi xác nhận.", "warning");
          return;
        }
        btn.disabled = true;
        btn.textContent = "Đang xử lý...";
        try {
          await onConfirm(reason);
          UI.closeDrawer();
        } catch (err) {
          UI.notify(err?.message || "Thao tác thất bại.", "error");
          btn.disabled = false;
          btn.textContent = confirmLabel;
        }
      };
    },

    openLightbox(imgUrl, caption = "") {
      _ensureContainers();
      const lb = document.getElementById("v4-lightbox-root");
      lb.innerHTML = `
        <figure class="sa-lightbox">
          <div class="sa-lightbox-head">
            <button type="button" class="ds-btn sa-overlay-close" aria-label="Đóng ảnh bằng chứng">✕</button>
          </div>
          <img src="${escHtml(imgUrl)}" alt="Ảnh bằng chứng" />
          ${caption ? `<figcaption>${escHtml(caption)}</figcaption>` : ""}
        </figure>
      `;
      lb.classList.remove("hidden");
    },

    skeletonRows(count = 3) {
      return Array.from({ length: count })
        .map(() => `<div class="v4-skeleton sa-skeleton-row" aria-hidden="true"></div>`)
        .join("");
    },
  };

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !document.querySelector(".sa-dialog[open]")) {
      UI.closeDrawer();
      const lb = document.getElementById("v4-lightbox-root");
      if (lb) lb.classList.add("hidden");
    }
  });

  global.UI = UI;
})(window);
