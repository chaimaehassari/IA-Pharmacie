/* =====================================================================
   Produits à surveiller — Assistant IA Pharmacie
   Page dédiée (route /predictions/stock-risk) pilotée EXCLUSIVEMENT par
   l'API /api/predictions/overview → produits_a_surveiller.

   Les 3 horizons (semaine / 15 jours / 30 jours), les produits, les
   stocks, les demandes et les jours restants proviennent des services
   existants : aucune valeur n'est écrite en dur.

   Le niveau de risque affiché est calculé dynamiquement à partir du
   nombre de jours avant rupture estimé (rupture_jours) :
     - 0 à 1 jour   → CRITIQUE (déjà épuisé ou risque très proche)
     - 2 à 7 jours  → ÉLEVÉ (risque dans les prochains jours)
     - 8 à 15 jours → À SURVEILLER (risque possible, moins urgent)
     - 16 à 30 jours→ NORMAL (pas de risque immédiat)
     - sans date    → ÉLEVÉ (risque signalé cette semaine, stock sous
                      le seuil sans consommation mesurée)
   ===================================================================== */

"use strict";

/* ---------- Références DOM ---------- */
const stateLoading = document.getElementById("state-loading");
const stateError = document.getElementById("state-error");
const stateEmpty = document.getElementById("state-empty");
const errorMessage = document.getElementById("error-message");
const retryBtn = document.getElementById("retry-btn");
const content = document.getElementById("stock-risk-content");

const weekChipText = document.getElementById("week-chip-text");

const currentDateEl = document.getElementById("current-date");
const logoutBtn = document.getElementById("logout-btn");

/* ---------- Groupes d'horizon (structurés comme l'API) ---------- */
const GROUPES = [
    {
        cle: "semaine",
        grid: document.getElementById("grid-semaine"),
        count: document.getElementById("count-semaine")
    },
    {
        cle: "quinze_jours",
        grid: document.getElementById("grid-quinze"),
        count: document.getElementById("count-quinze")
    },
    {
        cle: "trente_jours",
        grid: document.getElementById("grid-trente"),
        count: document.getElementById("count-trente")
    }
];

/* ---------- Utilitaires ---------- */
const nf = new Intl.NumberFormat("fr-FR");

function formaterEntier(valeur) {
    return nf.format(Math.round(Number(valeur)));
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
    content.hidden = nom !== "content";
}

/* ---------- Niveau de risque dynamique ---------- */
/* Chaque niveau possède sa couleur (classe CSS) : le point coloré
   (badge-dot) et le libellé sont rendus sans aucun emoji. */
const NIVEAUX = {
    critique: { cle: "critique", libelle: "CRITIQUE" },
    eleve: { cle: "eleve", libelle: "ÉLEVÉ" },
    surveiller: { cle: "surveiller", libelle: "À SURVEILLER" },
    normal: { cle: "normal", libelle: "NORMAL" }
};

function niveauRisque(produit) {
    const jours = produit.rupture_jours;

    if (jours == null) {
        return NIVEAUX.eleve;
    }
    if (jours <= 1) {
        return NIVEAUX.critique;
    }
    if (jours <= 7) {
        return NIVEAUX.eleve;
    }
    if (jours <= 15) {
        return NIVEAUX.surveiller;
    }
    return NIVEAUX.normal;
}

/* Le produit le plus urgent (rupture la plus proche) apparaît d'abord ;
   les produits sans date (stock sous seuil sans consommation) en dernier. */
function trierParUrgence(produits) {
    return produits.slice().sort((a, b) => {
        const ja = a.rupture_jours == null ? Infinity : a.rupture_jours;
        const jb = b.rupture_jours == null ? Infinity : b.rupture_jours;
        return ja - jb;
    });
}

/* ---------- Rendu ---------- */
function renderHero(data) {
    weekChipText.textContent = data.semaine.libelle;
}

function renderGroupes(data) {
    const surveiller = data.produits_a_surveiller;

    GROUPES.forEach((groupe) => {
        const produits = surveiller[groupe.cle] || [];
        groupe.count.textContent = produits.length;
        groupe.grid.textContent = "";

        if (!produits.length) {
            groupe.grid.innerHTML = `<div class="list-empty">
                <i class="bi bi-check-circle"></i>
                <span>Aucun produit dans cet horizon.</span>
            </div>`;
            return;
        }

        trierParUrgence(produits).forEach((p) => {
            const risque = niveauRisque(p);
            const demande = p.demande_hebdo_estimee != null
                ? `${formaterEntier(p.demande_hebdo_estimee)} unités / semaine`
                : "—";
            const jours = p.rupture_jours != null
                ? p.rupture_jours
                : (p.jours_restants != null ? Math.round(p.jours_restants) : null);
            const texteJours = jours != null
                ? `≈ ${formaterEntier(jours)} jour${jours > 1 ? "s" : ""}`
                : "—";
            const note = p.rupture_text || p.detail || "";

            groupe.grid.appendChild(creerElement(`
                <article class="sr-card sr-card-${echapperHTML(risque.cle)}">
                    <div class="sr-card-top">
                        <div class="sr-card-nom">
                            <strong>${echapperHTML(p.nom)}</strong>
                            <span>${echapperHTML(p.categorie || "—")}</span>
                        </div>
                        <span class="risk-badge risk-badge-${echapperHTML(risque.cle)}">
                            <i class="bi bi-circle-fill badge-dot"></i> ${echapperHTML(risque.libelle)}
                        </span>
                    </div>
                    <div class="sr-card-meta">
                        <div class="sr-meta-item">
                            <span class="sr-meta-label">Stock actuel</span>
                            <span class="sr-meta-value">${formaterEntier(p.stock)}</span>
                        </div>
                        <div class="sr-meta-item">
                            <span class="sr-meta-label">Demande estimée</span>
                            <span class="sr-meta-value">${echapperHTML(demande)}</span>
                        </div>
                        <div class="sr-meta-item">
                            <span class="sr-meta-label">Jours restants</span>
                            <span class="sr-meta-value">${echapperHTML(texteJours)}</span>
                        </div>
                    </div>
                    ${note ? `<p class="sr-card-note">${echapperHTML(note)}</p>` : ""}
                </article>
            `));
        });
    });
}

function renderAll(data) {
    renderHero(data);
    renderGroupes(data);
    showState("content");
}

/* ---------- Chargement ---------- */
async function loadProduits() {
    showState("loading");

    try {
        const data = await fetchJSON("/api/predictions/overview");
        const surveiller = data.produits_a_surveiller;
        const total = surveiller && surveiller.total ? surveiller.total : 0;

        if (!total) {
            showState("empty");
            return;
        }

        renderAll(data);
    } catch (error) {
        console.error("Erreur Produits à surveiller :", error);
        errorMessage.textContent = "Impossible de charger les produits à surveiller actuellement.";
        showState("error");
    }
}

retryBtn.addEventListener("click", loadProduits);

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
    loadProduits();
});