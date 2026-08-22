/* =====================================================================
   Historique des conversations — Assistant IA Pharmacie
   - Archive des conversations avec l'assistant IA (question, réponse,
     tableau de résultats) avec le même rendu que le chat
   - Recherche, pagination
   - Export CSV / PDF d'une conversation, Supprimer (par conversation)
   - Aucun affichage SQL : le SQL est une donnée technique interne
   ===================================================================== */

"use strict";

/* ---------- Références DOM ---------- */
const currentDateEl  = document.getElementById("current-date");
const logoutBtn      = document.getElementById("logout-btn");

const searchInput  = document.getElementById("table-search");
const searchClear  = document.getElementById("search-clear");
const historyList  = document.getElementById("history-list");

const pageInfo    = document.getElementById("page-info");
const pageCurrent = document.getElementById("page-current");
const prevBtn     = document.getElementById("prev-page");
const nextBtn     = document.getElementById("next-page");

const toastEl  = document.getElementById("action-toast");
const toastMsg = document.getElementById("toast-message");

/* ---------- Modales ---------- */
const confirmModalEl  = document.getElementById("confirm-modal");
const confirmTitleEl  = document.getElementById("confirm-modal-title");
const confirmMessage  = document.getElementById("confirm-message");
const confirmIconEl   = document.getElementById("confirm-icon");
const confirmActionEl = document.getElementById("confirm-action");

/* ---------- État ---------- */
let currentPage = 1;
let currentSearch = "";

/* ---------- Utilitaires ---------- */
function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
}

async function fetchJSON(url, options) {
    const response = await fetch(url, options);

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

// Mois anglais -> numéro (mêmes règles que le chat pour les dates)
const MONTHS_EN = {
    "Jan": "01", "Feb": "02", "Mar": "03", "Apr": "04", "May": "05", "Jun": "06",
    "Jul": "07", "Aug": "08", "Sep": "09", "Oct": "10", "Nov": "11", "Dec": "12"
};

function formatDate(value) {
    const text = String(value).trim();

    let match = text.match(/^[A-Za-z]{3}, (\d{1,2}) ([A-Za-z]{3}) (\d{4})/);
    if (match && MONTHS_EN[match[2]]) {
        return `${match[1].padStart(2, "0")}/${MONTHS_EN[match[2]]}/${match[3]}`;
    }

    match = text.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (match) {
        return `${match[3]}/${match[2]}/${match[1]}`;
    }

    return value;
}

/* ---------- Rendu du tableau : identique à celui du chat ---------- */
function buildResultTable(resultat) {
    if (!resultat || !resultat.colonnes || resultat.colonnes.length < 2) {
        return "";
    }

    let html = "<table><thead><tr>";
    resultat.colonnes.forEach(col => { html += `<th>${escapeHtml(col)}</th>`; });
    html += "</tr></thead><tbody>";

    resultat.lignes.forEach(row => {
        html += "<tr>";
        resultat.colonnes.forEach((col, i) => {
            const value = row[i];
            const display = value === null || value === undefined ? "" : formatDate(value);
            html += `<td>${escapeHtml(String(display))}</td>`;
        });
        html += "</tr>";
    });

    html += "</tbody></table>";
    return html;
}

/* ---------- Rendu d'une réponse : identique à celle du chat ---------- */
function buildAnswer(item) {
    if (item.reponse) {
        // Réponse refusée : affichée en rouge comme dans le chat
        if (item.statut === "rejetee") {
            return `<span class="chat-error">${escapeHtml(item.reponse).replace(/\n/g, "<br>")}</span>`;
        }
        return escapeHtml(item.reponse).replace(/\n/g, "<br>");
    }

    // Conversations enregistrées avant la sauvegarde du texte de réponse
    return `<em class="conv-missing">Réponse non enregistrée pour cette conversation.</em>`;
}

/* ---------- Chargement ---------- */
async function loadHistory() {
    try {
        const params = new URLSearchParams({
            search: currentSearch,
            page: currentPage
        });

        const data = await fetchJSON(`/api/history?${params.toString()}`);

        renderConversations(data.items);
        renderPagination(data);

    } catch (error) {
        console.error("Erreur Historique :", error);
        historyList.innerHTML = `
            <div class="conv-empty">
                <i class="bi bi-exclamation-triangle"></i>
                Impossible de charger les données.
            </div>`;
        showToast("Impossible de charger les données.");
    }
}

function renderConversations(items) {
    if (!items.length) {
        historyList.innerHTML = `
            <div class="conv-empty">
                <i class="bi bi-chat-dots"></i>
                Aucune conversation enregistrée. Posez une question à l'assistant IA.
            </div>`;
        return;
    }

    historyList.innerHTML = items.map((r) => `
        <article class="conv-card">
            <button class="conv-toggle" type="button" aria-expanded="false"
                    aria-controls="conv-detail-${r.id}" title="${escapeHtml(r.question)}">
                <span class="conv-date"><i class="bi bi-calendar3"></i>${escapeHtml(r.date)}</span>
                <span class="conv-time"><i class="bi bi-clock"></i>${escapeHtml(r.heure)}</span>
                <span class="conv-question">${escapeHtml(r.question)}</span>
                <span class="conv-chevron"><i class="bi bi-chevron-down"></i></span>
            </button>
            <div class="conv-collapse" id="conv-detail-${r.id}">
                <div class="conv-collapse-inner">
                    <div class="conv-body">
                        <div class="msg msg-bot">
                            <div class="conv-answer">${buildAnswer(r)}</div>
                            ${buildResultTable(r.resultat)}
                        </div>
                        <div class="conv-actions">
                            <button class="exp-btn exp-csv" data-action="csv" data-id="${r.id}" title="Exporter le tableau de résultats en CSV">
                                <i class="bi bi-filetype-csv"></i> Télécharger le tableau
                            </button>
                            <button class="exp-btn exp-pdf" data-action="pdf" data-id="${r.id}" title="Exporter le tableau de résultats en PDF">
                                <i class="bi bi-filetype-pdf"></i> Télécharger le document
                            </button>
                            <button class="exp-btn exp-delete" data-action="delete" data-id="${r.id}" title="Supprimer">
                                <i class="bi bi-trash"></i> Supprimer
                            </button>
                        </div>
                    </div>
                </div>
            </div>
        </article>
    `).join("");
}

/* ---------- Accordéon ---------- */
function setConversationOpen(toggle, open) {
    const collapse = document.getElementById(toggle.getAttribute("aria-controls"));
    if (!collapse) return;

    collapse.classList.toggle("open", open);
    toggle.setAttribute("aria-expanded", String(open));
}

function toggleConversation(toggle) {
    const alreadyOpen = toggle.getAttribute("aria-expanded") === "true";

    // Comportement accordéon : un seul élément ouvert à la fois
    historyList.querySelectorAll(".conv-toggle").forEach((other) => {
        if (other !== toggle) setConversationOpen(other, false);
    });

    setConversationOpen(toggle, !alreadyOpen);
}

function renderPagination(data) {
    const from = data.total === 0 ? 0 : (data.page - 1) * data.per_page + 1;
    const to = Math.min(data.page * data.per_page, data.total);

    pageInfo.textContent = `${from} – ${to} sur ${data.total} conversation(s)`;
    pageCurrent.textContent = `${data.page} / ${data.pages}`;

    prevBtn.disabled = data.page <= 1;
    nextBtn.disabled = data.page >= data.pages;
}

/* ---------- Modale de confirmation ---------- */
let confirmModal = null;

function askConfirmation(title, message, iconClass, onConfirm) {
    confirmTitleEl.textContent = title;
    confirmMessage.textContent = message;
    confirmIconEl.innerHTML = `<i class="bi ${iconClass}"></i>`;

    if (!confirmModal) {
        confirmModal = new bootstrap.Modal(confirmModalEl);
    }
    confirmModal.show();

    // Une seule confirmation à la fois
    confirmActionEl.onclick = async () => {
        confirmModal.hide();
        await onConfirm();
    };
}

/* ---------- Suppression ---------- */
async function deleteRow(id) {
    try {
        await fetchJSON(`/api/history/${id}`, { method: "DELETE" });
        showToast("Conversation supprimée.");
        loadHistory();
    } catch (error) {
        console.error("Erreur suppression :", error);
        showToast("Impossible de supprimer la conversation. Réessayez.");
    }
}

/* ---------- Exports (téléchargement d'une seule conversation) ---------- */
function exportRow(id, format) {
    window.location.href = `/api/history/${id}/export/${format}`;
}

/* ---------- Délégation d'événements sur la liste ---------- */
historyList.addEventListener("click", (event) => {
    // Clic sur la ligne (ou la flèche) : ouvre / referme l'accordéon
    const toggle = event.target.closest(".conv-toggle");
    if (toggle) {
        toggleConversation(toggle);
        return;
    }

    const btn = event.target.closest("[data-action]");
    if (!btn) return;

    const { action, id } = btn.dataset;

    switch (action) {
        case "csv":
            exportRow(id, "csv");
            break;
        case "pdf":
            exportRow(id, "pdf");
            break;
        case "delete":
            askConfirmation(
                "Supprimer cette conversation ?",
                "Cette action est irréversible. L'échange sera définitivement retiré de l'historique.",
                "bi-trash",
                () => deleteRow(id)
            );
            break;
    }
});

/* ---------- Recherche (debounce) ---------- */
let searchTimer = null;

searchInput.addEventListener("input", () => {
    searchClear.parentElement.classList.toggle("has-text", searchInput.value.length > 0);

    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
        currentSearch = searchInput.value.trim();
        currentPage = 1;
        loadHistory();
    }, 300);
});

searchClear.addEventListener("click", () => {
    searchInput.value = "";
    searchClear.parentElement.classList.remove("has-text");
    currentSearch = "";
    currentPage = 1;
    loadHistory();
});

/* ---------- Pagination ---------- */
prevBtn.addEventListener("click", () => {
    if (currentPage > 1) {
        currentPage -= 1;
        loadHistory();
    }
});

nextBtn.addEventListener("click", () => {
    currentPage += 1;
    loadHistory();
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
    loadHistory();
});
