const $ = selector => document.querySelector(selector);
const examples = {
  Portfolio: "Build a portfolio for Abhishek, a Python developer. Feature Web Genie and Nirvana Restaurant, a skills section, and contact details.",
  Restaurant: "Design a responsive restaurant website for Nirvana with a seasonal menu, opening hours, and a reservation enquiry section.",
  Product: "Create a product landing page for a focus timer with features, pricing cards, and a frequently asked questions section."
};
let current, selected = "preview", busy = false;
const frame = $("iframe");
function status(message) { $("#status").textContent = message; }
async function api(path, method = "GET", body) {
  if (window.demoRequest) return window.demoRequest(path, method, body);
  const response = await fetch("/api/" + path, {method, headers: {
    "Content-Type": "application/json", "X-CSRF-Token": $('meta[name="csrf"]').content
  }, body: body ? JSON.stringify(body) : undefined});
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw Error(data.error || "Request failed. Please try again.");
  }
  return path === "download" ? response.blob() : response.json();
}
function controls() {
  $("#generate").disabled = busy;
  $("#save").disabled = busy || !current || !!current.id;
  $("#download").disabled = busy || !current;
}
async function run(action) {
  if (busy) return;
  busy = true; controls(); status("");
  try { await action(); } catch (error) { status(error.message); }
  finally { busy = false; controls(); }
}
function tab(name) {
  selected = name;
  for (const button of $("#tabs").children) button.setAttribute("aria-pressed", button.dataset.tab === name);
  frame.hidden = !current || name !== "preview";
  $("pre").hidden = !current || name === "preview";
  $("code").textContent = current && name !== "preview" ? current.site[name] || "// No JavaScript needed." : "";
}
function display(data) {
  current = data;
  $("#empty").hidden = true;
  frame.srcdoc = data.preview;
  $("#title").textContent = (data.title || data.site.title) + (data.demo ? " · Demo" : "");
  tab("preview"); controls();
}
for (const [label, brief] of Object.entries(examples)) {
  const button = document.createElement("button");
  button.type = "button"; button.textContent = label;
  button.onclick = () => { $("#prompt").value = brief; $("#prompt").focus(); };
  $("#examples").append(button);
}
$("#form").onsubmit = event => {
  event.preventDefault();
  run(async () => {
    const prompt = $("#prompt").value.trim();
    if (!prompt) throw Error("Describe the website you want to build.");
    $("#generate").textContent = "Generating…"; status("Generating your website…");
    try { display({...await api("generate", "POST", {prompt}), prompt}); status("Website ready."); }
    finally { $("#generate").textContent = "✦ Generate Website"; }
  });
};
$("#tabs").onclick = e => { if (e.target.dataset.tab) tab(e.target.dataset.tab); };
$("#devices").onclick = e => {
  if (!e.target.dataset.size) return;
  frame.classList.toggle("mobile", e.target.dataset.size === "mobile");
  for (const b of $("#devices").children) b.setAttribute("aria-pressed", b === e.target);
  tab("preview");
};
$("#download").onclick = () => run(async () => {
  const blob = await api("download", "POST", {site: current.site});
  const link = document.createElement("a"); link.href = URL.createObjectURL(blob);
  link.download = "web-genie-website.zip"; link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000); status("ZIP downloaded.");
});
$("#save").onclick = () => run(async () => {
  const {site, prompt, demo} = current;
  current.id = (await api("projects", "POST", {site, prompt, demo})).id;
  status("Project saved."); if ($("#history").open) await historyList();
});
async function historyList() {
  const {projects} = await api("projects");
  const records = $("#records"); records.replaceChildren();
  if (!projects.length) records.textContent = "No saved projects yet.";
  for (const project of projects) {
    const row = document.createElement("article"), name = document.createElement("strong");
    name.textContent = project.title; row.append(name);
    const path = "projects/" + project._id;
    const actions = {
      Open: async () => {
        const data = await api(path); display({...data, id: project._id}); $("#prompt").value = data.prompt;
      },
      Rename: async () => {
        const title = window.prompt("Project name", project.title);
        if (title === null) return;
        await api(path, "PATCH", {title});
        if (current?.id === project._id) {
          current.title = title.trim(); $("#title").textContent = current.title + (current.demo ? " · Demo" : "");
        }
        await historyList();
      },
      Delete: async () => {
        if (!confirm("Delete this saved project?")) return;
        await api(path, "DELETE");
        if (current?.id === project._id) current.id = null;
        await historyList();
      }
    };
    for (const [label, action] of Object.entries(actions)) {
      const button = document.createElement("button"); button.textContent = label;
      button.onclick = () => run(action); row.append(button);
    }
    records.append(row);
  }
}
$("#history").ontoggle = () => {
  if ($("#history").open) historyList().catch(error => { $("#records").textContent = error.message; });
};
