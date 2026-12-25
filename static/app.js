const byId = id => document.getElementById(id);
const policy = byId("policy");
const answer = byId("answer");
const example = byId("example");
const form = document.querySelector("form");
const dialog = document.querySelector("dialog");
const capitalize = text => text[0].toUpperCase() + text.slice(1);
let samples;
let revision = 0;
let reportText = "";

function refresh() {
  revision++;
  byId("report").hidden = true;
  byId("error").textContent = "";
  example.value = "";
  for (const field of [policy, answer]) {
    byId(field.id + "Count").textContent = field.value.length.toLocaleString() + " characters";
  }
  byId("run").disabled = !policy.value.trim() || !answer.value.trim();
}

function element(tag, text, className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

function display(report) {
  const list = byId("claims");
  list.replaceChildren();
  byId("summary").replaceChildren(element("span", capitalize(report.summary), "badge " + report.summary));
  const lines = ["Overall: " + report.summary];
  for (const item of report.claims) {
    const row = document.createElement("details");
    row.open = !list.childElementCount;
    const heading = document.createElement("summary");
    heading.append(element("span", capitalize(item.verdict), "badge " + item.verdict),
                   element("span", item.claim, "claim"), document.querySelector(".picker svg").cloneNode(true));
    const detail = element("div", "", "detail");
    const evidence = item.evidence.length ? item.evidence : ["No relevant passage found."];
    for (const quote of evidence) {
      detail.append(element("blockquote", "Policy: " + quote));
    }
    detail.append(element("div", "Reason: " + item.reason));
    row.append(heading, detail);
    list.append(row);
    lines.push("", "[" + item.verdict + "] " + item.claim, ...evidence.map(q => "Policy: " + q), "Reason: " + item.reason);
  }
  const missing = report.missing_required_facts ?? [];
  byId("missing").hidden = missing.length === 0;
  byId("missingFacts").replaceChildren(...missing.map(fact => element("li", fact)));
  if (missing.length) {
    lines.push("", "Missing required facts (whole policy):", ...missing.map(fact => "- " + fact));
  }
  reportText = lines.join("\n");
  byId("report").hidden = false;
}

async function check(scroll) {
  const current = ++revision;
  const run = byId("run");
  run.disabled = true;
  byId("error").textContent = "";
  try {
    const response = await fetch("/api/check", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({policy: policy.value, answer: answer.value})
    });
    if (current !== revision) return;
    if (!response.ok) throw new Error("Enter a policy and an answer with at least one claim.");
    const report = await response.json();
    if (current !== revision) return;
    display(report);
    if (scroll) byId("report").scrollIntoView({behavior: "smooth", block: "nearest"});
  } catch (error) {
    if (current === revision) byId("error").textContent = error.message;
  } finally {
    if (current === revision) run.disabled = false;
  }
}

function loadExample(name) {
  policy.value = samples.policy;
  answer.value = samples.answers[name];
  refresh();
  example.value = name;
  check(false);
}

async function init() {
  refresh();
  const initial = revision;
  try {
    const response = await fetch("/api/examples");
    samples = await response.json();
    for (const name of Object.keys(samples.answers)) {
      example.add(new Option(capitalize(name) + " example", name));
    }
    if (initial === revision) loadExample("mixed");
  } catch {
    byId("error").textContent = "Examples unavailable. Enter your own text.";
  }
}

form.oninput = refresh;
form.onsubmit = event => {
  event.preventDefault();
  check(true);
};
example.onchange = () => loadExample(example.value);
byId("clearFields").onclick = () => {
  form.reset();
  refresh();
  policy.focus();
};
for (const button of document.querySelectorAll("[data-upload]")) {
  button.onclick = () => {
    const input = document.createElement("input");
    input.type = "file";
    input.accept = ".txt";
    input.onchange = async () => {
      const file = input.files[0];
      if (!file) return;
      const field = byId(button.dataset.upload);
      const limit = field.maxLength;
      try {
        if (file.size > limit * 4) throw new Error();
        const text = new TextDecoder("utf-8", {fatal:true}).decode(await file.arrayBuffer());
        if (text.length > limit || text.includes("\0")) throw new Error();
        field.value = text;
        refresh();
      } catch {
        byId("error").textContent = "Choose a UTF-8 text file up to " + limit + " characters.";
      }
    };
    input.click();
  };
}
byId("copyReport").onclick = async () => {
  try {
    await navigator.clipboard.writeText(reportText);
    const label = document.querySelector("#copyReport span");
    label.textContent = "Copied";
    setTimeout(() => label.textContent = "Copy results", 1800);
  } catch {
    byId("error").textContent = "Clipboard unavailable. Select the results to copy manually.";
  }
};
byId("help").onclick = () => dialog.showModal();
byId("close").onclick = () => dialog.close();
init();
