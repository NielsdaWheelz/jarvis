import { renderWorkspaceApproval } from "./approval-form.js";

const form = document.querySelector("form");
const button = form.querySelector("button");
const choices = document.querySelector("#workspace-approval");
const status = document.querySelector("#download-status");
const save = document.querySelector("#save-file");
let active = null;

function request(path, options = {}) {
  return fetch(path, { ...options, credentials: "same-origin", referrerPolicy: "same-origin", cache: "no-store",
    headers: { "X-Jarvis-Viewer-Contract": "one-main-v2", ...options.headers } });
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  if (active) return;
  const run = { id: crypto.randomUUID(), controller: new AbortController(), sequence: 0, timer: null };
  active = run;
  button.disabled = true;
  status.textContent = "getting file…";
  async function check() {
    if (active !== run) return;
    clearTimeout(run.timer);
    const sequence = ++run.sequence;
    try {
      const response = await request("/api/workspace/approvals?invocation_id=" + run.id,
        { signal: AbortSignal.timeout(6000) });
      if ([401, 403, 426].includes(response.status) || (response.ok && !response.headers.get("Content-Type")?.includes("application/json"))) {
        run.controller.abort(new Error(response.status === 426 ? "reload this page to continue." : "sign in to download this file."));
        return;
      }
      if (!response.ok) throw new Error();
      const approval = await response.json();
      if (active === run && sequence === run.sequence)
        renderWorkspaceApproval(choices, approval, request, check);
    } catch {
      if (active === run && sequence === run.sequence)
        renderWorkspaceApproval(choices, null, request, check);
    } finally {
      if (active === run && sequence === run.sequence) run.timer = setTimeout(check, 1000);
    }
  }
  try {
    const pending = request(location.pathname, { method: "POST", signal: run.controller.signal,
      headers: { "X-Jarvis-Invocation": run.id } });
    run.timer = setTimeout(check, 250);
    const response = await pending;
    if (!response.ok) {
      const detail = (await response.json()).detail;
      if (typeof detail === "string") throw new Error(detail);
      const facts = [detail?.kind === "unknown" ? "google returned an unclassified error" :
        detail?.kind?.replaceAll("_", " ") || "google file unavailable"];
      if (detail?.http_status != null) facts.push("http " + detail.http_status);
      if (detail?.rpc_code != null) facts.push("rpc " + detail.rpc_code);
      if (detail?.provider_reason) facts.push(detail.provider_reason);
      throw new Error(facts.join(" · "));
    }
    if (response.headers.get("Content-Type") !== "application/octet-stream")
      throw new Error("sign in to download this file.");
    const file = await response.blob();
    if (file.size !== Number(save.dataset.size)) throw new Error("file download was incomplete.");
    save.href = URL.createObjectURL(file);
    save.hidden = false;
    form.hidden = true;
    status.textContent = "file ready.";
    save.click();
  } catch (error) {
    status.textContent = error.message || "could not download the file.";
    button.disabled = false;
  } finally {
    active = null;
    clearTimeout(run.timer);
    renderWorkspaceApproval(choices, null, request, check);
  }
});
button.disabled = false;
window.addEventListener("pagehide", event => {
  active?.controller.abort();
  if (!event.persisted && !save.hidden) URL.revokeObjectURL(save.href);
});
