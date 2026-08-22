/* =====================================================================
   Prédictions — Assistant IA Pharmacie
   Page courte « vision rapide » pilotée EXCLUSIVEMENT par l'API
   /api/predictions/overview (calculs 100 % backend : semaine, mois,
   saison, risques, prévisions, historique).

   Aucune valeur (semaine, mois, saison, stock, prévision, risque) n'est
   écrite en dur : tout est affiché depuis les données des services.
   ===================================================================== */

"use strict";

/* ---------- Références DOM ---------- */
const weekChipText = document.getElementById("week-chip-text");
const forecastContent = document.getElementById("forecast-content");
const stateLoading = document.getElementById("state-loading");
const stateError = document.getElementById("state-error");
const stateEmpty = document.getElementById("state-empty");
const errorMessage = document.getElementById("error-message");
const retryBtn = document.getElementById("retry-btn");
const chartCanvas = document.getElementById("forecast-chart");

const cardSemaineValeur = document.getElementById("card-semaine-valeur");
const cardSemaineSous = document.getElementById("card-semaine-sous");
const cardMoisValeur = document.getElementById("card-mois-valeur");
const cardMoisSous = document.getElementById("card-mois-sous");
const cardSaisonValeur = document.getElementById("card-saison-valeur");
const cardSaisonSous = document.getElementById("card-saison-sous");

const surveillerSubtitle = document.getElementById("surveiller-subtitle");
const surveillerList = document.getElementById("surveiller-list");
const saisonSubtitle = document.getElementById("saison-subtitle");
const saisonCategories = document.getElementById("saison-categories");
const saisonProduits = document.getElementById("saison-produits");
const saisonPlus = document.getElementById("saison-plus");
const nextForecast = document.getElementById("next-forecast");
const forecastMessage = document.getElementById("forecast-message");
const pageFooterText = document.getElementById("page-footer-text");

const currentDateEl = document.getElementById("current-date");
const logoutBtn = document.getElementById("logout-btn");

/* ---------- Utilitaires ---------- */
const nf = new Intl.NumberFormat("fr-FR");

function formaterEntier(valeur) {
    return nf.format(Math.round(Number(valeur)));
}

function formaterMois(dateISO) {
    const d = new Date(dateISO + "T00:00:00");
    const mois = d.toLocaleDateString("fr-FR", { month: "long", year: "numeric" });
    return mois.charAt(0).toUpperCase() + mois.slice(1);
}

/* Mois en minuscules, sans année (« septembre ») : phrases naturelles */
function formaterMoisMin(dateISO) {
    const d = new Date(dateISO + "T00:00:00");
    return d.toLocaleDateString("fr-FR", { month: "long" });
}

function formaterMoisCourt(dateISO) {
    const d = new Date(dateISO + "T00:00:00");
    return d.toLocaleDateString("fr-FR", { month: "short", year: "numeric" });
}

function echapperHTML(texte) {
    const div = document.createElement("div");
    div.textContent = String(texte == null ? "" : texte);
    return div.innerHTML;
}

function creerElement(html) {
    const template = document.createElement("template");
    template.innerHTML = html.trim();
    return template.content.firstElementChild;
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

/* ---------- États de l'interface ---------- */
function showState(nom) {
    stateLoading.hidden = nom !== "loading";
    stateError.hidden = nom !== "error";
    stateEmpty.hidden = nom !== "empty";
    forecastContent.hidden = nom !== "content";
}

/* ---------- Header : semaine actuelle (chip dynamique) ---------- */
function renderHero(data) {
    weekChipText.textContent = data.semaine.libelle;
}

/* ---------- Cartes : Cette semaine / Ce mois / Saison ---------- */
function renderCartes(data) {
    const semaine = data.cette_semaine;
    const mois = data.ce_mois;
    const saison = data.saison_actuelle;
    const nbRisque = data.produits_a_risque
        ? data.produits_a_risque.total_concernes
        : 0;

    // --- Cette semaine : produits à surveiller ---
    cardSemaineValeur.textContent =
        `${nbRisque} ${nbRisque > 1 ? "produits" : "produit"} à surveiller`;
    cardSemaineSous.textContent = "Risque de rupture dans les prochains jours.";

    // --- Ce mois : ventes estimées ---
    if (mois && mois.prediction != null) {
        cardMoisValeur.textContent = formaterEntier(mois.prediction) + " unités";
        const parties = [`ventes estimées en ${echapperHTML(formaterMoisMin(mois.mois))}`];
        if (mois.variation_pct != null) {
            const v = Number(mois.variation_pct);
            parties.push(
                `<span class="${v >= 0 ? "text-up" : "text-down"}">`
                + (v > 0 ? "▲" : "▼") + ` ${nf.format(Math.abs(v))} %`
                + ` par rapport à ${echapperHTML(formaterMois(data.dernier_mois_reel.mois + "-01"))} (réel)</span>`);
        }
        cardMoisSous.innerHTML = parties.join(" · ");
    } else {
        cardMoisValeur.textContent = "—";
        cardMoisSous.textContent = "prévision indisponible";
    }

    // --- Saison actuelle : phrase basée sur les données réelles ---
    const produitsSaison = data.demande_saisonniere
        ? data.demande_saisonniere.produits
        : [];
    cardSaisonValeur.textContent = saison.nom;
    const phrase = produitsSaison.length
        ? "Produits particulièrement demandés pendant cette période."
        : "Demande stable pendant cette période.";
    cardSaisonSous.textContent =
        `${phrase} · ${saison.mois.join(", ")}.`;
}

/* ---------- Produits à surveiller (3 horizons de rupture) ---------- */

/* Nombre maximal de produits affichés sur la carte principale */
const MAX_PRODUITS_CARTE = 5;

const surveillerPlus = document.getElementById("surveiller-plus");

/* Priorité d'affichage dans la carte : date de rupture la plus proche
   d'abord ; les produits sans date (stock sous seuil) en dernier. */
function trierParUrgence(produits) {
    return produits.slice().sort((a, b) => {
        const ja = a.rupture_jours == null ? Infinity : a.rupture_jours;
        const jb = b.rupture_jours == null ? Infinity : b.rupture_jours;
        return ja - jb;
    });
}

function renderSurveiller(data) {
    const surveiller = data.produits_a_surveiller;
    const semaine = surveiller.semaine || [];
    const total = surveiller.total;

    surveillerSubtitle.textContent = semaine.length
        ? `${semaine.length} ${semaine.length > 1 ? "produits" : "produit"} à surveiller cette semaine`
        : "Aucun produit à surveiller actuellement";

    surveillerList.textContent = "";

    if (!semaine.length) {
        surveillerList.innerHTML = `<div class="list-empty">
            <i class="bi bi-check-circle"></i>
            <span>Aucun produit ne présente actuellement de risque proche.</span>
        </div>`;
        surveillerPlus.hidden = true;
        return;
    }

    const visibles = trierParUrgence(semaine).slice(0, MAX_PRODUITS_CARTE);
    visibles.forEach((p) => {
        const badge = p.rupture_text || p.libelle || "Risque possible";
        surveillerList.appendChild(creerElement(`
            <div class="surv-item">
                <div class="surv-info">
                    <strong>${echapperHTML(p.nom)}</strong>
                    <span>${echapperHTML(p.categorie || "—")} · Stock actuel : ${formaterEntier(p.stock)}</span>
                </div>
                <div class="surv-right">
                    <span class="surv-badge surv-badge-${echapperHTML(p.niveau || "possible")}">${echapperHTML(badge)}</span>
                </div>
            </div>
        `));
    });
surveillerPlus.hidden = !total;
}

/* Niveau de demande saisonnière : libellé simple calculé dynamiquement
   (fonction partagée dans theme.js), aucun pourcentage affiché. */
function niveauDemande(ratio) {
    return ThemeManager.niveauDemande(ratio);
}

/* ---------- Demande selon la saison ---------- */
/* Limites de la page principale : la section reste courte et lisible.
   La page détaillée /predictions/saison affiche la liste complète et
   les pourcentages détaillés. */
const MAX_CATEGORIES_CARTE = 2;
const MAX_PRODUITS_CARTE_SAISON = 3;

function renderSaison(data) {
    const saison = data.saison_actuelle;
    const demande = data.demande_saisonniere;

    saisonSubtitle.textContent =
        `${saison.nom} — catégories et produits les plus ` +
        `demandés pendant cette période (données réelles).`;

    saisonCategories.textContent = "";
    saisonProduits.textContent = "";

    const categories = demande.categories.slice(0, MAX_CATEGORIES_CARTE);
    const produits = demande.produits.slice(0, MAX_PRODUITS_CARTE_SAISON);

    if (categories.length) {
        categories.forEach((c) => {
            const niveau = niveauDemande(c.ratio);
            saisonCategories.appendChild(creerElement(`
                <li>
                    <div class="saison-item">
                        <span class="saison-name">${echapperHTML(c.categorie)}</span>
                        <span class="saison-level ${niveau.classe}">${niveau.texte}</span>
                    </div>
                </li>
            `));
        });
    } else {
        saisonCategories.innerHTML = `<div class="list-empty">Aucune catégorie en hausse marquée (données réelles).</div>`;
    }

    if (produits.length) {
        produits.forEach((p) => {
            const niveau = niveauDemande(p.ratio);
            saisonProduits.appendChild(creerElement(`
                <li>
                    <div class="saison-item">
                        <span class="saison-name">${echapperHTML(p.nom)}</span>
                        <span class="saison-level ${niveau.classe}">${niveau.texte}</span>
                    </div>
                </li>
            `));
        });
    } else {
        saisonProduits.innerHTML = `<div class="list-empty">Aucun produit en hausse marquée (données réelles).</div>`;
    }

    /* « Voir plus » : visible uniquement s'il reste des éléments à
       découvrir sur la page détaillée. */
    saisonPlus.hidden = !(demande.categories.length > MAX_CATEGORIES_CARTE
        || demande.produits.length > MAX_PRODUITS_CARTE_SAISON);
}

/* ---------- Prochaines ventes estimées + message contextuel ---------- */
function renderPrevisions(data) {
    const previsions = data.previsions;
    nextForecast.textContent = "";
    forecastMessage.hidden = true;

    if (!previsions.length) {
        nextForecast.innerHTML = `<div class="list-empty">Aucune prévision disponible.</div>`;
        return;
    }

    const dernierReel = data.dernier_mois_reel;

    previsions.forEach((f, index) => {
        let reference = null;
        if (index === 0 && dernierReel) {
            reference = { valeur: dernierReel.valeur, libelle: formaterMois(dernierReel.mois + "-01") + " (réel)" };
        } else if (index > 0) {
            reference = { valeur: previsions[index - 1].prediction, libelle: "mois précédent" };
        }

        let variation = null;
        if (reference && reference.valeur) {
            const v = (f.prediction - reference.valeur) / reference.valeur * 100;
            variation = { valeur: v, libelle: reference.libelle };
        }

        const ligne = creerElement(`
            <div class="prevision-row">
                <span class="prevision-mois">${echapperHTML(formaterMois(f.date))}</span>
                <span class="prevision-valeur">${formaterEntier(f.prediction)} unités</span>
                ${variation ? `
                <span class="prevision-var ${variation.valeur >= 0 ? "up" : "down"}">
                    ${variation.valeur >= 0 ? "▲" : "▼"} ${nf.format(Math.abs(variation.valeur))} %
                    <small>par rapport à ${echapperHTML(variation.libelle)}</small>
                </span>` : ""}
            </div>
        `);
        nextForecast.appendChild(ligne);
    });

    // Message contextuel : comparaison calculée entre deux mois estimés
    if (previsions.length >= 2) {
        const actuel = previsions[0];
        const suivant = previsions[1];
        const delta = suivant.prediction - actuel.prediction;
        if (delta > 0) {
            forecastMessage.textContent =
                `Les ventes estimées pour ${formaterMoisMin(suivant.date)} `
                + `sont supérieures à celles d'${formaterMoisMin(actuel.date)}.`;
        } else if (delta < 0) {
            forecastMessage.textContent =
                `Les ventes estimées pour ${formaterMoisMin(suivant.date)} `
                + `sont inférieures à celles d'${formaterMoisMin(actuel.date)}.`;
        } else {
            forecastMessage.textContent =
                `Des ventes estimées stables sont attendues `
                + `pour ${formaterMoisMin(suivant.date)} et ${formaterMoisMin(actuel.date)}.`;
        }
        forecastMessage.hidden = false;
    }
}

/* ---------- Information de mise à jour ---------- */
function renderFooter(data) {
    const max = data.date_max_donnees;
    if (max) {
        const d = new Date(max + "T00:00:00");
        const date = d.toLocaleDateString("fr-FR", {
            day: "numeric", month: "long", year: "numeric"
        });
        pageFooterText.textContent =
            `Ventes enregistrées jusqu'au ${date}. Estimations recalculées à chaque consultation.`;
    } else {
        pageFooterText.textContent =
            "Estimations recalculées à chaque consultation à partir des ventes enregistrées.";
    }
}

/* ---------- Graphique principal ---------- */
let forecastChart = null;

const COULEUR_VERTE = "#2fd08b";
const COULEUR_BLEUE = "#4c8dff";

/* Abréviations de mois (axes lisibles : « Jan 2023 », « Juil 2023 ») */
const MOIS_ABREVIES = {
    1: "Jan", 2: "Fév", 3: "Mar", 4: "Avr", 5: "Mai", 6: "Juin",
    7: "Juil", 8: "Août", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Déc"
};

function lirePalette() {
    return (window.ThemeManager && window.ThemeManager.getPalette())
        ? window.ThemeManager.getPalette()
        : { text2: "#a7b1c7", text3: "#6b7690" };
}

/* ---------------------------------------------------------------
   Séparation passé / futur : une ligne verticale est tracée entre
   la dernière donnée enregistrée et la première estimation, avec le
   label « Dernières données disponibles ». Position 100 % calculée
   depuis les données (aucune date en dur) ; les couleurs suivent le
   thème (le ThemeManager déclenche un update au changement).
   --------------------------------------------------------------- */
const pluginSeparation = {
    id: "separation-passe-futur",
    _nbReel: 0,
    afterDraw(chart) {
        const nbReel = this._nbReel;

        if (!nbReel || nbReel <= 0 || nbReel >= chart.data.labels.length) {
            return; // rien à séparer (pas de prévisions à droite)
        }

        const xScale = chart.scales.x;
        const yScale = chart.scales.y;
        if (!xScale || !yScale) return;

        const x = (xScale.getPixelForValue(nbReel - 1)
                   + xScale.getPixelForValue(nbReel)) / 2;
        const palette = lirePalette();

        const ctx = chart.ctx;
        const zone = chart.chartArea;
        ctx.save();
        ctx.setLineDash([6, 5]);
        ctx.strokeStyle = palette.text3;
        ctx.globalAlpha = 0.55;
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.moveTo(x, zone.top);
        ctx.lineTo(x, zone.bottom);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.globalAlpha = 1;

        const libelle = "Dernières données disponibles";
        ctx.font = "600 10px Inter, system-ui, sans-serif";
        ctx.fillStyle = palette.text2;
        ctx.textBaseline = "top";
        const largeurTexte = ctx.measureText(libelle).width;
        const marge = 7;
        const aDroite = x + largeurTexte + marge * 2 <= zone.right;
        ctx.textAlign = aDroite ? "left" : "right";
        const px = aDroite ? x + 6 : x - 6;
        ctx.fillText(libelle, Math.max(zone.left, Math.min(px, zone.right - largeurTexte)),
                     zone.top + 6);
        ctx.restore();
    }
};

const TICKS_DATES = {
    autoSkip: true,
    maxRotation: 0,
    minRotation: 0,
    callback(valeur) {
        const libelle = this.getLabelForValue(valeur);
        const morceaux = String(libelle || "").split("-");
        if (morceaux.length < 2 || morceaux[0].length !== 4) {
            return libelle;
        }
        const abreviation = MOIS_ABREVIES[parseInt(morceaux[1], 10)];
        return abreviation ? `${abreviation} ${morceaux[0]}` : libelle;
    },
    afterBuildTicks(axis) {
        // Ne garder que les mois d'ouverture de semestre (Jan / Juil) :
        // l'axe reste lisible sans afficher les 40+ mois. En cas d'historique
        // très long, la liste est réduite (janviers puis un sur deux).
        const tous = axis.ticks || [];
        const candidats = tous.filter((t) => {
            const libelle = axis.chart.data.labels[t.value];
            const mois = libelle ? parseInt(String(libelle).slice(5, 7), 10) : 0;
            return mois === 1 || mois === 7;
        });
        let gardes = candidats;
        if (gardes.length > 8) {
            gardes = gardes.filter((t) => {
                const libelle = axis.chart.data.labels[t.value] || "";
                return libelle.slice(5, 7) === "01";
            });
        }
        if (gardes.length > 8) {
            gardes = gardes.filter((_, i) => i % 2 === 0);
        }
        if (gardes.length >= 2) {
            axis.ticks = gardes;
        } else if (tous.length > 2) {
            axis.ticks = [tous[0], tous[tous.length - 1]];
        }
    }
};

function renderChart(evolution) {
    if (forecastChart) {
        forecastChart.destroy();
        forecastChart = null;
    }

    const historique = evolution.historique;
    const previsions = evolution.previsions;

    pluginSeparation._nbReel = historique.length;

    /* ---------------------------------------------------------------
       Construction des séries : chaque point porte SA date.
       - Série 1 (historique) : { date, valeur } depuis les ventes réelles.
       - Série 2 (prévisions) : { date, prediction, lower, upper } depuis
         les prévisions. On concatène les deux séries dans l'ordre ;
         on n'injecte JAMAIS une prévision sur une date historique.
       --------------------------------------------------------------- */
    const historiqueData = (historique || []).map((h) => ({
        date: h.date,
        valeur: h.valeur,
    }));
    const forecastData = (previsions || []).map((p) => ({
        date: p.date,
        prediction: p.prediction,
        lower: p.lower,
        upper: p.upper,
    }));

    const labels = historiqueData
        .map((h) => h.date)
        .concat(forecastData.map((f) => f.date));

    /* Map date -> prévision : chaque prévision est placée par SA date.
       Chart.js aligne data[i] sur labels[i] par INDEX : un tableau court
       serait dessiné sur les premiers labels (2023-01...). On construit
       donc des tableaux de MÊME longueur que labels, avec null partout
       sauf aux positions des prévisions. */
    const prevByDate = {};
    forecastData.forEach((f) => {
        prevByDate[f.date] = f;
    });

    const valeursHisto = historiqueData.map((h) => h.valeur);
    const valeursPrev = labels.map((d) => (prevByDate[d] ? prevByDate[d].prediction : null));
    const intervales = labels.map((d) => (prevByDate[d] ? [prevByDate[d].lower, prevByDate[d].upper] : null));

    /* Validation dans la console : la première prévision doit venir
       STRICTEMENT après la dernière donnée réelle. */
    if (historiqueData.length && forecastData.length) {
        const derniereReelle = historiqueData[historiqueData.length - 1].date;
        const premieresPrevs = forecastData.map((f) => f.date).join(", ");
        const ordreOk = derniereReelle < forecastData[0].date;
        console.info(
            `[Graphique] Dernière donnée réelle : ${derniereReelle} | ` +
            `Prévisions : ${premieresPrevs} | ` +
            `Positionnement correct : ${ordreOk ? "OUI" : "NON"}`
        );
    }

    const palette = lirePalette();

    /* --- Message de contexte (dates et horizon 100 % dynamiques) --- */
    const contexte = document.getElementById("chart-context");
    const explication = document.getElementById("chart-explanation");

    if (historique.length) {
        const debut = formaterMois(historique[0].date + "-01");
        const fin = formaterMois(historique[historique.length - 1].date + "-01");
        contexte.textContent = `Les ventes ont été suivies de ${debut} à ${fin}.`;
        if (previsions.length) {
            const nb = previsions.length;
            contexte.textContent += nb === 1
                ? " L'estimation couvre le mois à venir."
                : ` L'estimation couvre les ${nb} prochains mois.`;
        }
        contexte.hidden = false;

        if (previsions.length) {
            explication.textContent =
                "À gauche, vous voyez les ventes déjà enregistrées. " +
                "À droite, vous voyez l'évolution estimée pour les prochains mois.";
        } else {
            explication.textContent = "Ce graphique montre les ventes déjà enregistrées.";
        }
        explication.hidden = false;
    } else {
        contexte.hidden = true;
        explication.hidden = true;
    }

    forecastChart = new Chart(chartCanvas, {
        type: "line",
        data: {
            labels: labels,
            datasets: [
                {
                    label: "Ventes enregistrées",
                    data: valeursHisto,
                    borderColor: COULEUR_VERTE,
                    backgroundColor: COULEUR_VERTE,
                    pointRadius: 2,
                    pointHoverRadius: 5,
                    borderWidth: 2,
                    tension: 0.3,
                    order: 3
                },
                {
                    type: "bar",
                    label: "Fourchette estimée",
                    data: intervales,
                    backgroundColor: "rgba(76, 141, 255, 0.14)",
                    borderColor: "rgba(76, 141, 255, 0.35)",
                    borderWidth: 1,
                    borderRadius: 6,
                    barPercentage: 0.55,
                    categoryPercentage: 0.8,
                    order: 2
                },
                {
                    label: "Ventes estimées",
                    data: valeursPrev,
                    borderColor: COULEUR_BLEUE,
                    backgroundColor: COULEUR_BLEUE,
                    pointBackgroundColor: COULEUR_BLEUE,
                    pointBorderColor: "#ffffff",
                    pointBorderWidth: 1.5,
                    pointRadius: 4,
                    pointHoverRadius: 6,
                    borderWidth: 2.5,
                    tension: 0.3,
                    order: 1
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: { mode: "index", intersect: false },
            scales: {
                x: {
                    offset: true,
                    grid: { display: false },
                    ticks: TICKS_DATES
                },
                y: {
                    beginAtZero: false,
                    ticks: {
                        color: palette.text3,
                        callback: (v) => nf.format(Number(v))
                    }
                }
            },
            plugins: {
                legend: {
                    position: "bottom",
                    labels: { usePointStyle: true, boxWidth: 8, boxHeight: 8 }
                },
                tooltip: {
                    callbacks: {
                        title: (items) => {
                            const libelle = items[0] ? items[0].label : "";
                            if (/^\d{4}-\d{2}(-\d{2})?$/.test(libelle)) {
                                return formaterMois(libelle);
                            }
                            return libelle;
                        },
                        label: (ctx) => {
                            const raw = ctx.raw;
                            const valeur = Array.isArray(raw)
                                ? `${nf.format(Math.round(raw[0]))} — ${nf.format(Math.round(raw[1]))}`
                                : nf.format(Math.round(raw));
                            return ` ${ctx.dataset.label} : ${valeur} unités`;
                        },
                        afterBody: (items) => {
                            if (items.some((i) => i.datasetIndex === 1)) {
                                return ["Cette zone indique une plage possible autour de l'estimation."];
                            }
                            return undefined;
                        }
                    }
                },
                separation: {
                    // Position de la séparation passée au plugin dans
                    // pluginSeparation._nbReel (recalculée à chaque rendu).
                }
            }
        },
        plugins: [pluginSeparation]
    });
}

/* ---------- Rendu global ---------- */
let derniereDonnees = null;

function renderAll(data) {
    derniereDonnees = data;
    renderHero(data);
    renderCartes(data);
    renderSurveiller(data);
    renderSaison(data);
    renderPrevisions(data);
    renderChart(data.evolution);
    renderFooter(data);
    showState("content");
}

/* ---------- Chargement ---------- */
async function loadPredictions() {
    showState("loading");

    try {
        const data = await fetchJSON("/api/predictions/overview");
        renderAll(data);
    } catch (error) {
        console.error("Erreur Prédictions :", error);
        errorMessage.textContent = "Impossible de charger les prévisions actuellement.";
        showState("error");
    }
}

retryBtn.addEventListener("click", loadPredictions);

/* ---------- Topbar (date, déconnexion) ---------- */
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
    loadPredictions();
});