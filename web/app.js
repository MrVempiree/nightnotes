"use strict";

const TOKEN_KEY = "nightnotes-token";
const USER_KEY = "nightnotes-user";

const state = {
  mode: "login", // or "register"
  editingId: null,
};

const $ = (id) => document.getElementById(id);

function token() {
  return localStorage.getItem(TOKEN_KEY);
}

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (token()) headers.Authorization = `Bearer ${token()}`;
  const res = await fetch(path, { ...options, headers });
  let data = {};
  try {
    data = await res.json();
  } catch (_) {
    data = {};
  }
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

function setMode(mode) {
  state.mode = mode;
  $("tab-login").classList.toggle("active", mode === "login");
  $("tab-register").classList.toggle("active", mode === "register");
  $("auth-submit").textContent = mode === "login" ? "Sign in" : "Create account";
  $("auth-password").autocomplete =
    mode === "login" ? "current-password" : "new-password";
  $("auth-error").textContent = "";
}

function showNotesView(username) {
  $("auth-view").classList.add("hidden");
  $("notes-view").classList.remove("hidden");
  $("logout-btn").classList.remove("hidden");
  $("whoami").textContent = username ? `Signed in as ${username}` : "";
}

function showAuthView() {
  $("notes-view").classList.add("hidden");
  $("auth-view").classList.remove("hidden");
  $("logout-btn").classList.add("hidden");
  $("whoami").textContent = "";
}

function formatDate(ts) {
  return new Date(ts * 1000).toLocaleString();
}

function renderNotes(notes) {
  const grid = $("notes-grid");
  grid.innerHTML = "";
  $("empty-state").classList.toggle("hidden", notes.length > 0);
  for (const note of notes) {
    const card = document.createElement("article");
    card.className = "note";

    const title = document.createElement("h3");
    title.textContent = note.title;
    const body = document.createElement("p");
    body.textContent = note.body;
    const meta = document.createElement("div");
    meta.className = "meta";
    meta.textContent = `Updated ${formatDate(note.updated_at)}`;

    const actions = document.createElement("div");
    actions.className = "actions";
    const editBtn = document.createElement("button");
    editBtn.className = "btn small";
    editBtn.type = "button";
    editBtn.textContent = "Edit";
    editBtn.addEventListener("click", () => openEditor(note));
    const delBtn = document.createElement("button");
    delBtn.className = "btn small ghost";
    delBtn.type = "button";
    delBtn.textContent = "Delete";
    delBtn.addEventListener("click", () => deleteNote(note.id));
    actions.append(editBtn, delBtn);

    card.append(title, body, meta, actions);
    grid.appendChild(card);
  }
}

async function loadNotes() {
  const q = $("search").value.trim();
  const path = q ? `/api/notes?q=${encodeURIComponent(q)}` : "/api/notes";
  const data = await api(path);
  renderNotes(data.notes);
}

function openEditor(note) {
  state.editingId = note ? note.id : null;
  $("editor-title").textContent = note ? "Edit note" : "New note";
  $("note-title").value = note ? note.title : "";
  $("note-body").value = note ? note.body : "";
  $("editor-error").textContent = "";
  $("editor").classList.remove("hidden");
  $("note-title").focus();
}

function closeEditor() {
  state.editingId = null;
  $("editor").classList.add("hidden");
}

async function deleteNote(id) {
  if (!window.confirm("Delete this note?")) return;
  await api(`/api/notes/${id}`, { method: "DELETE" });
  await loadNotes();
}

async function init() {
  $("tab-login").addEventListener("click", () => setMode("login"));
  $("tab-register").addEventListener("click", () => setMode("register"));

  $("auth-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    $("auth-error").textContent = "";
    try {
      const data = await api(`/api/${state.mode}`, {
        method: "POST",
        body: JSON.stringify({
          username: $("auth-username").value.trim(),
          password: $("auth-password").value,
        }),
      });
      localStorage.setItem(TOKEN_KEY, data.token);
      localStorage.setItem(USER_KEY, data.username);
      showNotesView(data.username);
      await loadNotes();
    } catch (err) {
      $("auth-error").textContent = err.message;
    }
  });

  $("logout-btn").addEventListener("click", async () => {
    try {
      await api("/api/logout", { method: "POST" });
    } catch (_) {
      /* session already gone */
    }
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    closeEditor();
    showAuthView();
  });

  $("new-note-btn").addEventListener("click", () => openEditor(null));
  $("editor-cancel").addEventListener("click", closeEditor);
  $("editor").addEventListener("submit", async (event) => {
    event.preventDefault();
    $("editor-error").textContent = "";
    const payload = JSON.stringify({
      title: $("note-title").value,
      body: $("note-body").value,
    });
    try {
      if (state.editingId) {
        await api(`/api/notes/${state.editingId}`, { method: "PUT", body: payload });
      } else {
        await api("/api/notes", { method: "POST", body: payload });
      }
      closeEditor();
      await loadNotes();
    } catch (err) {
      $("editor-error").textContent = err.message;
    }
  });

  let searchTimer = null;
  $("search").addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => loadNotes().catch(() => {}), 200);
  });

  if (token()) {
    try {
      const me = await api("/api/me");
      showNotesView(me.username);
      await loadNotes();
      return;
    } catch (_) {
      localStorage.removeItem(TOKEN_KEY);
      localStorage.removeItem(USER_KEY);
    }
  }
  showAuthView();
}

document.addEventListener("DOMContentLoaded", init);
