/* =====================================================================
   Notifications — Assistant IA Pharmacie
   Panneau entièrement dynamique, alimenté par l'API Flask (PostgreSQL).
   Aucune donnée en dur : tout provient de /api/notifications.
   ===================================================================== */

"use strict";

const notifBadge    = document.getElementById("notif-badge");
const notifList     = document.getElementById("notif-list");
const notifMarkRead = document.getElementById("notif-mark-read");

const NOTIF_CONFIG = {
    stock_faible:      { icon: "bi-exclamation-triangle", cls: "notif-danger" },
    peremption:        { icon: "bi-clock-history",        cls: "notif-warning" },
    vente_enregistree: { icon: "bi-cash-coin",            cls: "notif-success" },
    commande_attente:  { icon: "bi-basket",               cls: "notif-info" },
    rupture_predite:   { icon: "bi-activity",             cls: "notif-danger" }
};

const DEFAULT_NOTIF = { icon: "bi-bell", cls: "notif-warning" };

function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
}

// Temps relatif en français ("À l'instant", "Il y a 2 h", "Hier", ...)
function relativeTime(date) {
    const diff = Date.now() - date.getTime();
    if (diff < 60 * 1000) return "À l'instant";

    const minutes = Math.floor(diff / 60000);
    if (minutes < 60) return `Il y a ${minutes} min`;

    const heures = Math.floor(minutes / 60);
    if (heures < 24) return `Il y a ${heures} h`;

    const jours = Math.floor(heures / 24);
    if (jours === 1) return "Hier";
    if (jours < 7) return `Il y a ${jours} j`;

    return date.toLocaleDateString("fr-FR");
}

function setBadge(count) {
    if (!notifBadge) return;
    notifBadge.textContent = count > 99 ? "99+" : String(count);
    if (count > 0) {
        notifBadge.style.display = "inline-grid";
    } else {
        notifBadge.style.display = "none";
    }
}

// Compteur local de non lues (mis à jour immédiatement lors d'un clic)
let currentUnread = 0;

// Cible de redirection pour chaque type de notification.
// source_id est passé en paramètre pour que la page cible
// retrouve et mette en évidence la ressource concernée.
function notifTarget(n) {
    const pages = {
        stock_faible:      "/alerts",
        peremption:        "/expiration",
        commande_attente:  "/commandes",
        vente_enregistree: "/analytics",
        rupture_predite:   "/predictions"
    };
    const page = pages[n.type] || "/alerts";

    // rupture_predite ouvre la vue d'ensemble des prévisions,
    // qui ne consomme pas de paramètre ?id=
    const needsId = n.source_id != null && n.type !== "rupture_predite";

    if (needsId) {
        return `${page}?t=${encodeURIComponent(n.type)}&id=${encodeURIComponent(n.source_id)}`;
    }
    return page;
}

async function markOneRead(id) {
    const payload = JSON.stringify({ id: Number(id) });

    try {
        if (navigator.sendBeacon) {
            // sendBeacon survit à la navigation : le marquage "lu" est
            // toujours enregistré même si la page est quittée aussitôt.
            const blob = new Blob([payload], { type: "application/json" });
            navigator.sendBeacon("/api/notifications/read", blob);
            return;
        }

        await fetch("/api/notifications/read", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: payload,
            keepalive: true
        });
    } catch (error) {
        // La navigation ne doit jamais être bloquée par le marquage.
    }
}

function renderNotifications(notifications) {
    if (!notifList) return;

    if (!notifications.length) {
        notifList.innerHTML = `<div class="notif-empty">Aucune notification.</div>`;
        return;
    }

    notifList.innerHTML = notifications.map((n) => {
        const c = NOTIF_CONFIG[n.type] || DEFAULT_NOTIF;
        const date = new Date(n.created_at.replace(" ", "T"));
        const state = n.is_read ? "read" : "unread";

        return `
            <a class="notif-item ${state}" href="${notifTarget(n)}"
               data-id="${n.id}" data-unread="${n.is_read ? "" : "1"}" title="Ouvrir">
                <span class="notif-icon ${c.cls}"><i class="bi ${c.icon}"></i></span>
                <div class="flex-grow-1">
                    <div class="notif-title">${escapeHtml(n.titre)}</div>
                    <small class="notif-desc">${escapeHtml(n.description)}</small>
                    <small class="notif-time">${relativeTime(date)}</small>
                </div>
            </a>
        `;
    }).join("");

    // Clic : marque la notification comme lue, met le compteur ET la liste à
    // jour immédiatement (aucun rechargement de page nécessaire), puis redirige.
    notifList.querySelectorAll(".notif-item").forEach((el) => {
        el.addEventListener("click", (event) => {
            event.preventDefault();

            if (el.dataset.unread) {
                // Mise à jour UI instantanée : la ligne passe en "lue"
                el.classList.remove("unread");
                el.classList.add("read");
                el.dataset.unread = "";

                currentUnread = Math.max(0, currentUnread - 1);
                setBadge(currentUnread);
            }

            markOneRead(el.dataset.id);
            window.location.href = el.href;
        });
    });
}

async function loadNotifications() {
    try {
        const res = await fetch("/api/notifications");
        const data = await res.json();
        if (!res.ok || data.error) {
            throw new Error(data.error || `HTTP ${res.status}`);
        }
        currentUnread = data.unread;
        setBadge(data.unread);
        renderNotifications(data.notifications);
    } catch (error) {
        console.error("Erreur Notifications :", error);
        if (notifList) {
            notifList.innerHTML =
                `<div class="notif-empty">Impossible de charger les notifications.</div>`;
        }
    }
}

async function markAllRead() {
    try {
        const res = await fetch("/api/notifications/read-all", { method: "POST" });
        const data = await res.json();
        if (!res.ok || data.error) throw new Error(data.error || `HTTP ${res.status}`);
        setBadge(0);
        loadNotifications();
    } catch (error) {
        console.error("Erreur marquage lu :", error);
    }
}

// Le badge et la liste sont rafraîchis à chaque ouverture du menu
// (Bootstrap émet "show.bs.dropdown" sur le bouton déclencheur).
document.querySelectorAll("[data-bs-toggle='dropdown']").forEach((btn) => {
    btn.addEventListener("show.bs.dropdown", loadNotifications);
});

// Rafraîchit aussi quand l'onglet redevient visible (nouvelles notifications reçues).
document.addEventListener("visibilitychange", () => {
    if (!document.hidden) loadNotifications();
});

if (notifMarkRead) {
    notifMarkRead.addEventListener("click", (event) => {
        event.preventDefault();
        markAllRead();
    });
}

if (notifList) {
    loadNotifications();
    setInterval(loadNotifications, 60000);
}