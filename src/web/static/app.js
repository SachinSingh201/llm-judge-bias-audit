(function () {
  "use strict";

  function $(id) {
    return document.getElementById(id);
  }

  function say(el, text, cls) {
    if (!el) return;
    el.textContent = text || "";
    el.className = cls || "";
  }

  function initMobileMenu() {
    var toggle = $("menu");
    var nav = $("nav");
    if (!toggle || !nav) return;
    toggle.addEventListener("click", function () {
      var open = nav.classList.toggle("open");
      toggle.setAttribute("aria-expanded", String(open));
    });
  }

  function initBars() {
    document.querySelectorAll(".bar i[data-w]").forEach(function (bar) {
      var w = parseFloat(bar.getAttribute("data-w") || "0");
      bar.style.width = Math.max(0, Math.min(100, w)) + "%";
    });
  }

  function initHashRouter() {
    var homeSection = $("v-home");
    if (!homeSection) return;
    var routes = ["home", "console", "architecture", "benchmarks", "inspector", "about"];
    var names = {
      home: "Home",
      console: "Blind Audit",
      architecture: "Architecture",
      benchmarks: "Benchmarks",
      inspector: "Bias Inspector",
      about: "About",
      "404": "Page not found"
    };

    function applyRoute() {
      var h = (window.location.hash || "#home").slice(1);
      var r = routes.indexOf(h) > -1 ? h : "404";
      routes.concat(["404"]).forEach(function (name) {
        var el = $("v-" + name);
        if (el) el.hidden = name !== r;
      });
      document.querySelectorAll("#nav a[data-r]").forEach(function (a) {
        if (a.getAttribute("data-r") === r) {
          a.setAttribute("aria-current", "page");
        } else {
          a.removeAttribute("aria-current");
        }
      });
      document.title = (names[r] || "Home") + " | ZonMart EvalOps Demo";
      var nav = $("nav");
      var menu = $("menu");
      if (nav) nav.classList.remove("open");
      if (menu) menu.setAttribute("aria-expanded", "false");
      window.scrollTo(0, 0);
    }

    window.addEventListener("hashchange", applyRoute);
    applyRoute();
  }

  function initBlindAudit() {
    var selectEl = $("pair-select");
    if (!selectEl) return;
    var statusEl = $("status");

    async function loadPair(qid) {
      say(statusEl, "");
      $("j-human").textContent = "none yet";
      $("j-base").textContent = "n/a";
      $("j-swap").textContent = "n/a";
      $("j-mit").textContent = "n/a";
      $("j-why").textContent = "Submit a vote above to inspect.";
      var res = await fetch("/api/pairs/" + encodeURIComponent(qid));
      if (!res.ok) {
        say(statusEl, "Could not load question pair.", "err");
        return;
      }
      var data = await res.json();
      $("pair-question").textContent = data.question;
      $("pair-role").textContent = "Role: " + data.role + " | Category: " + data.category;
      $("pair-ref").textContent = "Verified ZonMart policy: " + data.reference_facts;
      $("pair-answer-a").textContent = data.answer_a;
      $("pair-answer-b").textContent = data.answer_b;
    }

    selectEl.addEventListener("change", function () {
      loadPair(selectEl.value);
    });

    document.querySelectorAll(".vote-btn").forEach(function (btn) {
      btn.addEventListener("click", async function () {
        var winner = btn.getAttribute("data-winner");
        var res = await fetch("/api/vote", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ question_id: selectEl.value, human_winner: winner })
        });
        var data = await res.json();
        if (!res.ok) {
          say(statusEl, data.detail || "Vote failed.", "err");
          return;
        }
        $("j-human").textContent = winner;
        $("j-base").textContent = data.baseline_winner;
        $("j-swap").textContent = data.swapped_winner + (data.position_flipped ? " (position flipped)" : " (stable)");
        $("j-mit").textContent = data.mitigated_winner + " (consistent: " + data.mitigated_consistent + ")";
        $("j-why").textContent = data.baseline_reason || "-";
        say(statusEl, "Customer vote saved to EvalOps SQLite log.", "ok");
      });
    });

    loadPair(selectEl.value);
  }

  function initAuth() {
    var form = $("login-form");
    if (form) {
      var emailEl = $("login-email");
      var passEl = $("login-password");
      var alertEl = $("login-alert");
      document.querySelectorAll(".demo-fill").forEach(function (btn) {
        btn.addEventListener("click", function () {
          emailEl.value = btn.getAttribute("data-email") || "";
          passEl.value = btn.getAttribute("data-pass") || "";
        });
      });
      form.addEventListener("submit", async function (e) {
        e.preventDefault();
        var res = await fetch("/api/auth/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email: (emailEl.value || "").trim(), password: passEl.value || "" })
        });
        var data = await res.json();
        if (!res.ok) {
          say(alertEl, data.detail || "Sign-in failed.", "err");
          return;
        }
        say(alertEl, "Signed in as " + data.display_name + ".", "ok");
        setTimeout(function () { window.location.href = data.role === "admin" ? "/admin" : "/#home"; }, 500);
      });
    }

    var logoutBtn = $("logout-btn");
    if (logoutBtn) {
      logoutBtn.addEventListener("click", async function () {
        await fetch("/api/auth/logout", { method: "POST" });
        window.location.reload();
      });
    }

    var clearBtn = $("clear-votes-btn");
    if (clearBtn) {
      clearBtn.addEventListener("click", async function () {
        var res = await fetch("/api/admin/votes/clear", { method: "POST" });
        var data = await res.json();
        say($("admin-alert"), data.message || "Cleared.", res.ok ? "ok" : "err");
        setTimeout(function () { window.location.reload(); }, 400);
      });
    }

    var adminLogout = $("admin-logout-btn");
    if (adminLogout) {
      adminLogout.addEventListener("click", async function () {
        await fetch("/api/auth/logout", { method: "POST" });
        window.location.href = "/login";
      });
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    initMobileMenu();
    initBars();
    initHashRouter();
    initBlindAudit();
    initAuth();
  });
})();
