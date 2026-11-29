// Users (users.html, administrator only): everyone with an account in Lists, with what
// they own, and the one thing only this app can do: delete a removed person's data. Adding,
// removing and restoring people is the dashboard's Users page (linked from this page).
// The server refuses all of it to anyone else (403).

const activeEl = document.getElementById("active-users");
const removedEl = document.getElementById("removed-section");
const removedList = document.getElementById("removed-users");

const api = (path, method = "GET") => Global.fetchJSON(`/api/admin/users${path}`, { method });
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

function describe(u) {
  const parts = [`joined ${u.created_at ? new Date(`${u.created_at}Z`).toLocaleDateString() : "before accounts were tracked"}`];
  parts.push(
    u.owned_lists
      ? `owns ${plural(u.owned_lists, "list")} (${plural(u.items, "item")})`
      : "owns no lists"
  );
  if (u.shared_with_them) parts.push(`on ${plural(u.shared_with_them, "shared list")}`);
  if (u.contacts) parts.push(plural(u.contacts, "contact"));
  if (u.categories) parts.push(plural(u.categories, "category").replace("categorys", "categories"));
  return parts.join(" - ");
}

async function act(button, request, success) {
  button.disabled = true;
  try {
    await request();
    Global.showMessage(success, "success");
  } catch (err) {
    Global.showMessage(err.message, "error");
  }
  load();
}

function destroy(u, button) {
  const owned = [];
  if (u.owned_lists) {
    owned.push(`${plural(u.owned_lists, "list")} with ${plural(u.items, "item")}`);
  }
  if (u.contacts) owned.push(plural(u.contacts, "contact"));
  if (u.categories) owned.push(u.categories === 1 ? "1 category" : `${u.categories} categories`);
  let text = owned.length
    ? `Permanently delete ${u.email}'s account data?\n\nThis erases ${owned.join(", ")}.`
    : `Permanently delete ${u.email}'s account data?\n\nThey own nothing, so this only clears their place on other people's lists and the invites they made.`;
  if (u.people_on_their_lists) {
    text += `\n\n${plural(u.people_on_their_lists, "other person").replace("persons", "people")} can see those lists and will lose them too.`;
  }
  text += "\n\nThis can't be undone. Their email stays here as removed.";
  if (!confirm(text)) return;
  act(button, () => api(`/${u.id}`, "DELETE"), `Deleted what ${u.email} owned.`);
}

function card(u) {
  const badges = [];
  if (u.is_admin) badges.push(Global.el("span", { class: "item-badge item-badge-accent", text: "Administrator" }));
  if (u.status === "removed") badges.push(Global.el("span", { class: "item-badge item-badge-muted", text: "Removed" }));
  const title = Global.el("div", {}, [Global.el("strong", { text: u.email + " " }), ...badges]);

  const actions = [];
  if (u.status === "removed") {
    const del = Global.el("button", { type: "button", class: "danger-btn", text: "Delete account data" });
    del.addEventListener("click", () => destroy(u, del));
    actions.push(del);
  }
  return Global.el("div", { class: "request-card" }, [
    Global.el("div", { class: "request-info" }, [title, Global.el("div", { class: "field-hint", text: describe(u) })]),
    Global.el("div", { class: "request-actions" }, actions),
  ]);
}

async function load() {
  let users;
  try {
    users = await Global.withLoading(activeEl, api(""));
  } catch (err) {
    activeEl.replaceChildren(Global.el("p", { class: "field-hint", text: err.message }));
    return;
  }
  const active = users.filter((u) => u.status === "active");
  const removed = users.filter((u) => u.status === "removed");
  activeEl.replaceChildren(
    ...(active.length ? active.map(card) : [Global.el("p", { class: "field-hint", text: "Nobody has access yet." })])
  );
  removedEl.classList.toggle("hidden", removed.length === 0);
  removedList.replaceChildren(...removed.map(card));
}

load();
