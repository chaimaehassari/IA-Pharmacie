/* =====================================================================
   Analytics — Assistant IA Pharmacie
   - Filtres de période (aujourd'hui / semaine / mois / année)
   - Comparaison de période, évolution, top produits,
     commandes, stock, fournisseurs
   - Toutes les données proviennent de l'API Flask (PostgreSQL)
   ===================================================================== */

"use strict";

/* =====================================================================
   1. Références DOM
   ===================================================================== */

// Topbar
const currentDateEl = document.getElementById("current-date");
const searchInput   = document.getElementById("search-input");
const logoutBtn     = document.getElementById("logout-btn");

// Filtres de période
const periodBtns = document.querySelectorAll(".period-btn");

// Comparaison
const cmpVentes      = document.getElementById("cmp-ventes");
const cmpQuantites   = document.getElementById("cmp-quantites");
const cmpCa          = document.getElementById("cmp-ca");
const cmpVentesDelta = document.getElementById("cmp-ventes-delta");
const cmpQuantDelta  = document.getElementById("cmp-quantites-delta");
const cmpCaDelta     = document.getElementById("cmp-ca-delta");

// Sous-titre graphique d'évolution
const salesSubtitle = document.getElementById("sales-chart-subtitle");

// Sous-titres dynamiques des graphiques
const categoryChartSubtitle     = document.getElementById("category-chart-subtitle");
const categoryEvolutionSubtitle = document.getElementById("category-evolution-subtitle");
const comparisonSubtitle        = document.getElementById("comparison-subtitle");
const revenueChartSubtitle      = document.getElementById("revenue-chart-subtitle");

// Onglets de regroupement
const groupTabs     = document.querySelectorAll(".group-tab");
const salesChartBox = document.getElementById("salesChart");

// Canvas
const categoryChartCanvas        = document.getElementById("categoryChart");
const categoryEvolutionChartBox  = document.getElementById("categoryEvolutionChart");
const comparisonChartBox         = document.getElementById("comparisonChart");
const revenueChartCanvas         = document.getElementById("revenueChart");
const stockChartCanvas           = document.getElementById("stockChart");
const ordersChartCanvas          = document.getElementById("ordersChart");

// Tableaux
const topTableBody   = document.getElementById("top-table-body");
const suppliersTable = document.getElementById("suppliers-table-body");

// Toast
const toastEl  = document.getElementById("action-toast");
const toastMsg = document.getElementById("toast-message");

/* =====================================================================
   2. État
   ===================================================================== */

let currentPeriod = "year";    // today | week | month | year
let currentGrouping = "month"; // day | week | month | year

// Regroupement par défaut selon la période
function defaultGrouping(period) {
    if (period === "today") return "day";
    if (period === "week")  return "day";
    if (period === "month") return "day";
    return "month";
}

// Regroupement adapté pour l'évolution par catégorie
// (jour pour les périodes courtes, mois pour l'année)
function categoryGrouping(period) {
    return period === "year" ? "month" : "day";
}

const PERIOD_LABELS = {
    today: "aujourd'hui",
    week:  "cette semaine",
    month: "ce mois-ci",
    year:  "cette année"
};

/* =====================================================================
   3. Utilitaires
   ===================================================================== */

function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
}

function formatCurrency(value) {
    return new Intl.NumberFormat("fr-FR", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    }).format(value) + " DH";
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

// Construit les paramètres de requête communs aux endpoints Analytics
function apiBase(overrides = {}) {
    const params = new URLSearchParams();
    params.set("period", currentPeriod);
    if (overrides.grouping) {
        params.set("grouping", overrides.grouping);
    }
    return params;
}

function apiBaseString() {
    return apiBase().toString();
}

// Formate une variation : "à —", "+32,4 %", "-12,5 %"
function formatVariation(value) {
    if (value === null || value === undefined) return null;
    const rounded = new Intl.NumberFormat("fr-FR", {
        maximumFractionDigits: 1
    }).format(Math.abs(value));
    return `${value >= 0 ? "+" : "-"}${rounded} %`;
}

/* =====================================================================
   4. Chargement global
   ===================================================================== */

async function loadAnalytics() {

    try {
        const query = apiBase({ grouping: currentGrouping }).toString();
        const catQuery = apiBase({ grouping: categoryGrouping(currentPeriod) }).toString();

        const [
            sales,
            comparison,
            categoryEvolution,
            comparisonByPeriod,
            topProducts,
            revenueProducts,
            categories,
            stockLevels,
            suppliers,
            orders
        ] = await Promise.all([
            fetchJSON(`/api/analytics/evolution?${query}`),
            fetchJSON(`/api/analytics/comparison?${query}`),
            fetchJSON(`/api/analytics/category-evolution?${catQuery}`),
            fetchJSON(`/api/analytics/comparison-by-period?${apiBaseString()}`),
            fetchJSON(`/api/analytics/top-products?${query}`),
            fetchJSON(`/api/analytics/top-revenue?${query}`),
            fetchJSON(`/api/analytics/sales-by-category?${query}`),
            fetchJSON("/api/analytics/stock"),
            fetchJSON("/api/analytics/suppliers"),
            fetchJSON("/api/analytics/orders")
        ]);

        renderComparison(comparison);
        renderSalesChart(sales);
        renderCategoryEvolutionChart(categoryEvolution);
        renderComparisonChart(comparisonByPeriod);
        renderCategoryChart(categories);
        renderRevenueChart(revenueProducts);
        renderStockChart(stockLevels);
        renderTopTable(topProducts);
        renderSuppliersTable(suppliers);
        renderOrdersChart(orders);

    } catch (error) {
        console.error("Erreur Analytics :", error);
        showToast("Impossible de charger les données.");
    }
}

// Recharge uniquement les données liées au filtre (ventes + comparaison)
async function reloadFiltered() {
    try {
        const query = apiBaseString();
        const catQuery = apiBase({ grouping: categoryGrouping(currentPeriod) }).toString();

        const [sales, comparison, categoryEvolution, comparisonByPeriod, categories, topProducts, revenueProducts] =
            await Promise.all([
                fetchJSON(`/api/analytics/evolution?${query}`),
                fetchJSON(`/api/analytics/comparison?${query}`),
                fetchJSON(`/api/analytics/category-evolution?${catQuery}`),
                fetchJSON(`/api/analytics/comparison-by-period?${query}`),
                fetchJSON(`/api/analytics/sales-by-category?${query}`),
                fetchJSON(`/api/analytics/top-products?${query}`),
                fetchJSON(`/api/analytics/top-revenue?${query}`)
            ]);

        renderComparison(comparison);
        renderSalesChart(sales);
        renderCategoryEvolutionChart(categoryEvolution);
        renderComparisonChart(comparisonByPeriod);
        renderCategoryChart(categories);
        renderTopTable(topProducts);
        renderRevenueChart(revenueProducts);

    } catch (error) {
        console.error("Erreur du filtre :", error);
        showToast("Impossible d'appliquer le filtre.");
    }
}

/* =====================================================================
   5. Filtres de période
   ===================================================================== */

function switchPeriod(period) {
    currentPeriod = period;
    currentGrouping = defaultGrouping(period);

    // Active le bon bouton dans la liste des périodes
    periodBtns.forEach((btn) => {
        btn.classList.toggle("active", btn.dataset.period === period);
    });

    // Met à jour les onglets de regroupement
    groupTabs.forEach((tab) => {
        tab.classList.toggle("active", tab.dataset.group === currentGrouping);
    });

    reloadFiltered();
}

periodBtns.forEach((btn) => {
    btn.addEventListener("click", () => switchPeriod(btn.dataset.period));
});

/* =====================================================================
   6. Onglets de regroupement (jour / semaine / mois / année)
   ===================================================================== */

groupTabs.forEach((tab) => {
    tab.addEventListener("click", () => {
        if (tab.dataset.group === currentGrouping) return;

        currentGrouping = tab.dataset.group;

        groupTabs.forEach((t) => t.classList.toggle("active", t === tab));

        (async () => {
            const query = apiBase({ grouping: currentGrouping }).toString();
            const sales = await fetchJSON(`/api/analytics/evolution?${query}`);
            renderSalesChart(sales);
        })().catch((error) => {
            console.error("Erreur de regroupement :", error);
            showToast("Impossible de changer le regroupement.");
        });
    });
});

/* =====================================================================
   7. Comparaison de période
   ===================================================================== */

function renderComparison(comparison) {
    const format = (v) => new Intl.NumberFormat("fr-FR").format(v);

    cmpVentes.textContent    = format(comparison.current.nb_ventes);
    cmpQuantites.textContent = format(comparison.current.quantites);
    cmpCa.textContent        = formatCurrency(comparison.current.ca);

    applyDelta(cmpVentesDelta,      comparison.variation.nb_ventes);
    applyDelta(cmpQuantDelta,       comparison.variation.quantites);
    applyDelta(cmpCaDelta,          comparison.variation.ca);
}

function applyDelta(el, variation) {
    const text = formatVariation(variation);

    el.className = "delta delta-flat";
    el.textContent = text === null ? "n.d." : text;

    if (text !== null) {
        if (variation > 0) {
            el.classList.remove("delta-flat");
            el.classList.add("delta-up");
            el.textContent = `▲ ${text}`;
        } else if (variation < 0) {
            el.classList.remove("delta-flat");
            el.classList.add("delta-down");
            el.textContent = `▼ ${text}`;
        }
    }
}

/* =====================================================================
   8. Graphiques Chart.js
   ===================================================================== */

let salesChart           = null;
let categoryChart        = null;
let categoryEvolution    = null;
let comparisonChart      = null;
let revenueChart         = null;
let stockChart           = null;
let ordersChart          = null;

const CHART_COLORS = ["#4c8dff", "#2fd08b", "#a78bfa", "#ffab3d", "#ff5470", "#64748b"];

const TOOLTIP_STYLE = {
    backgroundColor: "#111a2b",
    borderColor: "rgba(255,255,255,0.1)",
    borderWidth: 1,
    titleColor: "#eef1f8",
    bodyColor: "#a7b1c7",
    padding: 12
};

// Libellés simples pour la comparaison selon la période choisie
const COMPARISON_LABELS = {
    today: ["Aujourd'hui", "Hier"],
    week:  ["Cette semaine", "Semaine dernière"],
    month: ["Ce mois-ci", "Mois dernier"],
    year:  ["Cette année", "L'année dernière"]
};

// Unité de regroupement pour les sous-titres
const GROUPING_UNITS = {
    day: "jour",
    week: "semaine",
    month: "mois",
    year: "année"
};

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

// Pourcentage arrondi d'une part dans un total
function partPourcent(valeur, total) {
    return total > 0 ? Math.round((valeur / total) * 100) : 0;
}

// ---- Graphique : évolution des ventes (CA + quantité) ----
function renderSalesChart(sales) {
    if (typeof Chart === "undefined") return;
    if (salesChart) salesChart.destroy();

    const unite = GROUPING_UNITS[currentGrouping] || "période";
    const nb = sales.labels.length;
    const pluriel = nb > 1 && unite !== "mois" ? unite + "s" : unite;
    salesSubtitle.textContent =
        `Ventes ${PERIOD_LABELS[currentPeriod]} — ${nb} ${pluriel}`;

    const ctx = salesChartBox.getContext("2d");
    const gradient = ctx.createLinearGradient(0, 0, 0, 320);
    gradient.addColorStop(0, "rgba(76, 141, 255, 0.35)");
    gradient.addColorStop(1, "rgba(76, 141, 255, 0)");

    salesChart = new Chart(salesChartBox, {
        data: {
            labels: sales.labels,
            datasets: [
                {
                    type: "line",
                    label: "Chiffre d'affaires (DH)",
                    data: sales.chiffre_affaires,
                    borderColor: "#4c8dff",
                    backgroundColor: gradient,
                    fill: true,
                    tension: 0.4,
                    borderWidth: 2.5,
                    yAxisID: "y",
                    pointRadius: 0,
                    pointHoverRadius: 5,
                    pointHoverBackgroundColor: "#4c8dff",
                    pointHoverBorderColor: "#fff",
                    pointHoverBorderWidth: 2
                },
                {
                    type: "bar",
                    label: "Quantité vendue (unités)",
                    data: sales.quantites,
                    backgroundColor: "rgba(167, 177, 199, 0.25)",
                    borderRadius: 6,
                    maxBarThickness: 22,
                    yAxisID: "y1"
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: { mode: "index", intersect: false },
            plugins: {
                legend: {
                    labels: {
                        color: "#a7b1c7",
                        usePointStyle: true,
                        pointStyle: "circle",
                        boxWidth: 7,
                        font: { size: 11 }
                    }
                },
                tooltip: {
                    ...TOOLTIP_STYLE,
                    callbacks: {
                        label: (item) => {
                            const estCa = item.dataset.label.startsWith("Chiffre");
                            const valeur = estCa
                                ? item.parsed.y.toLocaleString("fr-FR")
                                : String(item.parsed.y);
                            return ` ${item.dataset.label} : ${valeur}`;
                        }
                    }
                }
            },
            scales: {
                x: {
                    grid: { display: false },
                    ticks: { color: "#6b7690", font: { size: 11 }, maxRotation: 45 }
                },
                y: {
                    grid: { color: "rgba(255,255,255,0.06)" },
                    border: { display: false },
                    beginAtZero: true,
                    ticks: {
                        color: "#6b7690",
                        font: { size: 11 },
                        callback: (value) => value.toLocaleString("fr-FR") + " DH"
                    },
                    title: {
                        display: true,
                        text: "Chiffre d'affaires (DH)",
                        color: "#6b7690",
                        font: { size: 11 }
                    }
                },
                y1: {
                    grid: { display: false },
                    border: { display: false },
                    beginAtZero: true,
                    position: "right",
                    ticks: { color: "#6b7690", font: { size: 11 } },
                    title: {
                        display: true,
                        text: "Quantité (unités)",
                        color: "#6b7690",
                        font: { size: 11 }
                    }
                }
            }
        }
    });
}

// ---- Graphique : ventes par catégorie (donut) ----
function renderCategoryChart(categories) {
    if (typeof Chart === "undefined") return;
    if (categoryChart) categoryChart.destroy();

    const hasData = categories.some((c) => c.chiffre_affaires > 0);

    let labels, values, total = 0;
    if (hasData) {
        const groupes = topAvecAutres(
            categories, 5, (c) => c.categorie, (c) => c.chiffre_affaires);
        labels = groupes.labels;
        values = groupes.values;
        total = values.reduce((somme, v) => somme + v, 0);
    } else {
        labels = ["Aucune donnée"];
        values = [1];
    }

    const colors = hasData
        ? labels.map((_, i) => CHART_COLORS[i % CHART_COLORS.length])
        : ["#1c2740"];

    categoryChartSubtitle.textContent = hasData
        ? `Chiffre d'affaires ${PERIOD_LABELS[currentPeriod]}`
        : "Aucune vente sur la période";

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
            cutout: "68%",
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
                    ...TOOLTIP_STYLE,
                    enabled: hasData,
                    callbacks: {
                        label: (item) =>
                            ` ${item.label} : ${item.parsed.toLocaleString("fr-FR")} DH (${partPourcent(item.parsed, total)} %)`
                    }
                }
            }
        }
    });
}

// ---- Graphique : évolution du CA par catégorie (multi-lignes) ----
function renderCategoryEvolutionChart(data) {
    if (typeof Chart === "undefined") return;
    if (categoryEvolution) categoryEvolution.destroy();

    categoryEvolutionSubtitle.textContent =
        `Chiffre d'affaires ${PERIOD_LABELS[currentPeriod]}`;

    const labels = data.labels || [];
    const series = data.series || [];

    const colors = series.map((_, i) => CHART_COLORS[i % CHART_COLORS.length]);

    const ctx = categoryEvolutionChartBox.getContext("2d");

    categoryEvolution = new Chart(categoryEvolutionChartBox, {
        type: "line",
        data: {
            labels: labels,
            datasets: series.map((s, i) => {
                const gradient = ctx.createLinearGradient(0, 0, 0, 320);
                gradient.addColorStop(0, colors[i] + "40");
                gradient.addColorStop(1, colors[i] + "00");

                return {
                    label: s.categorie,
                    data: s.values,
                    borderColor: colors[i],
                    backgroundColor: gradient,
                    fill: true,
                    tension: 0.4,
                    borderWidth: 2,
                    pointRadius: 0,
                    pointHoverRadius: 5,
                    pointHoverBackgroundColor: colors[i],
                    pointHoverBorderColor: "#fff",
                    pointHoverBorderWidth: 2
                };
            })
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: { mode: "index", intersect: false },
            plugins: {
                legend: {
                    labels: {
                        color: "#a7b1c7",
                        usePointStyle: true,
                        pointStyle: "circle",
                        boxWidth: 7,
                        font: { size: 11 }
                    }
                },
                tooltip: {
                    ...TOOLTIP_STYLE,
                    callbacks: {
                        label: (item) =>
                            ` ${item.dataset.label} : ${item.parsed.y.toLocaleString("fr-FR")} DH`
                    }
                }
            },
            scales: {
                x: {
                    grid: { display: false },
                    ticks: { color: "#6b7690", font: { size: 11 }, maxRotation: 45 }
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

// ---- Graphique : comparaison des ventes (actuelle vs précédente) ----
function renderComparisonChart(data) {
    if (typeof Chart === "undefined") return;
    if (comparisonChart) comparisonChart.destroy();

    const labelsComparaison = COMPARISON_LABELS[currentPeriod] ||
        ["Période actuelle", "Période précédente"];

    comparisonSubtitle.textContent =
        `Comparaison avec la période précédente — ` +
        (data.grouping === "month" ? "mois par mois" : "jour par jour");

    comparisonChart = new Chart(comparisonChartBox, {
        type: "bar",
        data: {
            labels: data.labels || [],
            datasets: [
                {
                    label: labelsComparaison[0],
                    data: data.current || [],
                    backgroundColor: "#4c8dff",
                    borderRadius: 7,
                    maxBarThickness: 30
                },
                {
                    label: labelsComparaison[1],
                    data: data.previous || [],
                    backgroundColor: "rgba(167, 177, 199, 0.35)",
                    borderRadius: 7,
                    maxBarThickness: 30
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: { mode: "index", intersect: false },
            plugins: {
                legend: {
                    labels: {
                        color: "#a7b1c7",
                        usePointStyle: true,
                        pointStyle: "circle",
                        boxWidth: 7,
                        font: { size: 11 }
                    }
                },
                tooltip: {
                    ...TOOLTIP_STYLE,
                    callbacks: {
                        label: (item) =>
                            ` ${item.dataset.label} : ${item.parsed.y.toLocaleString("fr-FR")} DH`
                    }
                }
            },
            scales: {
                x: {
                    grid: { display: false },
                    ticks: { color: "#6b7690", font: { size: 11 }, maxRotation: 45 }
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

// ---- Graphique : produits les plus rentables (barres horizontales) ----
function renderRevenueChart(products) {
    if (typeof Chart === "undefined") return;
    if (revenueChart) revenueChart.destroy();

    revenueChartSubtitle.textContent =
        `Chiffre d'affaires ${PERIOD_LABELS[currentPeriod]}`;

    const labels = products.map((p) => p.nom);
    const values = products.map((p) => p.chiffre_affaires);

    revenueChart = new Chart(revenueChartCanvas, {
        type: "bar",
        data: {
            labels: labels,
            datasets: [{
                label: "Chiffre d'affaires",
                data: values,
                backgroundColor: "#a78bfa",
                borderRadius: 8,
                maxBarThickness: 30
            }]
        },
        options: {
            indexAxis: "y",
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    ...TOOLTIP_STYLE,
                    displayColors: false,
                    callbacks: {
                        label: (item) => {
                            const produit = products[item.dataIndex];
                            const lignes = [
                                ` ${item.parsed.x.toLocaleString("fr-FR")} DH`
                            ];
                            if (produit && produit.quantite_vendue != null) {
                                lignes.push(
                                    ` ${Number(produit.quantite_vendue).toLocaleString("fr-FR")} unités vendues`);
                            }
                            return lignes;
                        }
                    }
                }
            },
            scales: {
                x: {
                    grid: { color: "rgba(255,255,255,0.06)" },
                    border: { display: false },
                    beginAtZero: true,
                    ticks: {
                        color: "#6b7690",
                        font: { size: 11 },
                        callback: (value) => value.toLocaleString("fr-FR") + " DH"
                    }
                },
                y: {
                    grid: { display: false },
                    ticks: { color: "#a7b1c7", font: { size: 11 } }
                }
            }
        }
    });
}

// ---- Graphique : niveau du stock (barres) ----
function renderStockChart(products) {
    if (typeof Chart === "undefined") return;
    if (stockChart) stockChart.destroy();

    const labels = products.map((p) => p.nom);
    const values = products.map((p) => p.stock);

    const colors = products.map((p) =>
        p.stock <= p.seuil ? "rgba(255, 84, 112, 0.85)" : "#2fd08b"
    );

    stockChart = new Chart(stockChartCanvas, {
        type: "bar",
        data: {
            labels: labels,
            datasets: [{
                label: "Quantité en stock",
                data: values,
                backgroundColor: colors,
                borderRadius: 8,
                maxBarThickness: 34
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    ...TOOLTIP_STYLE,
                    displayColors: false,
                    callbacks: {
                        label: (item) => {
                            const produit = products[item.dataIndex];
                            const base = ` ${item.parsed.y} unités en stock`;
                            return produit && produit.seuil != null
                                ? `${base} — seuil d'alerte : ${produit.seuil}`
                                : base;
                        }
                    }
                }
            },
            scales: {
                x: {
                    grid: { display: false },
                    ticks: { color: "#a7b1c7", font: { size: 10 } }
                },
                y: {
                    grid: { color: "rgba(255,255,255,0.06)" },
                    border: { display: false },
                    beginAtZero: true,
                    ticks: { color: "#6b7690", font: { size: 11 } }
                }
            }
        }
    });
}

// ---- Graphique : analyse des commandes (donut) ----
function renderOrdersChart(orders) {
    if (typeof Chart === "undefined") return;
    if (ordersChart) ordersChart.destroy();

    const data = [
        orders.livree,
        orders.en_attente,
        orders.annulee
    ];

    const hasData = data.some((v) => v > 0);

    ordersChart = new Chart(ordersChartCanvas, {
        type: "doughnut",
        data: {
            labels: ["Livrées", "En attente", "Annulées"],
            datasets: [{
                data: data,
                backgroundColor: ["#2fd08b", "#ffab3d", "#ff5470"],
                borderColor: "#0b101d",
                borderWidth: 3,
                hoverOffset: 8
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: "68%",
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
                    ...TOOLTIP_STYLE,
                    enabled: hasData,
                    callbacks: {
                        label: (item) => {
                            const total = data.reduce((s, v) => s + v, 0);
                            const texte = item.parsed > 1 ? "commandes" : "commande";
                            return ` ${item.label} : ${item.parsed} ${texte} (${partPourcent(item.parsed, total)} %)`;
                        }
                    }
                }
            }
        }
    });
}

/* =====================================================================
   9. Tableaux dynamiques
   ===================================================================== */

function renderTopTable(products) {
    renderSalesTable(topTableBody, products);
}

function renderSalesTable(bodyEl, products) {
    if (!products.length) {
        bodyEl.innerHTML = `
            <tr>
                <td colspan="3" class="table-empty">Aucune vente sur cette période.</td>
            </tr>`;
        return;
    }

    bodyEl.innerHTML = products.map((p) => `
        <tr>
            <td class="cell-strong">${escapeHtml(p.nom)}</td>
            <td>${p.quantite_vendue}</td>
            <td><span class="pill pill-success">${formatCurrency(p.chiffre_affaires)}</span></td>
        </tr>
    `).join("");
}

function renderSuppliersTable(rows) {
    if (!rows.length) {
        suppliersTable.innerHTML = `
            <tr>
                <td colspan="3" class="table-empty">Aucun fournisseur enregistré.</td>
            </tr>`;
        return;
    }

    // Rang par nombre de commandes
    const max = Math.max(...rows.map((r) => r.nb_commandes));

    suppliersTable.innerHTML = rows.map((r) => {
        const ratio = max > 0 ? Math.round((r.nb_commandes / max) * 100) : 0;
        const band = ratio >= 70 ? "success" : ratio >= 35 ? "warning" : "danger";

        return `
            <tr>
                <td class="cell-strong">${escapeHtml(r.nom)}</td>
                <td>
                    <span class="pill pill-${band}">${r.nb_commandes} commandes</span>
                </td>
                <td>${r.quantite_totale}</td>
            </tr>
        `;
    }).join("");
}

/* =====================================================================
    10. Sidebar mobile : contrôleur partagé dans theme.js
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

/* =====================================================================
   12. Initialisation
   ===================================================================== */

document.addEventListener("DOMContentLoaded", () => {
    displayCurrentDate();

    // État par défaut : année en cours, regroupement par mois
    currentGrouping = defaultGrouping(currentPeriod);

    periodBtns.forEach((btn) => {
        btn.classList.toggle("active", btn.dataset.period === currentPeriod);
    });

    groupTabs.forEach((tab) => {
        tab.classList.toggle("active", tab.dataset.group === currentGrouping);
    });

    loadAnalytics();
    handleSaleNotification();
});

/* =====================================================================
   13. Redirection depuis une notification de vente (?t=vente&id=<vente>)
   ===================================================================== */

const notifParams = new URLSearchParams(location.search);

async function handleSaleNotification() {
    const targetType = notifParams.get("t");
    const targetId   = notifParams.get("id");

    if (targetType !== "vente" || !targetId || !/^\d+$/.test(targetId)) return;

    const banner = document.getElementById("sale-banner");
    const text   = document.getElementById("sale-banner-text");

    try {
        const res = await fetch(`/api/vente/${targetId}`);
        const data = await res.json();

        if (!res.ok || data.error || !data.sale) {
            showToast(`La vente n°${targetId} n'existe plus.`);
            return;
        }

        const s = data.sale;

        if (text) {
            text.innerHTML = `Vente <strong>#${s.id}</strong> — ${escapeHtml(s.produit)} :
                ${s.quantite} × ${formatCurrency(s.prix_unitaire)} =
                <strong>${formatCurrency(s.montant)}</strong> le ${s.date}`;
        }
        if (banner) banner.style.display = "flex";

        // Met en évidence le produit dans le tableau "Top produits" s'il y figure.
        const row = Array.from(topTableBody.querySelectorAll("tr"))
            .find((r) => r.textContent.includes(s.produit));

        if (row) {
            row.classList.add("row-highlight");
            row.scrollIntoView({ behavior: "smooth", block: "center" });
            setTimeout(() => row.classList.remove("row-highlight"), 3500);
        } else if (banner) {
            banner.scrollIntoView({ behavior: "smooth", block: "center" });
        }

    } catch (error) {
        console.error("Erreur vente ciblée :", error);
        showToast("Impossible de charger la vente.");
    }
}

const saleBannerClose = document.getElementById("sale-banner-close");
if (saleBannerClose) {
    saleBannerClose.addEventListener("click", () => {
        const banner = document.getElementById("sale-banner");
        if (banner) banner.style.display = "none";
    });
}