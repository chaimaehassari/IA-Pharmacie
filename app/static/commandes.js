/* =====================================================================
   Commandes — Assistant IA Pharmacie
   - Liste complète des commandes passées aux fournisseurs
   - Recherche, filtre par statut, pagination
   - Données 100 % PostgreSQL via l'API Flask
   ===================================================================== */

"use strict";

/* ---------- Références DOM ---------- */
const currentDateEl  = document.getElementById("current-date");
const logoutBtn      = document.getElementById("logout-btn");

const searchInput   = document.getElementById("table-search");
const searchClear   = document.getElementById("search-clear");
const filterChips   = document.querySelectorAll(".filter-chip");
const tableBody     = document.getElementById("orders-body");

const pageInfo      = document.getElementById("page-info");
const pageCurrent   = document.getElementById("page-current");
const prevBtn       = document.getElementById("prev-page");
const nextBtn       = document.getElementById("next-page");

const toastEl       = document.getElementById("action-toast");
const toastMsg      = document.getElementById("toast-message");

/* ---------- État ---------- */
let currentPage = 1;
let currentSearch = "";
let currentStatut = "";

// Cible d'une redirection depuis une notification (?t=commande&id=<commande>)
const urlParams = new URLSearchParams(location.search);
const targetId   = urlParams.get("id");
const targetType = urlParams.get("t");

/* ---------- Libellés des statuts ---------- */
const STATUT_LABELS = {
    en_attente: "En attente",
    livree: "Livrée",
    annulee: "Annulée"
};

/* ---------- Utilitaires ---------- */
function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
}

async function fetchJSON(url) {
    const response = await fetch(url);

    if (!response.ok) {
        throw new Error(`Erreur serveur (${response.status})`);
    }

    const data = await response.json();

    if (data.error) {
        throw new Error(data.error);
    }

    return data;
}

let bootstrapToast = null;
function showToast(message) {
    toastMsg.textContent = message;
    if (!bootstrapToast) {
        bootstrapToast = new bootstrap.Toast(toastEl, { delay: 3000 });
    }
    bootstrapToast.show();
}

/* ---------- Chargement ---------- */
async function loadOrders() {
    try {
        const params = new URLSearchParams({
            search: currentSearch,
            statut: currentStatut,
            page: currentPage
        });

        // Redirection depuis une notification : charge une page assez large
        // pour contenir la commande ciblée quelle que soit sa position.
        if (targetId) params.set("per_page", 50);

        const data = await fetchJSON(`/api/orders?${params.toString()}`);

        renderRows(data.items);
        renderPagination(data);
        highlightTarget("Cette commande n'existe plus.");

    } catch (error) {
        console.error("Erreur Commandes :", error);
        tableBody.innerHTML = `
            <tr>
                <td colspan="6" class="list-empty">
                    <i class="bi bi-exclamation-triangle"></i>
                    Impossible de charger les données.
                </td>
            </tr>`;
        pageInfo.textContent = "—";
        showToast("Impossible de charger les données.");
    }
}

/* Mise en évidence de la ligne ciblée par une notification. */
function highlightTarget(notFoundMessage) {
    if (!targetType || targetType !== "commande") return;
    if (!targetId || !/^\d+$/.test(targetId)) {
        showToast("Lien de notification invalide.");
        return;
    }

    const row = tableBody.querySelector(`tr[data-id="${targetId}"]`);

    if (row) {
        row.classList.add("row-highlight");
        row.scrollIntoView({ behavior: "smooth", block: "center" });
        setTimeout(() => row.classList.remove("row-highlight"), 3500);
    } else {
        showToast(notFoundMessage);
    }
}

function renderRows(items) {
    if (!items.length) {
        tableBody.innerHTML = `
            <tr>
                <td colspan="6" class="list-empty">
                    <i class="bi bi-inbox"></i>
                    Aucune commande trouvée.
                </td>
            </tr>`;
        return;
    }

    tableBody.innerHTML = items.map((c) => {
        const pill = c.statut === "livree" ? "success"
                   : c.statut === "annulee" ? "danger"
                   : "warning";

        const icon = c.statut === "livree" ? "check-circle"
                   : c.statut === "annulee" ? "x-circle"
                   : "clock-history";

        return `
            <tr data-id="${c.id}">
                <td class="cell-strong">${escapeHtml(c.produit)}</td>
                <td>${escapeHtml(c.fournisseur)}</td>
                <td class="cell-num">${c.quantite}</td>
                <td>${escapeHtml(c.date_commande)}</td>
                <td>${escapeHtml(c.date_livraison_prevue)}</td>
                <td>
                    <span class="pill pill-${pill}">
                        <i class="bi bi-${icon}"></i>
                        ${STATUT_LABELS[c.statut] || escapeHtml(c.statut)}
                    </span>
                </td>
            </tr>
        `;
    }).join("");
}

function renderPagination(data) {
    const from = data.total === 0 ? 0 : (data.page - 1) * data.per_page + 1;
    const to = Math.min(data.page * data.per_page, data.total);

    pageInfo.textContent = `${from} – ${to} sur ${data.total} commande(s)`;
    pageCurrent.textContent = `${data.page} / ${data.pages}`;

    prevBtn.disabled = data.page <= 1;
    nextBtn.disabled = data.page >= data.pages;
}

/* ---------- Recherche (debounce) ---------- */
let searchTimer = null;

searchInput.addEventListener("input", () => {
    searchClear.parentElement.classList.toggle("has-text", searchInput.value.length > 0);

    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
        currentSearch = searchInput.value.trim();
        currentPage = 1;
        loadOrders();
    }, 300);
});

searchClear.addEventListener("click", () => {
    searchInput.value = "";
    searchClear.parentElement.classList.remove("has-text");
    currentSearch = "";
    currentPage = 1;
    loadOrders();
});

/* ---------- Filtre par statut ---------- */
filterChips.forEach((chip) => {
    chip.addEventListener("click", () => {
        if (chip.dataset.statut === currentStatut) return;

        currentStatut = chip.dataset.statut;
        currentPage = 1;

        filterChips.forEach((c) => c.classList.toggle("active", c === chip));

        loadOrders();
    });
});

/* ---------- Pagination ---------- */
prevBtn.addEventListener("click", () => {
    if (currentPage > 1) {
        currentPage -= 1;
        loadOrders();
    }
});

nextBtn.addEventListener("click", () => {
    currentPage += 1;
    loadOrders();
});

/* ---------- Sidebar mobile : contrôleur partagé dans theme.js ---------- */

function displayCurrentDate() {
    const now = new Date();
    const formatted = now.toLocaleDateString("fr-FR", {
        weekday: "long",
        day: "numeric",
        month: "long",
        year: "numeric"
    });
    currentDateEl.textContent = formatted.charAt(0).toUpperCase() + formatted.slice(1);
}

logoutBtn.addEventListener("click", async () => {
    try {
        await fetch("/logout", { method: "POST" });
    } catch (error) {
        // même en cas d'erreur réseau, on redirige vers la page de connexion
    }
    window.location.href = "/login";
});

/* ---------- Initialisation ---------- */
document.addEventListener("DOMContentLoaded", () => {
    displayCurrentDate();
    loadOrders();
});