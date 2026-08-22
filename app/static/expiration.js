/* =====================================================================
   Péremption — Assistant IA Pharmacie
   - Liste complète des produits expirant dans les 90 prochains jours
   - Recherche + tri (par date, nom, jours restants)
   - Données 100 % PostgreSQL via l'API Flask
   ===================================================================== */

"use strict";

/* ---------- Références DOM ---------- */
const currentDateEl  = document.getElementById("current-date");
const logoutBtn      = document.getElementById("logout-btn");

const searchInput   = document.getElementById("table-search");
const searchClear   = document.getElementById("search-clear");
const sortSelect    = document.getElementById("sort-select");
const tableBody     = document.getElementById("expiring-body");
const countInfo     = document.getElementById("count-info");

const toastEl       = document.getElementById("action-toast");
const toastMsg      = document.getElementById("toast-message");

/* ---------- État ---------- */
let currentSearch = "";
let currentSort = "date";

// Cible d'une redirection depuis une notification (?t=peremption&id=<produit>)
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
async function loadExpiring() {
    try {
        const params = new URLSearchParams({
            search: currentSearch,
            sort: currentSort
        });

        const items = await fetchJSON(`/api/expiring?${params.toString()}`);

        renderRows(items);
        highlightTarget("Ce produit n'est plus proche de la péremption.");

        const n = items.length;
        countInfo.textContent = `${n} produit(s) expirant dans les 90 prochains jours`;

    } catch (error) {
        console.error("Erreur Péremption :", error);
        tableBody.innerHTML = `
            <tr>
                <td colspan="4" class="list-empty">
                    <i class="bi bi-exclamation-triangle"></i>
                    Impossible de charger les données.
                </td>
            </tr>`;
        countInfo.textContent = "—";
        showToast("Impossible de charger les données.");
    }
}

function renderRows(items) {
    if (!items.length) {
        tableBody.innerHTML = `
            <tr>
                <td colspan="4" class="list-empty">
                    <i class="bi bi-check2-circle"></i>
                    Aucun produit proche de la péremption.
                </td>
            </tr>`;
        return;
    }

    tableBody.innerHTML = items.map((p) => {
        const days = p.jours_restants;
        const level = days <= 10 ? "danger" : days <= 20 ? "warning" : "success";
        const label = `${days} jour${days > 1 ? "s" : ""}`;

        return `
            <tr data-id="${p.id}">
                <td class="cell-strong">${escapeHtml(p.nom)}</td>
                <td><span class="pill pill-blue">${escapeHtml(p.categorie)}</span></td>
                <td>${escapeHtml(p.date_peremption)}</td>
                <td><span class="pill pill-${level}">${label}</span></td>
            </tr>
        `;
    }).join("");
}

/* Mise en évidence de la ligne ciblée par une notification. */
function highlightTarget(notFoundMessage) {
    if (!targetType || targetType !== "peremption") return;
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

/* ---------- Recherche (debounce) ---------- */
let searchTimer = null;

searchInput.addEventListener("input", () => {
    searchClear.parentElement.classList.toggle("has-text", searchInput.value.length > 0);

    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
        currentSearch = searchInput.value.trim();
        loadExpiring();
    }, 300);
});

searchClear.addEventListener("click", () => {
    searchInput.value = "";
    searchClear.parentElement.classList.remove("has-text");
    currentSearch = "";
    loadExpiring();
});

/* ---------- Tri ---------- */
sortSelect.addEventListener("change", () => {
    currentSort = sortSelect.value;
    loadExpiring();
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
    loadExpiring();
});