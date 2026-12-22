const $ = (id) => document.getElementById(id);
const money = (n) => "₹" + n.toLocaleString("en-IN");
const node = (tag, text) =>
  Object.assign(document.createElement(tag), { textContent: text });
const row = (...parts) => {
  const box = node("div", "");
  box.className = "row";
  box.append(...parts);
  return box;
};
const button = (label, action) =>
  Object.assign(node("button", label), { onclick: action });
let token = sessionStorage.getItem("twiggy"),
  mode,
  busy = false,
  cart,
  dishes = [],
  limit = 8,
  timer;
function notify(message) {
  $("notice").textContent = message;
  $("notice").hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => ($("notice").hidden = true), 4500);
}
function logout() {
  sessionStorage.removeItem("twiggy");
  location.reload();
}
$("logout").onclick = logout;
async function run(task) {
  if (busy) return;
  busy = true;
  document.body.setAttribute("aria-busy", "true");
  try {
    await task();
  } catch (e) {
    notify(e.message);
  } finally {
    busy = false;
    document.body.removeAttribute("aria-busy");
  }
}
async function api(path, data) {
  const response = await fetch("/" + path, {
    method: data === undefined ? "GET" : "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: "Bearer " + (token || ""),
    },
    body: JSON.stringify(data),
  });
  if (response.status === 401 && token) {
    logout();
    throw Error("Session expired");
  }
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw Error(
      typeof error.detail === "string"
        ? error.detail
        : "Request failed. Check your details and retry.",
    );
  }
  return response.json();
}
async function tool(name, params = {}) {
  const result = await api(
    "tools/" + name + "?" + new URLSearchParams(params),
    {},
  );
  if (result.error && !result.confirmation_id) throw Error(result.error);
  return result;
}
function choose(next) {
  mode = next;
  for (const b of $("modes").children)
    b.setAttribute("aria-pressed", b.dataset.mode === mode);
  $("credentials").hidden = $("credentials").disabled = mode === "guest";
  $("prefs").hidden = $("prefs").disabled = mode === "login";
  $("password").autocomplete =
    mode === "login" ? "current-password" : "new-password";
  $("enter").textContent = {
    guest: "Try as guest",
    login: "Sign in",
    signup: "Create account",
  }[mode];
  $("title").textContent = mode === "login" ? "Welcome back" : "Plan your meal";
}
choose("guest");
for (const b of $("modes").children) b.onclick = () => choose(b.dataset.mode);
$("profile").onsubmit = (e) => {
  e.preventDefault();
  run(async () => {
    const prefs = {
      city: $("city").value,
      diet: $("diet").value,
      address: $("addr").value.trim() || "City centre",
      budget: Number($("budget").value),
      allergens: $("avoid")
        .value.split(",")
        .map((s) => s.trim())
        .filter(Boolean),
    };
    const login = {
      username: $("username").value.trim(),
      password: $("password").value,
    };
    $("enter").textContent = "Opening your kitchen…";
    try {
      const r = await api(
        mode === "guest" ? "api/eval/token" : mode,
        mode === "login"
          ? login
          : mode === "guest"
            ? prefs
            : { ...prefs, ...login },
      );
      token = r.token;
      sessionStorage.setItem("twiggy", token);
      $("password").value = "";
      await start();
    } finally {
      choose(mode);
    }
  });
};
function tab(id) {
  for (const b of $("tabs").children) {
    const active = b.dataset.tab === id;
    b.setAttribute("aria-pressed", active);
    $(b.dataset.tab).hidden = !active;
  }
  $("tabs").scrollIntoView({ block: "nearest" });
  if (id === "chat") $("msg").focus();
  if (id === "history") run(refresh);
}
for (const b of $("tabs").children) b.onclick = () => tab(b.dataset.tab);
$("ask").onclick = () => tab("chat");
$("tracking").onclick = () => tab("history");
$("mobileCart").onclick = () => $("cart").scrollIntoView({ block: "start" });
async function start() {
  await refresh();
  const result = await tool("search_restaurants", { max_price: cart.budget });
  dishes = result.restaurants.flatMap((r) =>
    r.dishes.map((d) => ({ ...d, cuisine: r.cuisine, rating: r.rating })),
  );
  for (const c of [...new Set(dishes.map((d) => d.cuisine))].sort())
    $("cuisine").add(new Option(c, c));
  $("welcome").hidden = true;
  $("logout").hidden = $("room").hidden = false;
  tab("explore");
  menu();
  watchOrders();
}
function menu() {
  const q = $("search").value.trim().toLowerCase(),
    c = $("cuisine").value,
    key = $("sort").value;
  const results = dishes.filter(
    (d) =>
      (!c || d.cuisine === c) &&
      [d.restaurant, d.name, d.cuisine].join(" ").toLowerCase().includes(q),
  );
  results.sort((a, b) =>
    key === "rating" ? b.rating - a.rating || a.eta - b.eta : a[key] - b[key],
  );
  $("count").textContent = results.length + " dishes";
  $("menu").replaceChildren();
  if (!results.length)
    $("menu").append(
      node(
        "p",
        "No matches. Try a different search or check your budget and preferences.",
      ),
    );
  for (const d of results.slice(0, limit)) {
    const card = node("article", "");
    card.append(
      row(node("small", d.cuisine), node("strong", "★ " + d.rating)),
      node("h3", d.name),
      node("small", d.restaurant + " · " + d.eta + " min"),
      node(
        "small",
        d.veg_type +
          " · " +
          (d.allergens.length
            ? "Contains " + d.allergens.join(", ")
            : "No listed allergens"),
      ),
      row(
        node("b", money(d.price)),
        button("Add +", () => add(d)),
      ),
    );
    $("menu").append(card);
  }
  $("more").hidden = results.length <= limit;
}
for (const id of ["search", "cuisine", "sort"])
  $(id).oninput = () => {
    limit = 8;
    menu();
  };
$("reset").onclick = () => {
  $("search").value = $("cuisine").value = "";
  $("sort").value = "rating";
  limit = 8;
  menu();
};
$("more").onclick = () => {
  limit += 8;
  menu();
};
function ask(title, summary, label, action) {
  $("modalTitle").textContent = title;
  $("summary").textContent = summary;
  $("confirm").textContent = label;
  $("confirm").onclick = () => {
    $("modal").close();
    run(action);
  };
  $("modal").showModal();
  $("back").focus();
}
$("back").onclick = () => $("modal").close();
function add(d) {
  const replace =
    !!cart.items.length && cart.items[0].restaurant_id !== d.restaurant_id;
  const update = async () => {
    render(await tool("add_to_cart", { dish_id: d.id, replace }));
    notify(d.name + " added");
  };
  if (replace)
    ask(
      "Switch restaurants?",
      "Adding " + d.name + " will replace your current cart.",
      "Replace cart",
      update,
    );
  else run(update);
}
function render(c) {
  cart = c;
  const empty = !c.items.length;
  $("clear").hidden = empty;
  $("review").disabled = empty;
  $("items").replaceChildren(
    node(
      "small",
      empty
        ? "Choose a dish or ask Genie for a suggestion."
        : c.items[0].restaurant,
    ),
  );
  for (const i of c.items) {
    const box = node("div", "");
    box.className = "item";
    box.append(
      node("strong", i.name),
      row(
        node("span", money(i.quantity * i.price)),
        button("Remove", () =>
          run(async () =>
            render(await tool("add_to_cart", { dish_id: i.id, quantity: 0 })),
          ),
        ),
        node("span", "×" + i.quantity),
        button("+", () => add(i)),
      ),
    );
    $("items").append(box);
  }
  $("meter").max = c.budget;
  $("meter").value = c.total;
  $("remaining").textContent =
    money(c.budget - c.total) + " left of " + money(c.budget);
  $("total").textContent = money(c.total);
  $("address").textContent = "Deliver to " + c.address;
  $("mobileCart").textContent = "View cart · " + money(c.total);
}
$("clear").onclick = () =>
  run(async () => render((await api("chat", { text: "clear" })).cart));
$("review").onclick = () =>
  run(async () => {
    const p = await tool("preview_order");
    const description = [
      p.items[0].restaurant,
      ...p.items.map(
        (i) =>
          i.quantity + " × " + i.name + " · " + money(i.quantity * i.price),
      ),
      "Deliver to " + p.address,
      "Simulated total: " + money(p.total),
    ].join("\n");
    function approve(second) {
      ask(
        second ? "Confirm once more" : "Review your order",
        description,
        p.requires_second_confirmation && !second ? "Continue" : "Place order",
        async () => {
          const result = await tool("place_order", {
            confirmation_id: p.confirmation_id,
          });
          if (result.confirmation_id) {
            p.confirmation_id = result.confirmation_id;
            approve(true);
            return;
          }
          await refresh();
          tab("history");
          notify("Order placed");
        },
      );
    }
    approve(false);
  });
async function refresh() {
  const data = await api("tools/dashboard");
  $("locationLabel").textContent = data.city + " · " + data.diet + " · Demo";
  render(data.cart);
  $("orders").replaceChildren();
  $("tracking").hidden = !data.orders.length;
  if (!data.orders.length)
    $("orders").append(node("p", "Your simulated orders will appear here."));
  data.orders.forEach((order, index) => {
    const status = order.status.replaceAll("_", " ");
    if (!index) $("tracking").textContent = "Latest order · " + status;
    const card = node("article", "");
    card.append(
      row(node("strong", status), node("b", money(order.total))),
      node(
        "small",
        new Date(order.created * 1000).toLocaleString() +
          " · " +
          order.items[0].restaurant,
      ),
      node("p", order.items.map((i) => i.quantity + " × " + i.name).join("\n")),
    );
    if (["PLACED", "ACCEPTED"].includes(order.status)) {
      card.append(
        button("Cancel order", () =>
          ask(
            "Cancel this order?",
            order.items[0].restaurant + " · " + money(order.total),
            "Yes, cancel",
            async () => {
              await tool("cancel_order", { order_id: order.order_id });
              await refresh();
            },
          ),
        ),
      );
    }
    $("orders").append(card);
  });
}
async function watchOrders() {
  let last = "";
  while (token) {
    try {
      const r = await fetch("/events", {
        headers: { Authorization: "Bearer " + token },
      });
      if (!r.ok) throw Error();
      const reader = r.body.getReader(),
        decoder = new TextDecoder();
      let buffer = "";
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        const events = (buffer + decoder.decode(value, { stream: true })).split(
          "\n\n",
        );
        buffer = events.pop();
        for (const event of events)
          if (event !== last && !busy) {
            await run(refresh);
            last = event;
          }
      }
    } catch {
      await new Promise((resolve) => setTimeout(resolve, 5000));
    }
  }
}
function send(text) {
  if (!text.trim()) return;
  run(async () => {
    $("msg").value = "";
    const line = node("p", text);
    line.className = "me";
    $("feed").append(line);
    const r = await api("chat", { text });
    const trace = node("details", "");
    trace.append(
      node("summary", "Tool calls · " + r.trace.length),
      node("div", r.trace.join(" → ")),
    );
    $("feed").append(node("p", r.answer), trace);
    $("feed").scrollTop = $("feed").scrollHeight;
    render(r.cart);
    if (
      r.trace.some((t) =>
        ["place_order", "cancel_order", "track_order"].includes(t),
      )
    )
      await refresh();
    if ($("speak").checked && window.speechSynthesis)
      speechSynthesis.speak(new SpeechSynthesisUtterance(r.answer));
  });
}
$("compose").onsubmit = (e) => {
  e.preventDefault();
  send($("msg").value);
};
for (const b of $("prompts").children) b.onclick = () => send(b.textContent);
$("voice").onclick = () => {
  const Engine = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Engine)
    return notify("Speech recognition is unavailable in this browser.");
  const voice = new Engine();
  voice.lang = "en-IN";
  voice.onresult = (e) => {
    $("msg").value = e.results[0][0].transcript;
  };
  voice.onerror = () =>
    notify("Could not hear you. Check microphone permissions.");
  voice.start();
};
if (token) run(start);
