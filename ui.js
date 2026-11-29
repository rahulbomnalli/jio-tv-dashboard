const get = id => document.getElementById(id);
let busy = false;
async function request(path, init) {
  const response = await fetch(path, {...init, cache:"no-store"});
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "The request could not be completed.");
  return data;
}
async function refresh() {
  const info = await request("/api/status");
  get("device").textContent = info.connected ? info.device + " connected · " + info.address + (info.memory === null ? "" : " · " + info.memory + " MB RAM available") : info.device + " unavailable · " + (info.error || "Check ADB.");
  get("dns").textContent = info.connected ? (info.filtering ? "AdGuard Private DNS configured" : "Private DNS filtering off") : "";
  const list = get("app-list");
  if (list.dataset.apps !== JSON.stringify(info.apps || [])) {
    list.dataset.apps = JSON.stringify(info.apps || []);
    list.replaceChildren();
    for (const name of info.apps || []) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = name;
      button.addEventListener("click", () => command({app:name}, "Opened " + name + "."));
      list.append(button);
    }
  }
}
async function action(run, working) {
  if (busy) return;
  busy = true;
  get("feedback").textContent = working;
  document.querySelectorAll("button").forEach(button => { button.disabled = true; });
  try { get("feedback").textContent = await run(); }
  catch (error) { get("feedback").textContent = error.message; }
  finally { busy = false; document.querySelectorAll("button").forEach(button => { button.disabled = false; }); }
}
function command(cmd, done) {
  action(async () => {
    await request("/api/command", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(cmd)});
    return done;
  }, "Sending command…");
}
document.querySelectorAll("[data-key]").forEach(button => {
  button.addEventListener("click", () => command({key:button.dataset.key}, "Command sent."));
});
get("reconnect").addEventListener("click", () => action(async () => {
  await request("/api/command", {method:"POST", headers:{"Content-Type":"application/json"}, body:'{"reconnect":true}'});
  await refresh();
  return "ADB connected.";
}, "Reconnecting�"));
get("upload").addEventListener("submit", event => {
  event.preventDefault();
  const file = get("file").files[0];
  if (!file || !file.size || file.size > 64 * 1024 * 1024) {
    get("feedback").textContent = "Choose a nonempty file up to 64 MB.";
    return;
  }
  action(async () => {
    const result = await request("/api/upload", {method:"POST", headers:{"X-File-Name":encodeURIComponent(file.name)}, body:file});
    get("upload").reset();
    return "Saved to " + result.path;
  }, "Sending file to the TV…");
});
function tick() {
  if (!busy) refresh().catch(error => { get("device").textContent = error.message; });
}
tick();
setInterval(tick, 12000);
