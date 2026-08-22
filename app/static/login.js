/* =====================================================================
   Page de connexion — IA Assistant Pharmacie
   - Soumission du formulaire via fetch (JSON) vers POST /login
   - États : chargement (spinner), succès, erreur (alerte + secousse)
   - Basculer la visibilité du mot de passe
   ===================================================================== */

"use strict";

/* ---------- Références DOM ---------- */
const form           = document.getElementById("login-form");
const emailInput     = document.getElementById("login-email");
const passwordInput  = document.getElementById("login-password");
const toggleBtn      = document.getElementById("toggle-password");
const submitBtn      = document.getElementById("login-submit");
const errorEl        = document.getElementById("login-error");
const errorMsg       = document.getElementById("login-error-msg");
const passwordGroup  = document.getElementById("field-password");
const card           = document.getElementById("login-card");

/* ---------- État des champs (icône + bordure quand remplis) ---------- */
function refreshFieldState() {
    const fields = [
        { input: emailInput, group: document.getElementById("field-email") },
        { input: passwordInput, group: passwordGroup },
    ];
    fields.forEach(({ input, group }) => {
        group.classList.toggle("filled", input.value.trim().length > 0);
    });
}

emailInput.addEventListener("input", refreshFieldState);
passwordInput.addEventListener("input", refreshFieldState);

/* ---------- Visibilité du mot de passe ---------- */
let passwordVisible = false;

toggleBtn.addEventListener("click", () => {
    passwordVisible = !passwordVisible;
    passwordInput.type = passwordVisible ? "text" : "password";
    toggleBtn.innerHTML = passwordVisible
        ? '<i class="bi bi-eye-slash"></i>'
        : '<i class="bi bi-eye"></i>';
    toggleBtn.setAttribute("aria-label",
        passwordVisible ? "Masquer le mot de passe" : "Afficher le mot de passe");
});

/* ---------- Message d'erreur (compact, animé, sous le mot de passe) ---------- */
const ERROR_HIDE_MS = 280; // durée de l'animation de sortie (error-out)

function showError(message) {
    errorMsg.textContent = message;

    // Entrée animée (fade + slide), aucun espace réservé au repos
    errorEl.hidden = false;
    errorEl.classList.remove("hiding");
    void errorEl.offsetWidth; // relance l'animation si déjà visible
    errorEl.classList.add("show");

    // Champ mot de passe surligné
    passwordGroup.classList.add("has-error");

    // Secousse de la carte pour signaler l'échec
    card.classList.remove("shake");
    void card.offsetWidth;
    card.classList.add("shake");

    // L'erreur se masque automatiquement après quelques secondes
    clearTimeout(showError._timer);
    showError._timer = setTimeout(hideError, 5000);
}

function hideError() {
    if (errorEl.hidden) return;

    // Sortie animée, puis disparition complète (aucun espace vide laissé)
    errorEl.classList.remove("show");
    errorEl.classList.add("hiding");
    passwordGroup.classList.remove("has-error");

    clearTimeout(hideError._timer);
    hideError._timer = setTimeout(() => {
        errorEl.hidden = true;
        errorEl.classList.remove("hiding");
    }, ERROR_HIDE_MS);
}

// L'erreur se retire dès que l'utilisateur corrige la saisie
emailInput.addEventListener("input", hideError);
passwordInput.addEventListener("input", hideError);

/* ---------- Soumission ---------- */
form.addEventListener("submit", async (event) => {
    event.preventDefault();

    hideError();

    const email = emailInput.value.trim();
    const motDePasse = passwordInput.value;

    if (!email || !motDePasse) {
        showError("Veuillez renseigner votre email et votre mot de passe.");
        return;
    }

    // État chargement
    submitBtn.classList.add("loading");
    submitBtn.setAttribute("aria-busy", "true");
    emailInput.disabled = true;
    passwordInput.disabled = true;

    try {
        const response = await fetch("/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email, mot_de_passe: motDePasse }),
        });

        const data = await response.json();

        if (!response.ok) {
            showError(data.error || "Connexion impossible. Veuillez réessayer.");
            return;
        }

        // Succès : petite confirmation puis redirection
        submitBtn.classList.remove("loading");
        submitBtn.classList.add("success");
        submitBtn.innerHTML = '<span class="submit-label">Bienvenue !</span><i class="bi bi-check2-circle submit-arrow"></i>';

        setTimeout(() => {
            window.location.href = "/";
        }, 450);

    } catch (error) {
        showError("Erreur de connexion au serveur. Veuillez réessayer.");
    } finally {
        if (!submitBtn.classList.contains("success")) {
            submitBtn.classList.remove("loading");
            submitBtn.removeAttribute("aria-busy");
            emailInput.disabled = false;
            passwordInput.disabled = false;
        }
    }
});

/* ---------- Initialisation ---------- */
document.addEventListener("DOMContentLoaded", () => {
    emailInput.focus();
    refreshFieldState();
});
