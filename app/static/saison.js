/* =====================================================================
   Demande selon la saison — Assistant IA Pharmacie
   Page détaillée (route /predictions/saison) pilotée EXCLUSIVEMENT par
   l'API /api/predictions/overview → saison_actuelle + demande_saisonniere.

   Les catégories, produits, niveaux de demande et classements sont
   calculés par seasonal_analysis à partir des ventes réelles : aucune
   valeur n'est écrite en dur ici.

   Si les données ne montrent pas de hausse claire, la page affiche un
   message simple (aucune tendance saisonnière claire).
   ===================================================================== */

"use strict";

/* ---------- Références DOM ---------- */
const stateLoading = document.getElementById("state-loading");
const stateError = document.getElementById("state-error");
const stateNone = document.getElementById("state-none");
const errorMessage = document.getElementById("error-message");
const retryBtn = document.getElementById("retry-btn");
const content = document.getElementById("saison-content");

const pageTitle = document.getElementById("page-title");
const pageSubtitle = document.getElementById("page-subtitle");
const categoriesList = document.getElementById("saison-categories");
const produitsList = document.getElementById("saison-produits");
const saisonInfo = document.getElementById("saison-info");

const currentDateEl = document.getElementById("current-date");
const logoutBtn = document.getElementById("logout-btn");

/* ---------- Utilitaires ---------- */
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
    stateNone.hidden = nom !== "none";
    content.hidden = nom !== "content";
}

/* ---------- Titre : « Demande pendant l'été » (article selon la saison) ---------- */
const ARTICLES_SAISON = {
    "hiver": "l'hiver",
    "printemps": "le printemps",
    "ete": "l'été",
    "automne": "l'automne"
};

/* ---------- Rendu ---------- */
/* Niveau de demande : libellé simple (fonction partagée dans theme.js),
   aucun pourcentage ni coefficient affiché. */
function renderCategories(categories) {
    categoriesList.textContent = "";

    if (!categories.length) {
        categoriesList.innerHTML = `<div class="list-empty">Aucune catégorie en hausse marquée (données réelles).</div>`;
        return;
    }

    categories.forEach((c, index) => {
        const niveau = ThemeManager.niveauDemande(c.ratio);

        categoriesList.appendChild(creerElement(`
            <li class="saison-row">
                <span class="saison-rank">${index + 1}</span>
                <div class="saison-row-main">
                    <strong>${echapperHTML(c.categorie)}</strong>
                    <span class="saison-level ${niveau.classe}">${niveau.texte}</span>
                </div>
            </li>
        `));
    });
}

function renderProduits(produits) {
    produitsList.textContent = "";

    if (!produits.length) {
        produitsList.innerHTML = `<div class="list-empty">Aucun produit en hausse marquée (données réelles).</div>`;
        return;
    }

    produits.forEach((p, index) => {
        const niveau = ThemeManager.niveauDemande(p.ratio);

        produitsList.appendChild(creerElement(`
            <li class="saison-row">
                <span class="saison-rank">${index + 1}</span>
                <div class="saison-row-main">
                    <strong>${echapperHTML(p.nom)}</strong>
                    <span class="saison-level ${niveau.classe}">${niveau.texte}</span>
                </div>
            </li>
        `));
    });
}

/* ---------- Icône de saison (aucun emoji : icônes Bootstrap) ---------- */
const ICONES_SAISONS = {
    ete: "bi-sun",
    hiver: "bi-snow",
    printemps: "bi-flower1",
    automne: "bi-cloud-haze"
};

function renderAll(data) {
    const saison = data.saison_actuelle;
    const demande = data.demande_saisonniere;

    const iconeSaison = ICONES_SAISONS[saison.cle] || "bi-cloud-sun";
    pageTitle.innerHTML =
        `<i class="bi ${iconeSaison} heading-icon"></i>Demande pendant ` +
        echapperHTML(ARTICLES_SAISON[saison.cle] || saison.nom.toLowerCase());
    pageSubtitle.textContent =
        `${saison.mois.join(", ")} — catégories et produits dont la demande ` +
        `mesurée est supérieure à la moyenne générale.`;

    renderCategories(demande.categories || []);
    renderProduits(demande.produits || []);

    saisonInfo.textContent =
        "Les niveaux de demande sont calculés à partir des ventes réelles " +
        "de la saison, comparées à la moyenne générale de chaque produit.";

    showState("content");
}

/* ---------- Chargement ---------- */
async function loadSaison() {
    showState("loading");

    try {
        const data = await fetchJSON("/api/predictions/overview");
        const demande = data.demande_saisonniere;
        const aDesDonnees = (demande.categories && demande.categories.length)
            || (demande.produits && demande.produits.length);

        if (!aDesDonnees) {
            showState("none");
            return;
        }

        renderAll(data);
    } catch (error) {
        console.error("Erreur Demande selon la saison :", error);
        errorMessage.textContent = "Impossible de charger la demande saisonnière actuellement.";
        showState("error");
    }
}

retryBtn.addEventListener("click", loadSaison);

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
    loadSaison();
});