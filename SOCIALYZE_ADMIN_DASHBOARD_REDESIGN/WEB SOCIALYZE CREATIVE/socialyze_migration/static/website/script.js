
/* =========================================================
   SOCIALYZE — FRONTEND CONNECTED TO DJANGO API
   Cart is local; orders and consultations are saved in MySQL.
========================================================= */

const CONFIG = {
  instagramUrl: "https://www.instagram.com/USERNAME_KAMU/",
};

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const rupiah = amount =>
  new Intl.NumberFormat("id-ID", {
    style: "currency",
    currency: "IDR",
    maximumFractionDigits: 0
  }).format(amount);

const CART_KEY = "socialyze_cart_v1";

let cart = JSON.parse(localStorage.getItem(CART_KEY) || "[]");

const IS_AUTHENTICATED =
  document.body.dataset.authenticated === "true";


/* =========================================================
   HELPER
========================================================= */

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, char => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;"
  }[char]));
}

function getCookie(name) {
  const match = document.cookie.match(
    new RegExp("(?:^|; )" + name + "=([^;]*)")
  );

  return match ? decodeURIComponent(match[1]) : "";
}

async function postJSON(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": getCookie("csrftoken")
    },
    body: JSON.stringify(payload)
  });

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    const error = new Error(
      data.error || "Permintaan gagal dikirim. Coba lagi."
    );

    error.status = response.status;
    error.loginUrl = data.login_url;

    throw error;
  }

  return data;
}


/* =========================================================
   KERANJANG BELANJA
========================================================= */

function saveCart() {
  localStorage.setItem(CART_KEY, JSON.stringify(cart));
  renderCart();
}

function renderCart() {
  const cartCount = $("#cartCount");
  const cartText = $("#cartText");
  const cartTotal = $("#cartTotal");
  const cartItems = $("#cartItems");
  const summaryItems = $("#summaryItems");
  const summaryTotal = $("#summaryTotal");

  if (cartCount) {
    cartCount.textContent = cart.length;
  }

  if (cartText) {
    cartText.textContent = cart.length
      ? cart.map(item => item.name).join(", ")
      : "Belum ada paket dipilih";
  }

  const total = cart.reduce(
    (sum, item) => sum + Number(item.price || 0),
    0
  );

  if (cartTotal) {
    cartTotal.textContent = rupiah(total);
  }

  if (cartItems) {
    cartItems.innerHTML = cart.length
      ? cart.map((item, i) => `
          <div class="cart-item">
            <span>
              <b>${escapeHtml(item.name)}</b>
              <small>${rupiah(item.price)}</small>
            </span>

            <button
              type="button"
              class="cart-remove"
              data-remove-cart="${i}"
              aria-label="Hapus ${escapeHtml(item.name)}"
            >
              🗑 Hapus
            </button>
          </div>
        `).join("")
      : `
          <p class="cart-empty">
            Keranjang masih kosong. Pilih paket di atas untuk memulai.
          </p>
        `;
  }

  if (summaryItems) {
    summaryItems.innerHTML = cart.length
      ? cart.map(item => `
          <div class="summary-line">
            <span>${escapeHtml(item.name)}</span>
            <span>${rupiah(item.price)}</span>
          </div>
        `).join("")
      : "<p>Belum ada paket.</p>";
  }

  if (summaryTotal) {
    summaryTotal.textContent = rupiah(total);
  }
}

document.addEventListener("click", event => {
  const removeButton = event.target.closest("[data-remove-cart]");

  if (removeButton) {
    cart.splice(Number(removeButton.dataset.removeCart), 1);
    saveCart();
  }
});

$("#clearCart")?.addEventListener("click", () => {
  if (!cart.length) return;

  if (confirm("Hapus semua layanan dari keranjang?")) {
    cart = [];
    saveCart();
  }
});


/* =========================================================
   TAMBAH PAKET KE KERANJANG
========================================================= */

$$(".add-package").forEach(button => {
  button.addEventListener("click", () => {
    cart.push({
      name: button.dataset.package,
      price: Number(button.dataset.price)
    });

    saveCart();

    const oldText = button.innerHTML;

    button.innerHTML = "Ditambahkan ✓";

    setTimeout(() => {
      button.innerHTML = oldText;
    }, 1200);

    $("#cartCount")?.animate?.(
      [
        { transform: "scale(1)" },
        { transform: "scale(1.35)" },
        { transform: "scale(1)" }
      ],
      { duration: 350 }
    );
  });
});


/* =========================================================
   MODAL
========================================================= */

function openModal(id) {
  const modal = document.getElementById(id);

  if (!modal) return;

  modal.classList.add("is-open");
  modal.setAttribute("aria-hidden", "false");

  document.body.classList.add("modal-open");

  const focusable = $("button, input, textarea, a", modal);

  setTimeout(() => {
    focusable?.focus();
  }, 50);
}

function closeModal(id) {
  const modal = document.getElementById(id);

  if (!modal) return;

  modal.classList.remove("is-open");
  modal.setAttribute("aria-hidden", "true");

  if (!$(".modal-backdrop.is-open")) {
    document.body.classList.remove("modal-open");
  }
}

$("#cancelCheckout")?.addEventListener("click", () => {
  closeModal("checkoutModal");
});

$$("[data-close]").forEach(button => {
  button.addEventListener("click", () => {
    closeModal(button.dataset.close);
  });
});

$$(".modal-backdrop").forEach(backdrop => {
  backdrop.addEventListener("click", event => {
    if (event.target === backdrop) {
      closeModal(backdrop.id);
    }
  });
});

document.addEventListener("keydown", event => {
  if (event.key === "Escape") {
    $$(".modal-backdrop.is-open").forEach(modal => {
      closeModal(modal.id);
    });
  }
});


/* =========================================================
   CHECKOUT
   Pengguna wajib login sebelum melakukan checkout.
========================================================= */

$("#openCheckout")?.addEventListener("click", () => {
  if (!cart.length) {
    $("#packages")?.scrollIntoView({
      behavior: "smooth"
    });

    const cartText = $("#cartText");

    if (cartText) {
      cartText.textContent =
        "Pilih paket di atas terlebih dahulu.";
    }

    return;
  }

  if (!IS_AUTHENTICATED) {
    window.location.href =
      "/login/?next=%2F%3Fcheckout%3D1";

    return;
  }

  renderCart();
  openModal("checkoutModal");
});


/* =========================================================
   MEMBUKA CHECKOUT SETELAH LOGIN
   Hanya untuk pengguna yang sudah login.
========================================================= */

const checkoutParams = new URLSearchParams(
  window.location.search
);

if (
  checkoutParams.get("checkout") === "1" &&
  IS_AUTHENTICATED &&
  cart.length > 0
) {
  renderCart();
  openModal("checkoutModal");

  // Bersihkan parameter checkout dari URL.
  window.history.replaceState(
    {},
    document.title,
    window.location.pathname
  );
}


/* =========================================================
   PENGIRIMAN PESANAN KE DJANGO DAN MIDTRANS
========================================================= */

$("#checkoutForm")?.addEventListener("submit", async event => {
  event.preventDefault();

  if (!cart.length) return;

  const form = new FormData(event.currentTarget);
  const payment = form.get("payment");

  if (!payment) {
    alert("Silakan pilih metode pembayaran.");
    return;
  }

  const submitButton =
    event.currentTarget.querySelector('button[type="submit"]');

  if (!submitButton) return;

  const oldText = submitButton.textContent;

  submitButton.disabled = true;
  submitButton.textContent = "Mengirim...";

  try {
    const order = await postJSON("/api/orders/", {
      name: form.get("name"),
      email: form.get("email"),
      phone: form.get("phone"),
      notes: form.get("notes"),
      payment,
      items: cart
    });

    if (!order.redirect_url) {
      throw new Error(
        "Alamat pembayaran Midtrans tidak ditemukan."
      );
    }

    window.location.href = order.redirect_url;

  } catch (error) {
    if (error.status === 401) {
      window.location.href =
        error.loginUrl ||
        "/login/?next=%2F%3Fcheckout%3D1";

      return;
    }

    alert(error.message);

  } finally {
    submitButton.disabled = false;
    submitButton.textContent = oldText;
  }
});


/* =========================================================
   KONSULTASI
========================================================= */

$("#openConsultation")?.addEventListener("click", () => {
  openModal("consultationModal");
});

$("#consultationForm")?.addEventListener("submit", async event => {
  event.preventDefault();

  // Pastikan pengguna sudah berada di langkah terakhir.
  const wizardSteps = [
    ...event.currentTarget.querySelectorAll(".flow-step")
  ];

  if (wizardSteps.length > 0) {
    const activeIndex = wizardSteps.findIndex(
      step => !step.hidden
    );

    if (activeIndex !== wizardSteps.length - 1) {
      return;
    }
  }

  const form = new FormData(event.currentTarget);

  const submitButton =
    event.currentTarget.querySelector('button[type="submit"]');

  if (!submitButton) return;

  const oldText = submitButton.textContent;

  submitButton.disabled = true;
  submitButton.textContent = "Mengirim...";

  try {
    const request = await postJSON("/api/consultations/", {
      name: form.get("name"),
      email: form.get("email"),
      service: form.get("service"),
      budget: form.get("budget"),
      brief: form.get("brief")
    });

    event.currentTarget.reset();

    closeModal("consultationModal");

    const successMessage = $("#successMessage");
    const referenceId = $("#referenceId");

    if (successMessage) {
      successMessage.textContent =
        `Terima kasih, ${request.name}. ` +
        "Permintaan konsultasi berhasil disimpan. " +
        "Tim Socialyze akan menghubungi kamu.";
    }

    if (referenceId) {
      referenceId.textContent = request.id;
    }

    openModal("successModal");

  } catch (error) {
    alert(error.message);

  } finally {
    submitButton.disabled = false;
    submitButton.textContent = oldText;
  }
});


/* =========================================================
   NAVBAR MOBILE
========================================================= */

const menuToggle = $("#menuToggle");

menuToggle?.addEventListener("click", () => {
  const nav = $("#mainNav");

  if (!nav) return;

  const opened = nav.classList.toggle("is-open");

  menuToggle.setAttribute(
    "aria-expanded",
    String(opened)
  );

  menuToggle.textContent = opened ? "×" : "☰";
});

$$(".nav a").forEach(link => {
  link.addEventListener("click", () => {
    $("#mainNav")?.classList.remove("is-open");

    menuToggle?.setAttribute(
      "aria-expanded",
      "false"
    );

    if (menuToggle) {
      menuToggle.textContent = "☰";
    }
  });
});


/* =========================================================
   FILTER PORTFOLIO
========================================================= */

$$(".filter-button").forEach(button => {
  button.addEventListener("click", () => {
    $$(".filter-button").forEach(item => {
      item.classList.toggle("active", item === button);
    });

    const filter = button.dataset.filter;

    $$(".portfolio-item").forEach(item => {
      item.hidden =
        filter !== "all" &&
        item.dataset.category !== filter;
    });
  });
});


/* =========================================================
   MODAL DETAIL PORTFOLIO
========================================================= */

$$(".portfolio-item").forEach(item => {
  item.addEventListener("click", () => {
    const modalTitle = $("#modalTitle");
    const modalDescription = $("#modalDescription");
    const image = $("#modalImage");

    if (modalTitle) {
      modalTitle.textContent = item.dataset.title;
    }

    if (modalDescription) {
      modalDescription.textContent = item.dataset.description;
    }

    const cardImage =
      item.querySelector(".portfolio-image img");

    const imagePath =
      (cardImage && cardImage.getAttribute("src")) ||
      item.dataset.image ||
      "";

    if (image) {
      image.alt =
        item.dataset.title || "Foto portfolio Socialyze";

      image.style.display = imagePath ? "block" : "none";

      image.onerror = () => {
        image.style.display = "none";
      };

      if (imagePath) {
        image.src = imagePath;
      }
    }

    openModal("portfolioModal");
  });
});


/* =========================================================
   ANIMASI REVEAL
========================================================= */

const revealObserver =
  "IntersectionObserver" in window
    ? new IntersectionObserver(entries => {
        entries.forEach(entry => {
          if (entry.isIntersecting) {
            entry.target.classList.add("visible");

            revealObserver.unobserve(entry.target);
          }
        });
      }, {
        threshold: 0.12
      })
    : null;

$$(".reveal").forEach(item => {
  if (revealObserver) {
    revealObserver.observe(item);
  } else {
    item.classList.add("visible");
  }
});


/* =========================================================
   FOOTER DAN INSTAGRAM
========================================================= */

const yearElement = $("#year");

if (yearElement) {
  yearElement.textContent = new Date().getFullYear();
}

const instagramLink = $("#instagramLink");

if (instagramLink) {
  instagramLink.href = CONFIG.instagramUrl;
}

// Footer CTA menggunakan tombol konsultasi yang sudah ada.
const footerConsultation =
  document.getElementById("footerConsultation");

if (footerConsultation) {
  footerConsultation.addEventListener("click", () => {
    document.getElementById("openConsultation")?.click();
  });
}



renderCart();
