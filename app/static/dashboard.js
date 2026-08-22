/* =====================================================================
   Dashboard Premium — Assistant IA Pharmacie
   - Navigation SPA (seule la "zone principale" change, sidebar/topbar fixes)
   - Statistiques KPI via GET /dashboard
   - Graphiques Chart.js
   - Chatbot intégré au layout via POST /chat
   ===================================================================== */

"use strict";

/* =====================================================================
   1. Références DOM
   ===================================================================== */

// Navigation SPA + fil d'Ariane (breadcrumb)
const navLinks   = document.querySelectorAll(".sidebar-nav .nav-link");
const views      = document.querySelectorAll(".view");
const breadcrumbCurrent = document.getElementById("breadcrumb-current");

// Sidebar (tiroir mobile) : fermeture à la navigation SPA —
// l'ouverture/fermeture et le repli desktop sont gérés par theme.js
const sidebar        = document.getElementById("sidebar");
const sidebarOverlay = document.getElementById("sidebar-overlay");

// Topbar
const currentDateEl = document.getElementById("current-date");
const searchInput   = document.getElementById("search-input");
const logoutBtn     = document.getElementById("logout-btn");

// Cartes KPI
const kpiTotal    = document.getElementById("kpi-total");
const kpiLowStock = document.getElementById("kpi-low-stock");
const kpiRevenue  = document.getElementById("kpi-revenue");
const kpiExpiring = document.getElementById("kpi-expiring");
const kpiRevenueFull = document.getElementById("kpi-revenue-full");

// Listes
const alertsList   = document.getElementById("alerts-list");
const expiringList = document.getElementById("expiring-list");
const ordersList   = document.getElementById("orders-list");

// Mini statistiques
const statCategories = document.getElementById("stat-categories");
const statSuppliers  = document.getElementById("stat-suppliers");
const statOrders     = document.getElementById("stat-orders");
const statClients    = document.getElementById("stat-clients");

// Chatbot
const chatBox        = document.getElementById("chat-box");
const chatInput      = document.getElementById("question");
const chatSendBtn    = document.getElementById("send-btn");
const chatClearBtn   = document.getElementById("chat-clear");
const suggestionsBox = document.getElementById("chat-suggestions");

// Graphiques
const revenueChartCanvas   = document.getElementById("revenueChart");
const categoryChartCanvas  = document.getElementById("categoryChart");

// Toast
const toastEl  = document.getElementById("action-toast");
const toastMsg = document.getElementById("toast-message");

/* =====================================================================
   2. Utilitaires
   ===================================================================== */

// Échappe le HTML (sécurité anti-injection XSS)
function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
}

// Formate un montant en DH : 581 -> "581,00 DH"
function formatCurrency(value) {
    return new Intl.NumberFormat("fr-FR", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    }).format(value) + " DH";
}

// Formate un montant compact pour les cartes KPI :
// 99639914.54 -> "99,64 M DH" ; 4820 -> "4,82 k DH" ; 581 -> "581,00 DH"
function formatCompactCurrency(value) {
    const numberFormat = new Intl.NumberFormat("fr-FR", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    });

    if (Math.abs(value) >= 1e6) return numberFormat.format(value / 1e6) + " M DH";
    if (Math.abs(value) >= 1e3) return numberFormat.format(value / 1e3) + " k DH";

    return formatCurrency(value);
}

// Mois anglais -> numéro (dates RFC 822 renvoyées par Flask)
const MONTHS_EN = {
    "Jan": "01", "Feb": "02", "Mar": "03", "Apr": "04", "May": "05", "Jun": "06",
    "Jul": "07", "Aug": "08", "Sep": "09", "Oct": "10", "Nov": "11", "Dec": "12"
};

// Convertit une date au format français dd/mm/yyyy (si détectée)
function formatDate(value) {
    const text = String(value).trim();

    // Format RFC 822 : "Tue, 28 Jul 2026 00:00:00 GMT"
    let match = text.match(/^[A-Za-z]{3}, (\d{1,2}) ([A-Za-z]{3}) (\d{4})/);
    if (match && MONTHS_EN[match[2]]) {
        return `${match[1].padStart(2, "0")}/${MONTHS_EN[match[2]]}/${match[3]}`;
    }

    // Format ISO 8601 : "2026-07-28" ou "2026-07-28T00:00:00"
    match = text.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (match) {
        return `${match[3]}/${match[2]}/${match[1]}`;
    }

    return text;
}

// Nombre de jours restants avant une date ISO "YYYY-MM-DD"
function daysUntil(isoDate) {
    const target = new Date(isoDate + "T00:00:00");
    const now = new Date();
    now.setHours(0, 0, 0, 0);
    return Math.round((target - now) / 86400000);
}

// Lance un toast de notification (Bootstrap Toast)
let bootstrapToast = null;
function showToast(message) {
    toastMsg.textContent = message;
    if (!bootstrapToast) {
        bootstrapToast = new bootstrap.Toast(toastEl, { delay: 3000 });
    }
    bootstrapToast.show();
}

/* =====================================================================
   3. Navigation SPA — seule la zone principale change
   ===================================================================== */
function navigateTo(page) {
    // Récupère le titre de la vue depuis son attribut data-title
    const targetView = document.getElementById(`view-${page}`);
    const title = targetView ? targetView.dataset.title : "Tableau de bord";

    // Met à jour le fil d'Ariane
    if (breadcrumbCurrent) {
        breadcrumbCurrent.textContent = title;
    }

    // Met à jour le titre de l'onglet du navigateur
    document.title = `${title} — Assistant IA Pharmacie`;

    // Affiche uniquement la vue correspondante dans la zone principale
    views.forEach(view => {
        view.classList.toggle("active", view.id === `view-${page}`);
    });

    // Met à jour le lien actif de la sidebar
    navLinks.forEach(link => {
        link.classList.toggle("active", link.dataset.page === page);
    });

    // Ferme le tiroir mobile (gestion partagée dans theme.js)
    if (sidebar) sidebar.classList.remove("open");
    if (sidebarOverlay) sidebarOverlay.classList.remove("show");

    // Recalcule les graphiques quand on revient sur le Dashboard
    if (page === "dashboard" && revenueChart) {
        setTimeout(() => {
            if (revenueChart)  revenueChart.resize();
            if (categoryChart) categoryChart.resize();
        }, 60);
    }
}

navLinks.forEach(link => {
    link.addEventListener("click", (event) => {

        // Les liens vers des pages réelles (Analytics, Prédictions, Historique)
        // ne sont pas interceptés : on laisse le navigateur naviguer.
        const href = link.getAttribute("href");
        if (href && href !== "#") {
            return;
        }

        event.preventDefault();
        navigateTo(link.dataset.page);

        // Focus automatique sur le champ du chatbot
        if (link.dataset.page === "chat") {
            setTimeout(() => chatInput.focus(), 250);
        }
    });
});

/* =====================================================================
   4. API Dashboard — cartes KPI
   ===================================================================== */

// Remplit les cartes KPI avec les données reçues
function updateKpi(data) {
    kpiTotal.textContent    = data.total_products ?? 0;
    kpiLowStock.textContent = data.low_stock      ?? 0;
    kpiExpiring.textContent = data.expiring       ?? 0;

    // CA : affichage compact ("99,64 M DH"), montant exact en info
    // secondaire + tooltip natif sur la valeur
    const revenueFull       = formatCurrency(data.revenue ?? 0);
    kpiRevenue.textContent  = formatCompactCurrency(data.revenue ?? 0);
    kpiRevenue.title        = revenueFull;
    if (kpiRevenueFull) kpiRevenueFull.textContent = revenueFull;
}

// Récupère les données JSON d'un endpoint, en gérant les erreurs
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

// Charge TOUTES les données du dashboard depuis l'API Flask (PostgreSQL)
async function loadDashboard() {

    try {
        // Tous les endpoints sont appelés en parallèle
        const [
            kpi,
            trend,
            categories,
            lowStock,
            expiring,
            orders,
            mini
        ] = await Promise.all([
            fetchJSON("/dashboard"),
            fetchJSON("/api/dashboard/trend"),
            fetchJSON("/api/dashboard/categories"),
            fetchJSON("/api/dashboard/low-stock"),
            fetchJSON("/api/dashboard/expiring"),
            fetchJSON("/api/dashboard/orders"),
            fetchJSON("/api/dashboard/mini-stats")
        ]);

        // Chaque récepteur remplit son widget avec les données réelles
        updateKpi(kpi);
        renderRevenueChart(trend);
        renderCategoryChart(categories);
        renderAlerts(lowStock);
        renderExpiring(expiring);
        renderOrders(orders);
        renderMiniStats(mini);

    } catch (error) {
        // Signale l'échec sans bloquer la page
        console.error("Erreur Dashboard :", error);
        kpiTotal.textContent    = "—";
        kpiLowStock.textContent = "—";
        kpiRevenue.textContent  = "—";
        kpiRevenue.title        = "";
        if (kpiRevenueFull) kpiRevenueFull.textContent = "—";
        kpiExpiring.textContent = "—";
        showToast("Impossible de charger les statistiques.");
    }
}

/* =====================================================================
   5. Graphiques Chart.js (données réelles via API)
   ===================================================================== */
let revenueChart = null;
let categoryChart = null;

// Couleurs de présentation (les valeurs viennent de la base)
const CHART_COLORS = ["#4c8dff", "#2fd08b", "#a78bfa", "#ffab3d", "#ff5470", "#64748b"];

// Regroupe en « TOP N + Autres » (uniquement pour l'affichage)
function topAvecAutres(items, topN, labelFn, valueFn) {
    if (items.length <= topN) {
        return {
            labels: items.map(labelFn),
            values: items.map(valueFn)
        };
    }
    const tri = [...items].sort((a, b) => valueFn(b) - valueFn(a));
    const top = tri.slice(0, topN);
    const reste = tri.slice(topN).reduce((somme, x) => somme + valueFn(x), 0);
    return {
        labels: [...top.map(labelFn), "Autres"],
        values: [...top.map(valueFn), reste]
    };
}

// ---- Graphique 1 : évolution du chiffre d'affaires (12 derniers mois) ----
function renderRevenueChart(trend) {
    if (typeof Chart === "undefined") return;

    const labels = trend.labels || [];
    const values = trend.values || [];

    // Détruit l'ancien graphique s'il existait (évite les doublons)
    if (revenueChart) revenueChart.destroy();

    const ctx1 = revenueChartCanvas.getContext("2d");
    const gradient = ctx1.createLinearGradient(0, 0, 0, 320);
    gradient.addColorStop(0, "rgba(76, 141, 255, 0.35)");
    gradient.addColorStop(1, "rgba(76, 141, 255, 0)");

    revenueChart = new Chart(revenueChartCanvas, {
        type: "line",
        data: {
            labels: labels,
            datasets: [{
                label: "Chiffre d'affaires (DH)",
                data: values,
                borderColor: "#4c8dff",
                backgroundColor: gradient,
                fill: true,
                tension: 0.4,
                borderWidth: 2.5,
                pointRadius: 0,
                pointHoverRadius: 5,
                pointHoverBackgroundColor: "#4c8dff",
                pointHoverBorderColor: "#fff",
                pointHoverBorderWidth: 2
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    backgroundColor: "#111a2b",
                    borderColor: "rgba(255,255,255,0.1)",
                    borderWidth: 1,
                    titleColor: "#eef1f8",
                    bodyColor: "#a7b1c7",
                    padding: 12,
                    displayColors: false,
                    callbacks: {
                        label: (item) => item.parsed.y.toLocaleString("fr-FR") + " DH"
                    }
                }
            },
            scales: {
                x: {
                    grid: { display: false },
                    ticks: { color: "#6b7690", font: { size: 11 } }
                },
                y: {
                    grid: { color: "rgba(255,255,255,0.06)" },
                    border: { display: false },
                    beginAtZero: true,
                    ticks: {
                        color: "#6b7690",
                        font: { size: 11 },
                        callback: (value) => value.toLocaleString("fr-FR") + " DH"
                    }
                }
            }
        }
    });
}

// ---- Graphique 2 : répartition des produits par catégorie (donut) ----
function renderCategoryChart(categories) {
    if (typeof Chart === "undefined") return;

    if (categoryChart) categoryChart.destroy();

    const groupes = topAvecAutres(
        categories, 5, (c) => c.label, (c) => c.value);
    const labels = groupes.labels;
    const values = groupes.values;
    const total = values.reduce((somme, v) => somme + v, 0);
    const colors = labels.map((_, i) => CHART_COLORS[i % CHART_COLORS.length]);

    categoryChart = new Chart(categoryChartCanvas, {
        type: "doughnut",
        data: {
            labels: labels,
            datasets: [{
                data: values,
                backgroundColor: colors,
                borderColor: "#0b101d",
                borderWidth: 3,
                hoverOffset: 8
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: "72%",
            plugins: {
                legend: {
                    position: "bottom",
                    labels: {
                        color: "#a7b1c7",
                        usePointStyle: true,
                        pointStyle: "circle",
                        padding: 14,
                        boxWidth: 8,
                        font: { size: 11 }
                    }
                },
                tooltip: {
                    backgroundColor: "#111a2b",
                    borderColor: "rgba(255,255,255,0.1)",
                    borderWidth: 1,
                    titleColor: "#eef1f8",
                    bodyColor: "#a7b1c7",
                    padding: 12,
                    callbacks: {
                        label: (item) => {
                            const part = total > 0
                                ? Math.round((item.parsed / total) * 100)
                                : 0;
                            return ` ${item.label} : ${item.parsed} produits (${part} %)`;
                        }
                    }
                }
            }
        }
    });
}

/* =====================================================================
   6. Listes du dashboard (données réelles via API)
   ===================================================================== */

// Message affiché quand une liste est vide
function emptyListMessage(message) {
    return `<li class="list-empty">${escapeHtml(message)}</li>`;
}

// ---- Alertes récentes : produits sous le seuil d'alerte ----
function renderAlerts(products) {
    if (!products.length) {
        alertsList.innerHTML = emptyListMessage("Aucune alerte de stock.");
        return;
    }

    alertsList.innerHTML = products.map(p => {
        // Gravité selon le ratio stock / seuil
        const ratio = p.seuil > 0 ? p.stock / p.seuil : 1;
        const tone = ratio < 0.5 ? "danger" : "warning";

        return `
            <li>
                <span class="alert-icon tone-${tone}"><i class="bi bi-exclamation-triangle"></i></span>
                <div class="alert-info">
                    <strong>${escapeHtml(p.nom)}</strong>
                    <span>Stock à ${p.stock} — seuil d'alerte ${p.seuil}</span>
                </div>
                <span class="alert-date">${escapeHtml(p.categorie)}</span>
            </li>
        `;
    }).join("");
}

// ---- Produits proches de péremption ----
function renderExpiring(products) {
    if (!products.length) {
        expiringList.innerHTML = emptyListMessage("Aucun produit proche de péremption.");
        return;
    }

    expiringList.innerHTML = products.map(p => {
        // Niveau d'alerte selon les jours restants
        const days = p.jours_restants;
        const tone = days <= 10 ? "danger" : days <= 20 ? "warning" : "success";
        const label = `${days} jour${days > 1 ? "s" : ""}`;
        const icon = days <= 10 ? "bi-hourglass-split" : "bi-capsule";

        return `
            <li>
                <span class="expiring-icon tone-${tone}"><i class="bi ${icon}"></i></span>
                <div class="expiring-info">
                    <strong>${escapeHtml(p.nom)}</strong>
                    <span>Expire le ${p.date_peremption}</span>
                </div>
                <span class="days-badge ${tone}">${label}</span>
            </li>
        `;
    }).join("");
}

// ---- Mini statistiques ----
function renderMiniStats(stats) {
    statCategories.textContent = stats.categories   ?? 0;
    statSuppliers.textContent  = stats.fournisseurs ?? 0;
    statOrders.textContent     = stats.commandes    ?? 0;
    statClients.textContent    = stats.clients      ?? 0;
}

// ---- Dernières commandes ----
function renderOrders(orders) {
    if (!orders.length) {
        ordersList.innerHTML = `
            <li class="empty-state">
                <i class="bi bi-inbox"></i>
                <span>Aucune commande en cours.</span>
            </li>
        `;
        return;
    }

    ordersList.innerHTML = orders.map(o => {
        const isDelivered = o.statut === "livree";
        const tone = isDelivered ? "success" : "warning";
        const icon = isDelivered ? "bi-check2-circle" : "bi-truck";

        return `
            <li>
                <span class="alert-icon tone-${tone}"><i class="bi ${icon}"></i></span>
                <div class="alert-info">
                    <strong>${escapeHtml(o.produit)}</strong>
                    <span>${escapeHtml(o.fournisseur)} — Qté ${o.quantite}</span>
                </div>
                <span class="alert-date">${escapeHtml(o.statut)} · ${o.date}</span>
            </li>
        `;
    }).join("");
}

/* =====================================================================
   7. Chatbot intégré (POST /chat)
   ===================================================================== */

// Suggestions rapides proposées sous le champ de saisie
// (mêmes suggestions que la page /chatbot — voir chat.js)
const SUGGESTIONS = [
    "Quel est le stock de Doliprane ?",
    "Quels produits sont en rupture ?",
    "Quel est le chiffre d'affaires d'aujourd'hui ?",
    "Quelle quantité dois-je commander pour le mois prochain ?",
    "Prévois le chiffre d'affaires du mois prochain."
];

// Ajoute un message (user | bot) dans la conversation
function addMessage(role, html) {
    const div = document.createElement("div");
    div.className = role === "user" ? "msg msg-user" : "msg msg-bot";
    div.innerHTML = html;
    chatBox.appendChild(div);
    chatBox.scrollTop = chatBox.scrollHeight;
}

// Message de bienvenue initial
function addWelcomeMessage() {
    chatBox.innerHTML = "";
    addMessage("bot", "Bonjour ! Je suis votre assistant IA.<br>" +
        "Posez-moi une question sur votre pharmacie (produits, ventes, stocks, péremption, etc.).");
}

// Indicateur "l'assistant écrit…"
function showTypingIndicator() {
    const div = document.createElement("div");
    div.className = "msg msg-bot msg-typing";
    div.innerHTML = "<span></span><span></span><span></span>";
    div.id = "typing-indicator";
    chatBox.appendChild(div);
    chatBox.scrollTop = chatBox.scrollHeight;
}

// Génère un tableau HTML à partir des colonnes renvoyées par PostgreSQL
function buildTable(results) {
    const columns = Object.keys(results[0]);

    let html = "<table><thead><tr>";
    columns.forEach(col => { html += `<th>${escapeHtml(col)}</th>`; });
    html += "</tr></thead><tbody>";

    results.forEach(row => {
        html += "<tr>";
        columns.forEach(col => {
            const value = row[col];
            const display = value === null ? "" : formatDate(value);
            html += `<td>${escapeHtml(String(display))}</td>`;
        });
        html += "</tr>";
    });

    html += "</tbody></table>";
    return html;
}

// Envoi de la question au serveur
async function sendQuestion() {
    const question = chatInput.value.trim();
    if (!question) return;

    // 1. Affiche le message de l'utilisateur
    addMessage("user", escapeHtml(question));
    chatInput.value = "";
    autoResizeInput();

    // 2. Désactive le bouton pendant la requête
    chatSendBtn.disabled = true;
    showTypingIndicator();

    try {
        const response = await fetch("/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ question })
        });

        const data = await response.json();

        // 3. Retire l'indicateur de frappe
        const typing = document.getElementById("typing-indicator");
        if (typing) typing.remove();

        // 4. Construit la réponse de l'assistant
        let reply = "";

        if (data.error) {
            reply = `<span class="chat-error">${escapeHtml(data.error)}</span>`;
        } else {
            // Réponse naturelle générée par le LLM
            reply += escapeHtml(data.answer).replace(/\n/g, "<br>");

            // Tableau dynamique si plusieurs colonnes sont renvoyées
            if (data.results && data.results.length > 0) {
                const columns = Object.keys(data.results[0]);
                if (columns.length > 1) {
                    reply += buildTable(data.results);
                }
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

// Bouton Envoi
chatSendBtn.addEventListener("click", sendQuestion);

// Touche Entrée = envoyer, Maj+Entrée = nouvelle ligne
chatInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        sendQuestion();
    }
});

// Redimensionne automatiquement la zone de saisie (1 à ~5 lignes)
function autoResizeInput() {
    chatInput.style.height = "auto";
    chatInput.style.height = Math.min(chatInput.scrollHeight, 120) + "px";
}

chatInput.addEventListener("input", autoResizeInput);

// Efface la conversation
chatClearBtn.addEventListener("click", () => {
    addWelcomeMessage();
    showToast("Conversation effacée.");
});

// Suggestions rapides cliquables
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
   8. Topbar divers
   ===================================================================== */

// Date actuelle en français (ex : "Lundi 3 août 2026")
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

// Raccourci clavier Ctrl+K -> focus sur la recherche
document.addEventListener("keydown", (event) => {
    if (event.ctrlKey && event.key.toLowerCase() === "k") {
        event.preventDefault();
        searchInput.focus();
    }
});

// Bouton Déconnexion
logoutBtn.addEventListener("click", async () => {
    try {
        await fetch("/logout", { method: "POST" });
    } catch (error) {
        // même en cas d'erreur réseau, on redirige vers la page de connexion
    }
    window.location.href = "/login";
});

/* =====================================================================
   9. Initialisation
   ===================================================================== */
document.addEventListener("DOMContentLoaded", () => {
    displayCurrentDate();
    loadDashboard();
    renderSuggestions();
    addWelcomeMessage();

    // Affiche la vue Dashboard par défaut
    navigateTo("dashboard");
});