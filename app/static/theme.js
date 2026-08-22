/* =====================================================================
   Theme Manager centralisé — Assistant IA Pharmacie
   ---------------------------------------------------------------------
   - 2 modes : dark (lune), light (soleil)
   - Persistance : localStorage (clé "ia-pharmacie-theme")
   - Le thème actif est appliqué via l'attribut data-theme sur <html>
     (les surcharges CSS vivent dans theme.css)
   - Aucun rechargement de page : application instantanée
   - Le sélecteur est injecté dans la topbar (.topbar-right) sur TOUTES
     les pages, y compris les futures pages — aucune duplication de code
   - Les graphiques Chart.js sont recolorés automatiquement (plugin global)
   - Événement "themechange" pour le reste de l'application
   ===================================================================== */
(function () {
    "use strict";

    const STORAGE_KEY = "ia-pharmacie-theme";
    const MODES = ["dark", "light"];

    /* ---------------- Sidebar : état global ouvert/fermé ----------------
       Appliqué IMMÉDIATEMENT (theme.js est chargé dans <head>) : aucun
       flash au chargement. L'attribut data-sidebar sur <html> est l'état
       unique (open / collapsed) qui pilote la sidebar, le contenu
       principal et le header via --sidebar-w (dashboard.css). */
    var SIDEBAR_KEY = "ia-pharmacie-sidebar";

    function etatSidebarMemorise() {
        try {
            return window.localStorage.getItem(SIDEBAR_KEY) === "collapsed";
        } catch (e) {
            return false;
        }
    }

    function appliquerEtatSidebar(repliee) {
        document.documentElement.setAttribute(
            "data-sidebar", repliee ? "collapsed" : "open");
        try {
            window.localStorage.setItem(
                SIDEBAR_KEY, repliee ? "collapsed" : "open");
        } catch (e) {}
        return repliee;
    }

    appliquerEtatSidebar(etatSidebarMemorise());

    const LABELS = { dark: "Mode sombre", light: "Mode clair" };
    const ICONS = { dark: "bi-moon-stars-fill", light: "bi-sun-fill" };
    const TITLES = { dark: "Mode sombre", light: "Mode clair" };

    /* Palette renvoyée aux graphiques Chart.js (axes, grilles, tooltips) */
    const PALETTES = {
        dark: {
            text: "#eef1f8",
            text2: "#a7b1c7",
            text3: "#6b7690",
            grid: "rgba(255, 255, 255, 0.06)",
            tooltipBg: "#111a2b",
            tooltipBorder: "rgba(255, 255, 255, 0.1)",
            donutBorder: "#0b101d"
        },
        light: {
            text: "#182236",
            text2: "#46536e",
            text3: "#7c8aa6",
            grid: "rgba(24, 34, 54, 0.08)",
            tooltipBg: "#ffffff",
            tooltipBorder: "rgba(24, 34, 54, 0.12)",
            donutBorder: "#ffffff"
        }
    };

    /* ---------------- Lecture / écriture ---------------- */

    function readStored() {
        try {
            const v = localStorage.getItem(STORAGE_KEY);
            return MODES.indexOf(v) !== -1 ? v : "dark";
        } catch (e) {
            return "dark";
        }
    }

    let mode = readStored();

    function setMode(m) {
        if (MODES.indexOf(m) === -1) m = "dark";
        mode = m;
        try { localStorage.setItem(STORAGE_KEY, m); } catch (e) { /* stockage indisponible */ }
        apply();
        refreshSelectorState();
    }

    /* ---------------- Application du thème ---------------- */

    function apply() {
        document.documentElement.setAttribute("data-theme", mode);

        const meta = document.querySelector('meta[name="color-scheme"]');
        if (meta) meta.setAttribute("content", mode);

        // Les graphiques existants sont redessinés avec la nouvelle palette
        recolorCharts();

        document.dispatchEvent(new CustomEvent("themechange", {
            detail: { mode: mode, theme: mode }
        }));
    }

    /* ---------------- Graphiques Chart.js (recoloration) ---------------- */

    function applyPaletteToChart(chart) {
        const p = PALETTES[mode];

        if (chart.options.scales) {
            Object.keys(chart.options.scales).forEach(function (key) {
                const scale = chart.options.scales[key];
                if (scale.ticks) scale.ticks.color = p.text3;
                if (scale.grid) scale.grid.color = p.grid;
            });
        }

        if (chart.options.plugins) {
            const legend = chart.options.plugins.legend;
            if (legend && legend.labels) legend.labels.color = p.text2;

            const tooltip = chart.options.plugins.tooltip;
            if (tooltip) {
                tooltip.backgroundColor = p.tooltipBg;
                tooltip.titleColor = p.text;
                tooltip.bodyColor = p.text2;
                if (typeof tooltip.borderColor === "string") tooltip.borderColor = p.tooltipBorder;
            }
        }

        const type = chart.config && chart.config.type;
        if (type === "doughnut" || type === "pie") {
            (chart.data.datasets || []).forEach(function (ds) {
                if (ds.borderColor && typeof ds.borderColor === "string") ds.borderColor = p.donutBorder;
            });
        }
    }

    function recolorCharts() {
        if (!window.Chart || !window.Chart.instances) return;
        Object.keys(window.Chart.instances).forEach(function (key) {
            window.Chart.instances[key].update();
        });
    }

    function registerChartTheme() {
        if (!window.Chart || window.Chart.__iapharmaTheme) return;
        window.Chart.__iapharmaTheme = true;
        window.Chart.register({
            id: "iapharma-theme",
            beforeUpdate: function (chart) { applyPaletteToChart(chart); }
        });
    }

    /* ---------------- Sélecteur dans la topbar ---------------- */

    function buildSelector() {
        const el = document.createElement("div");
        el.className = "dropdown theme-dropdown";
        el.id = "theme-dropdown";

        let html =
            '<button type="button" class="icon-btn" id="theme-toggle" title="Changer de thème" aria-haspopup="true" aria-expanded="false">' +
            '<i class="bi" id="theme-icon"></i>' +
            '</button>' +
            '<div class="dropdown-menu dropdown-menu-end theme-menu" aria-labelledby="theme-toggle">' +
            '<div class="theme-head">Apparence</div>';

        MODES.forEach(function (m) {
            html +=
                '<button type="button" class="theme-option" data-mode="' + m + '" role="menuitemradio" aria-checked="false">' +
                '<span class="theme-opt-icon"><i class="bi ' + ICONS[m] + '"></i></span>' +
                '<span>' + LABELS[m] + '</span>' +
                '<i class="bi bi-check2 theme-opt-check"></i>' +
                '</button>';
        });

        html += '</div>';
        el.innerHTML = html;
        return el;
    }

    function refreshSelectorState() {
        const root = document.getElementById("theme-dropdown");
        if (!root) return;

        const icon = root.querySelector("#theme-icon");
        if (icon) {
            icon.className = "bi " + ICONS[mode];
            icon.parentElement.title = TITLES[mode];
        }

        root.querySelectorAll(".theme-option").forEach(function (opt) {
            const active = opt.getAttribute("data-mode") === mode;
            opt.classList.toggle("active", active);
            opt.setAttribute("aria-checked", String(active));
        });
    }

    function injectSelector() {
        if (document.getElementById("theme-dropdown")) return;
        const target = document.querySelector(".topbar-right");
        if (!target) return;

        const el = buildSelector();
        // Place le sélecteur juste avant le menu des notifications
        const notif = target.querySelector(".dropdown");
        target.insertBefore(el, notif || target.firstChild);

        const toggle = el.querySelector("#theme-toggle");
        const menu = el.querySelector(".theme-menu");

        toggle.addEventListener("click", function (e) {
            e.stopPropagation();
            const open = menu.classList.toggle("show");
            toggle.setAttribute("aria-expanded", String(open));
            toggle.classList.toggle("active", open);
        });

        document.addEventListener("click", function (e) {
            if (!el.contains(e.target)) {
                menu.classList.remove("show");
                toggle.setAttribute("aria-expanded", "false");
                toggle.classList.remove("active");
            }
        });

        el.querySelectorAll(".theme-option").forEach(function (opt) {
            opt.addEventListener("click", function () {
                setMode(opt.getAttribute("data-mode"));
                menu.classList.remove("show");
                toggle.setAttribute("aria-expanded", "false");
                toggle.classList.remove("active");
            });
        });

        refreshSelectorState();
    }

    /* ---------------- Sidebar : un seul état global ----------------
       Attribut data-sidebar sur <html> : "open" ou "collapsed".
       Ce même état pilote la largeur de la sidebar, le décalage du
       contenu principal et l'alignement du header (variable
       --sidebar-w dans dashboard.css). Aucun autre système.
       - ≤ 991 px : tiroir mobile avec overlay (hamburger) ;
       - > 991 px : rail d'icônes ouvrable/fermable (chevrons). */
    function initSidebar() {
        var sidebar = document.getElementById("sidebar");
        if (!sidebar) return;

        var overlay = document.getElementById("sidebar-overlay");
        var toggle = document.getElementById("menu-toggle");

        var mq = null;
        var isMobile = false;
        if (typeof window !== "undefined" && typeof window.matchMedia === "function") {
            mq = window.matchMedia("(max-width: 991px)");
            isMobile = mq.matches;
        }

        function estRepliee() {
            return document.documentElement.getAttribute("data-sidebar") === "collapsed";
        }

        function definirRepli(actif) {
            appliquerEtatSidebar(actif);
            if (toggle) {
                toggle.setAttribute("aria-expanded", String(!actif));
            }
        }

        function closeDrawer() {
            sidebar.classList.remove("open");
            if (overlay) overlay.classList.remove("show");
        }

        function openDrawer() {
            sidebar.classList.add("open");
            if (overlay) overlay.classList.add("show");
        }

        function onToggle() {
            if (isMobile) {
                sidebar.classList.contains("open") ? closeDrawer() : openDrawer();
            } else {
                definirRepli(!estRepliee());
            }
        }

        if (toggle) toggle.addEventListener("click", onToggle);
        if (overlay) overlay.addEventListener("click", closeDrawer);

        // Un clic sur un lien du menu referme le tiroir (mobile)
        sidebar.querySelectorAll(".sidebar-nav .nav-link").forEach(function (link) {
            link.addEventListener("click", function () {
                if (isMobile) closeDrawer();
            });
            if (!link.getAttribute("title")) {
                link.setAttribute("title", (link.textContent || "").trim());
            }
        });

        // Passage desktop / mobile : le tiroir se referme ; l'état global
        // (data-sidebar) est conservé tel quel et repris au retour desktop.
        // L'icône du bouton est rendue par le CSS depuis data-sidebar :
        // elle change instantanément, sans JS, sans animation.
        if (mq && typeof mq.addEventListener === "function") {
            mq.addEventListener("change", function (e) {
                isMobile = e.matches;
                if (!isMobile) closeDrawer();
            });
        }

        /* --- Recalcul automatique du contenu quand sa largeur change ---
           Le repli/ouverture de la sidebar anime la largeur de .main
           (margin-left via --sidebar-w). Un ResizeObserver sur .main
           redimensionne tous les graphiques Chart.js à chaque variation
           effective de largeur — pendant ET après la transition — sans
           setTimeout ni rechargement de page. Le tiroir mobile, lui,
           recouvre le contenu sans changer sa largeur : aucun recalcul
           parasite. */
        var main = document.querySelector(".main");
        var derniereLargeur = null;

        function redimensionnerContenu() {
            if (window.Chart && window.Chart.instances) {
                Object.keys(window.Chart.instances).forEach(function (cle) {
                    try { window.Chart.instances[cle].resize(); }
                    catch (e) { /* instance déjà détruite */ }
                });
            }
            /* Événement pour tout autre widget dépendant de la largeur */
            document.dispatchEvent(new CustomEvent("layoutchange"));
        }

        function siLargeurChangee() {
            if (!main) return;
            var largeur = main.clientWidth;
            if (largeur === derniereLargeur) return;
            derniereLargeur = largeur;
            redimensionnerContenu();
        }

        if (main && typeof ResizeObserver === "function") {
            new ResizeObserver(siLargeurChangee).observe(main);
        } else if (main) {
            /* Repli très vieux navigateurs : événement CSS de fin de
               transition, toujours sans setTimeout ni refresh. */
            main.addEventListener("transitionend", siLargeurChangee);
        }
        siLargeurChangee();
    }

    /* ---------------- Niveau de demande saisonnière (affichage) ----------------

       Ratio = moyenne de la saison / moyenne générale (calcul interne,
       jamais affiché tel quel). L'interface ne montre que le libellé :
       aucun pourcentage, aucun « ×1,95 », aucun « vs moyenne ». */

    var SEUIL_FAIBLE = 0.85;
    var SEUIL_HAUSSE = 1.15;
    var SEUIL_ELEVEE = 1.5;
    var SEUIL_TRES_ELEVEE = 2.0;

    function niveauDemandeSaison(ratio) {
        var r = Number(ratio);
        if (r <= SEUIL_FAIBLE) return { texte: "Demande faible", classe: "down" };
        if (r < SEUIL_HAUSSE) return { texte: "Demande habituelle", classe: "flat" };
        if (r < SEUIL_ELEVEE) {
            return { texte: "Demande supérieure à la moyenne", classe: "up" };
        }
        if (r < SEUIL_TRES_ELEVEE) return { texte: "Demande élevée", classe: "high" };
        return { texte: "Demande très élevée", classe: "very-high" };
    }

    /* ---------------- Initialisation ---------------- */

    // Exécuté immédiatement (theme.js est chargé dans <head>) :
    // aucun "flash" du thème par défaut avant restauration du choix.
    apply();

    document.addEventListener("DOMContentLoaded", function () {
        injectSelector();
        registerChartTheme();
        initSidebar();
    });

    /* API publique (lecture pour d'autres scripts) */
    window.ThemeManager = {
        getMode: function () { return mode; },
        getTheme: function () { return mode; },
        getPalette: function () { return PALETTES[mode]; },
        setMode: setMode,
        niveauDemande: niveauDemandeSaison,
        /* État global de la sidebar : ouvert / fermé */
        isSidebarOpen: function () {
            return document.documentElement.getAttribute("data-sidebar") !== "collapsed";
        },
        setSidebarOpen: function (ouvert) {
            appliquerEtatSidebar(!ouvert);
        }
    };
})();

/* =====================================================================
   MODULE PROFIL — Assistant IA Pharmacie
   ---------------------------------------------------------------------
   - Rend la carte utilisateur (sidebar) cliquable sur TOUTES les pages
   - Injecte une modale Bootstrap unique : infos personnelles + photo
     + changement de mot de passe
   - Branché sur les API existantes :
       GET  /api/profile
       POST /api/profile          (JSON, ou multipart si photo)
       POST /api/profile/password (JSON)
   - Aucune dépendance nouvelle : Bootstrap + fetch déjà présents
   ===================================================================== */
(function () {
    "use strict";

    function esc(text) {
        var div = document.createElement("div");
        div.textContent = text == null ? "" : String(text);
        return div.innerHTML;
    }

    function injecterStyles() {
        if (document.getElementById("profil-styles")) return;
        var style = document.createElement("style");
        style.id = "profil-styles";
        style.textContent =
            ".user-card{cursor:pointer}" +
            "#profil-modal .modal-content{background:var(--panel,#141b2d);color:var(--text,#e8edf7);border:1px solid var(--border,rgba(255,255,255,.08))}" +
            "#profil-modal .form-control{background:var(--input-bg,#0e1526);border-color:var(--border,rgba(255,255,255,.12));color:var(--text,#e8edf7)}" +
            "#profil-modal .form-control:focus{box-shadow:0 0 0 .2rem rgba(76,141,255,.25)}" +
            "#profil-modal h6{margin-top:1.25rem;padding-bottom:.35rem;border-bottom:1px solid var(--border,rgba(255,255,255,.08))}" +
            "#profil-avatar-preview{width:64px;height:64px;border-radius:50%;object-fit:cover;display:none}" +
            ".profil-msg{font-size:.85rem;min-height:1.2em}";
        document.head.appendChild(style);
    }

    function injecterModale() {
        if (document.getElementById("profil-modal")) return;
        var html =
        '<div class="modal fade" id="profil-modal" tabindex="-1" aria-hidden="true">' +
        '  <div class="modal-dialog modal-dialog-centered">' +
        '    <div class="modal-content">' +
        '      <div class="modal-header">' +
        '        <h5 class="modal-title"><i class="bi bi-person-circle me-2"></i>Mon profil</h5>' +
        '        <button type="button" class="btn-close btn-close-white" data-bs-dismiss="modal" aria-label="Fermer"></button>' +
        '      </div>' +
        '      <div class="modal-body">' +
        '        <div class="d-flex align-items-center gap-3 mb-3">' +
        '          <img id="profil-avatar-preview" alt="Photo de profil" />' +
        '          <div><strong id="profil-role"></strong></div>' +
        '        </div>' +
        '        <form id="profil-form">' +
        '          <div class="mb-2"><label class="form-label">Nom</label>' +
        '            <input class="form-control" id="profil-nom" required /></div>' +
        '          <div class="mb-2"><label class="form-label">Email</label>' +
        '            <input type="email" class="form-control" id="profil-email" required /></div>' +
        '          <div class="mb-2"><label class="form-label">Téléphone</label>' +
        '            <input class="form-control" id="profil-telephone" /></div>' +
        '          <div class="mb-2"><label class="form-label">Photo (JPG/PNG/WEBP/GIF, 2 Mo max)</label>' +
        '            <input type="file" class="form-control" id="profil-photo" accept=".jpg,.jpeg,.png,.webp,.gif" /></div>' +
        '          <p class="profil-msg text-danger mb-0" id="profil-msg"></p>' +
        '          <button class="btn btn-primary mt-2" type="submit" id="profil-save">Enregistrer</button>' +
        '        </form>' +
        '        <h6>Changer le mot de passe</h6>' +
        '        <form id="profil-mdp-form">' +
        '          <div class="mb-2"><label class="form-label">Mot de passe actuel</label>' +
        '            <input type="password" class="form-control" id="mdp-actuel" autocomplete="current-password" required /></div>' +
        '          <div class="mb-2"><label class="form-label">Nouveau mot de passe (6 caractères min.)</label>' +
        '            <input type="password" class="form-control" id="mdp-nouveau" autocomplete="new-password" minlength="6" required /></div>' +
        '          <div class="mb-2"><label class="form-label">Confirmer le nouveau mot de passe</label>' +
        '            <input type="password" class="form-control" id="mdp-confirm" autocomplete="new-password" minlength="6" required /></div>' +
        '          <p class="profil-msg text-danger mb-0" id="mdp-msg"></p>' +
        '          <button class="btn btn-outline-primary mt-2" type="submit" id="mdp-save">Modifier le mot de passe</button>' +
        '        </form>' +
        '      </div>' +
        '    </div>' +
        '  </div>' +
        '</div>';
        document.body.insertAdjacentHTML("beforeend", html);
    }

    function majCarteSidebar(nom, email) {
        var carte = document.querySelector(".user-card");
        if (!carte) return;
        var info = carte.querySelector(".user-info strong");
        var mail = carte.querySelector(".user-info span");
        var avatar = carte.querySelector(".avatar");
        if (info && nom) info.textContent = nom;
        if (mail && email) mail.textContent = email;
        if (avatar && nom) avatar.textContent = nom.charAt(0).toUpperCase();
    }

    function chargerProfil() {
        fetch("/api/profile").then(function (r) { return r.json(); }).then(function (data) {
            if (!data.ok) return;
            var u = data.utilisateur;
            document.getElementById("profil-nom").value = u.nom || "";
            document.getElementById("profil-email").value = u.email || "";
            document.getElementById("profil-telephone").value = u.telephone || "";
            document.getElementById("profil-role").textContent = u.role || "";
            var img = document.getElementById("profil-avatar-preview");
            if (u.photo) { img.src = u.photo; img.style.display = "block"; }
            else { img.style.display = "none"; }
        }).catch(function () {});
    }

    function initProfil() {
        var carte = document.querySelector(".user-card");
        if (!carte) return; /* page de connexion : rien à faire */

        injecterStyles();
        injecterModale();

        var modal = new bootstrap.Modal(document.getElementById("profil-modal"));
        carte.addEventListener("click", function () {
            chargerProfil();
            modal.show();
        });

        /* --- Infos personnelles --- */
        document.getElementById("profil-form").addEventListener("submit", function (e) {
            e.preventDefault();
            var msg = document.getElementById("profil-msg");
            var bouton = document.getElementById("profil-save");
            msg.textContent = "";
            msg.className = "profil-msg";
            bouton.disabled = true;

            var fichier = document.getElementById("profil-photo").files[0];
            var requete;
            if (fichier) {
                var fd = new FormData();
                fd.append("nom", document.getElementById("profil-nom").value);
                fd.append("email", document.getElementById("profil-email").value);
                fd.append("telephone", document.getElementById("profil-telephone").value);
                fd.append("photo", fichier);
                requete = fetch("/api/profile", { method: "POST", body: fd });
            } else {
                requete = fetch("/api/profile", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        nom: document.getElementById("profil-nom").value,
                        email: document.getElementById("profil-email").value,
                        telephone: document.getElementById("profil-telephone").value
                    })
                });
            }

            requete.then(function (r) { return r.json().then(function (d) { return { statut: r.status, data: d }; }); })
                .then(function (rep) {
                    bouton.disabled = false;
                    if (rep.statut === 200) {
                        msg.textContent = rep.data.message || "Informations mises à jour.";
                        msg.className = "profil-msg text-success";
                        majCarteSidebar(
                            document.getElementById("profil-nom").value,
                            document.getElementById("profil-email").value);
                        document.getElementById("profil-photo").value = "";
                        chargerProfil();
                    } else {
                        msg.textContent = rep.data.error || "Échec de la mise à jour.";
                        msg.className = "profil-msg text-danger";
                    }
                })
                .catch(function () {
                    bouton.disabled = false;
                    msg.textContent = "Erreur réseau.";
                    msg.className = "profil-msg text-danger";
                });
        });

        /* --- Mot de passe --- */
        document.getElementById("profil-mdp-form").addEventListener("submit", function (e) {
            e.preventDefault();
            var msg = document.getElementById("mdp-msg");
            var bouton = document.getElementById("mdp-save");
            msg.textContent = "";
            msg.className = "profil-msg";
            bouton.disabled = true;

            fetch("/api/profile/password", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    mot_de_passe_actuel: document.getElementById("mdp-actuel").value,
                    nouveau_mot_de_passe: document.getElementById("mdp-nouveau").value,
                    confirmation: document.getElementById("mdp-confirm").value
                })
            }).then(function (r) { return r.json().then(function (d) { return { statut: r.status, data: d }; }); })
                .then(function (rep) {
                    bouton.disabled = false;
                    if (rep.statut === 200) {
                        msg.textContent = rep.data.message || "Mot de passe modifié.";
                        msg.className = "profil-msg text-success";
                        document.getElementById("profil-mdp-form").reset();
                    } else {
                        msg.textContent = rep.data.error || "Échec du changement de mot de passe.";
                        msg.className = "profil-msg text-danger";
                    }
                })
                .catch(function () {
                    bouton.disabled = false;
                    msg.textContent = "Erreur réseau.";
                    msg.className = "profil-msg text-danger";
                });
        });
    }

    document.addEventListener("DOMContentLoaded", initProfil);
})();
