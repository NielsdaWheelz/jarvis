import { renderWorkspaceApprovals } from "./approval-form.js";

const form = document.querySelector("form");
const button = form.querySelector("button");
const choices = document.querySelector("#workspace-approval");
const status = document.querySelector("#download-status");
const save = document.querySelector("#save-file");
const downloadKey = "jarvis.gmail.download:" + form.dataset.invocation;
let invocation = localStorage.getItem(downloadKey) || form.dataset.invocation;
let active = null;

function request(path, options = {}) {
  return fetch(path, { ...options, credentials: "same-origin", referrerPolicy: "same-origin", cache: "no-store",
    headers: { "X-Jarvis-Viewer-Contract": "one-main-v3", ...options.headers } });
}

function finish(run, message) {
  if (active !== run) return;
  active = null;
  clearTimeout(run.timer);
  renderWorkspaceApprovals(choices, null);
  status.textContent = message;
  button.disabled = false;
}

function accessProblem(response) {
  if (response.status === 426) return "reload this page to continue.";
  if ([401, 403].includes(response.status)) return "sign in to download this file.";
  return null;
}

async function downloadProblem(response) {
  const detail = (await response.json().catch(() => null))?.detail;
  if (typeof detail === "string") return detail;
  const facts = [detail?.kind === "unknown" ? "google returned an unclassified error" :
    detail?.kind?.replaceAll("_", " ") || "google file unavailable"];
  if (detail?.http_status != null) facts.push("http " + detail.http_status);
  if (detail?.rpc_code != null) facts.push("rpc " + detail.rpc_code);
  if (detail?.provider_reason) facts.push(detail.provider_reason);
  return facts.join(" · ");
}

async function check(run) {
  if (active !== run || run.checking) return;
  clearTimeout(run.timer);
  run.checking = true;
  try {
    const current = await request("/api/workspace/approvals?invocation_id=" + run.id,
      { signal: AbortSignal.any([run.controller.signal, AbortSignal.timeout(6000)]) });
    const auth = accessProblem(current);
    if (auth) return finish(run, auth);
    if (!current.ok) throw new Error();
    if (!current.headers.get("Content-Type")?.includes("application/json"))
      return finish(run, "sign in to download this file.");
    const approval = await current.json();
    if (active !== run) return;
    renderWorkspaceApprovals(choices, approval ? [approval] : [], request, () => check(run));
    if (approval) {
      status.textContent = "waiting for your choice…";
      return;
    }

    const fileResponse = await request(location.pathname, { method: "POST", signal: run.controller.signal,
      headers: { "X-Jarvis-Invocation": run.id } });
    if (active !== run) return;
    if (fileResponse.status === 202) {
      status.textContent = "getting file…";
      return;
    }
    if (!fileResponse.ok) {
      const access = accessProblem(fileResponse);
      if (!access) {
        invocation = crypto.randomUUID();
        localStorage.setItem(downloadKey, invocation);
      }
      return finish(run, access || await downloadProblem(fileResponse));
    }
    if (fileResponse.headers.get("Content-Type") !== "application/octet-stream")
      return finish(run, "sign in to download this file.");
    const file = await fileResponse.blob();
    if (active !== run) return;
    if (file.size !== Number(save.dataset.size)) return finish(run, "file download was incomplete.");
    save.href = URL.createObjectURL(file);
    save.hidden = false;
    form.hidden = true;
    finish(run, "file ready.");
    save.click();
  } catch {
    if (active === run) status.textContent = "checking download…";
  } finally {
    run.checking = false;
    if (active === run) run.timer = setTimeout(() => check(run), 1000);
  }
}

form.addEventListener("submit", event => {
  event.preventDefault();
  if (active) return;
  active = { id: invocation, controller: new AbortController(), checking: false, timer: null };
  button.disabled = true;
  status.textContent = "getting file…";
  check(active);
});
button.disabled = false;
window.addEventListener("pagehide", event => {
  if (active) {
    active.controller.abort();
    finish(active, "download stopped on this page.");
  }
  if (!event.persisted && !save.hidden) URL.revokeObjectURL(save.href);
});
