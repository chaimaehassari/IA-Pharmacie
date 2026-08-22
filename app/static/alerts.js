/* =====================================================================
   Alertes de stock — Assistant IA Pharmacie
   - Liste complète des produits en alerte (stock <= seuil)
   - Recherche, tri, pagination
   - Données 100 % PostgreSQL via l'API Flask
   ===================================================================== */

"use strict";

/* ---------- Références DOM ---------- */
const currentDateEl  = document.getElementById("current-date");
const logoutBtn      = document.getElementById("logout-btn");

const searchInput   = document.getElementById("table-search");
const searchClear   = document.getElementById("search-clear");
const sortSelect    = document.getElementById("sort-select");
const tableBody     = document.getElementById("alerts-body");

const pageInfo      = document.getElementById("page-info");
const pageCurrent   = document.getElementById("page-current");
const prevBtn       = document.getElementById("prev-page");
const nextBtn       = document.getElementById("next-page");

const toastEl       = document.getElementById("action-toast");
const toastMsg      = document.getElementById("toast-message");

/* ---------- État ---------- */
let currentPage = 1;
let currentSearch = "";
let currentSort = "urgence";

// Cible d'une redirection depuis une notification (?t=stock&id=<produit>)
const urlParams = new URLSearchParams(location.search);
const targetId   = urlParams.get("id");
const targetType = urlParams.get("t");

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
async function loadAlerts() {
    try {
        const params = new URLSearchParams({
            search: currentSearch,
            sort: currentSort,
            page: currentPage
        });

        // Redirection depuis une notification : charge une page assez large
        // pour contenir le produit ciblé quelle que soit sa position.
        if (targetId) params.set("per_page", 50);

        const data = await fetchJSON(`/api/alerts?${params.toString()}`);

        renderRows(data.items);
        renderPagination(data);
        highlightTarget("Ce produit n'est plus en alerte de stock.");

    } catch (error) {
        console.error("Erreur Alertes :", error);
        tableBody.innerHTML = `
            <tr>
                <td colspan="5" class="list-empty">
                    <i class="bi bi-exclamation-triangle"></i>
                    Impossible de charger les données.
                </td>
            </tr>`;
        showToast("Impossible de charger les données.");
    }
}

/* Mise en évidence de la ligne ciblée par une notification. */
function highlightTarget(notFoundMessage) {
    if (!targetType || targetType !== "stock") return;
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
                <td colspan="5" class="list-empty">
                    <i class="bi bi-check2-circle"></i>
                    Aucun produit en alerte de stock.
                </td>
            </tr>`;
        return;
    }

    tableBody.innerHTML = items.map((p) => {
        const severity = p.stock === 0 ? "danger" : "warning";
        const label = p.stock === 0 ? "Rupture" : "Alerte";

        return `
            <tr data-id="${p.id}">
                <td class="cell-strong">${escapeHtml(p.nom)}</td>
                <td><span class="pill pill-blue">${escapeHtml(p.categorie)}</span></td>
                <td><span class="cell-num">${p.stock}</span></td>
                <td><span class="pill pill-${severity}">${p.seuil}</span></td>
                <td>${escapeHtml(p.fournisseur)}</td>
            </tr>
        `;
    }).join("");
}

function renderPagination(data) {
    const from = data.total === 0 ? 0 : (data.page - 1) * data.per_page + 1;
    const to = Math.min(data.page * data.per_page, data.total);

    pageInfo.textContent = `${from} – ${to} sur ${data.total} produit(s)`;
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
        loadAlerts();
    }, 300);
});

searchClear.addEventListener("click", () => {
    searchInput.value = "";
    searchClear.parentElement.classList.remove("has-text");
    currentSearch = "";
    currentPage = 1;
    loadAlerts();
});

/* ---------- Tri ---------- */
sortSelect.addEventListener("change", () => {
    currentSort = sortSelect.value;
    currentPage = 1;
    loadAlerts();
});

/* ---------- Pagination ---------- */
prevBtn.addEventListener("click", () => {
    if (currentPage > 1) {
        currentPage -= 1;
        loadAlerts();
    }
});

nextBtn.addEventListener("click", () => {
    currentPage += 1;
    loadAlerts();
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
    loadAlerts();
});