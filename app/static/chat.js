/* =====================================================================
   Assistant IA — page /chatbot (layout principal de l'application)
   - Chat conversationnel branché sur l'API /chat (NL -> SQL -> PostgreSQL)
   - Même thème, sidebar et topbar que Dashboard / Analytics
   ===================================================================== */

"use strict";

/* =====================================================================
   1. Références DOM
   ===================================================================== */

const currentDateEl = document.getElementById("current-date");
const searchInput   = document.getElementById("search-input");
const logoutBtn     = document.getElementById("logout-btn");

const chatBox        = document.getElementById("chat-box");
const chatInput      = document.getElementById("question");
const chatSendBtn    = document.getElementById("send-btn");
const chatClearBtn   = document.getElementById("chat-clear");
const suggestionsBox = document.getElementById("chat-suggestions");

const toastEl  = document.getElementById("action-toast");
const toastMsg = document.getElementById("toast-message");

/* =====================================================================
   2. Utilitaires
   ===================================================================== */

function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
}

// Mois anglais -> numéro, pour convertir les dates RFC 822 ("Tue, 28 Jul 2026 ...")
const MONTHS_EN = {
    "Jan": "01", "Feb": "02", "Mar": "03", "Apr": "04", "May": "05", "Jun": "06",
    "Jul": "07", "Aug": "08", "Sep": "09", "Oct": "10", "Nov": "11", "Dec": "12"
};

// Convertit toute colonne contenant une date au format français.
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

// Nombre maximal de lignes affichées dans un tableau de réponse
// (au-delà, un compteur « + N autres lignes » est ajouté).
const MAX_TABLE_ROWS = 15;

// Génère un tableau HTML à partir des colonnes renvoyées par PostgreSQL.
function buildTable(results) {
    const columns = Object.keys(results[0]);
    const rows = results.slice(0, MAX_TABLE_ROWS);

    let html = "<table><thead><tr>";
    columns.forEach(col => { html += `<th>${escapeHtml(col)}</th>`; });
    html += "</tr></thead><tbody>";

    rows.forEach(row => {
        html += "<tr>";
        columns.forEach(col => {
            const value = row[col];
            const display = value === null ? "" : formatDate(value);
            html += `<td>${escapeHtml(String(display))}</td>`;
        });
        html += "</tr>";
    });

    html += "</tbody></table>";

    if (results.length > MAX_TABLE_ROWS) {
        html += `<div class="table-more">+ ${results.length - MAX_TABLE_ROWS} autres lignes…</div>`;
    }

    return html;
}

let bootstrapToast = null;
function showToast(message) {
    toastMsg.textContent = message;
    if (!bootstrapToast) {
        bootstrapToast = new bootstrap.Toast(toastEl, { delay: 3000 });
    }
    bootstrapToast.show();
}

/* =====================================================================
   3. Conversation
   ===================================================================== */

const SUGGESTIONS = [
    "Quel est le stock de Doliprane ?",
    "Quels produits sont en rupture ?",
    "Quel est le chiffre d'affaires d'aujourd'hui ?",
    "Quelle quantité dois-je commander pour le mois prochain ?",
    "Prévois le chiffre d'affaires du mois prochain."
];

function addMessage(role, html) {
    const div = document.createElement("div");
    div.className = role === "user" ? "msg msg-user" : "msg msg-bot";
    div.innerHTML = html;
    chatBox.appendChild(div);
    chatBox.scrollTop = chatBox.scrollHeight;
}

function addWelcomeMessage() {
    chatBox.innerHTML = "";
    addMessage("bot", "Bonjour ! Je suis votre assistant IA.<br>" +
        "Posez-moi une question sur votre pharmacie (produits, ventes, stocks, péremption, etc.).");
}

function showTypingIndicator() {
    const div = document.createElement("div");
    div.className = "msg msg-bot msg-typing";
    div.innerHTML = "<span></span><span></span><span></span>";
    div.id = "typing-indicator";
    chatBox.appendChild(div);
    chatBox.scrollTop = chatBox.scrollHeight;
}

async function sendQuestion() {
    const question = chatInput.value.trim();
    if (!question) return;

    addMessage("user", escapeHtml(question));
    chatInput.value = "";
    autoResizeInput();

    chatSendBtn.disabled = true;
    showTypingIndicator();

    try {
        const response = await fetch("/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ question })
        });

        const data = await response.json();

        const typing = document.getElementById("typing-indicator");
        if (typing) typing.remove();

        let reply = "";

        if (data.error) {
            reply = `<span class="chat-error">${escapeHtml(data.error)}</span>`;
        } else {
            reply += escapeHtml(data.answer).replace(/\n/g, "<br>");

            // Tableau de résultats dès qu'il y a des données,
            // même sur une seule colonne (ex. liste de produits).
            if (data.results && data.results.length > 0) {
                reply += buildTable(data.results);
            }
        }

        addMessage("bot", reply);

    } catch (error) {
        console.error("Erreur /chat :", error);

        const typing = document.getElementById("typing-indicator");
        if (typing) typing.remove();

        addMessage("bot", '<span class="chat-error">Erreur : impossible de contacter le serveur.</span>');
    } finally {
        chatSendBtn.disabled = false;
    }
}

chatSendBtn.addEventListener("click", sendQuestion);

chatInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        sendQuestion();
    }
});

function autoResizeInput() {
    chatInput.style.height = "auto";
    chatInput.style.height = Math.min(chatInput.scrollHeight, 120) + "px";
}

chatInput.addEventListener("input", autoResizeInput);

chatClearBtn.addEventListener("click", () => {
    addWelcomeMessage();
    showToast("Conversation effacée.");
});

function renderSuggestions() {
    suggestionsBox.innerHTML = SUGGESTIONS.map(s =>
        `<button class="suggestion-chip" data-question="${escapeHtml(s)}">${escapeHtml(s)}</button>`
    ).join("");

    suggestionsBox.querySelectorAll(".suggestion-chip").forEach(chip => {
        chip.addEventListener("click", () => {
            chatInput.value = chip.dataset.question;
            sendQuestion();
        });
    });
}

/* =====================================================================
   4. Topbar & sidebar
   ===================================================================== */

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

document.addEventListener("keydown", (event) => {
    if (event.ctrlKey && event.key.toLowerCase() === "k") {
        event.preventDefault();
        searchInput.focus();
    }
});

logoutBtn.addEventListener("click", async () => {
    try {
        await fetch("/logout", { method: "POST" });
    } catch (error) {
        // même en cas d'erreur réseau, on redirige vers la page de connexion
    }
    window.location.href = "/login";
});

/* Sidebar mobile : contrôleur partagé dans theme.js */

/* =====================================================================
   5. Initialisation
   ===================================================================== */

document.addEventListener("DOMContentLoaded", () => {
    displayCurrentDate();
    addWelcomeMessage();
    renderSuggestions();
});