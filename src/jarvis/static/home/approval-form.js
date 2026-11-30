import { button, el } from "./home-dom.js";

export function approvalForm({ label, prompt, note, details, choices, answer }) {
  const form = el("section", undefined, "approval-form");
  form.setAttribute("aria-label", label);
  form.tabIndex = -1;
  const status = el("p");
  status.setAttribute("role", "status");
  const actions = el("div", undefined, "approval-actions");
  let submitted = false;
  async function choose(value) {
    if (submitted) return;
    submitted = true;
    for (const control of actions.children) control.disabled = true;
    submitted = await answer(value, status);
    for (const control of actions.children) control.disabled = submitted;
  }
  for (const { value, label: title } of choices)
    actions.append(button(title, () => choose(value)));
  actions.append(button("cancel", () => choose(null)));
  form.append(el("p", prompt));
  if (note) form.append(el("small", note));
  if (details) form.append(details);
  form.append(actions, status);
  return form;
}

export function renderWorkspaceApproval(node, approval, request, recheck) {
  if (node.dataset.id === (approval?.id || "")) return;
  node.dataset.id = approval?.id || "";
  node.replaceChildren();
  node.hidden = !approval;
  if (!approval) return;
  const deadline = new Date(approval.expires_at).toLocaleString([], {
    month: "short", day: "numeric", hour: "numeric", minute: "2-digit",
  });
  node.append(approvalForm({
    label: "google approval",
    prompt: approval.prompt,
    note: "google · " + approval.product + " · " + approval.account + " · " + approval.operation + " · respond by " + deadline,
    choices: approval.choices,
    async answer(choice, status) {
      try {
        const response = await request("/api/workspace/approvals/" + encodeURIComponent(approval.id), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ choice }),
          signal: AbortSignal.timeout(6000),
        });
        if (response.status === 204) status.textContent = "choice recorded.";
        else if (response.status === 409 || response.status === 410) status.textContent = "this request has closed.";
        else throw new Error("approval unavailable");
      } catch {
        if (node.dataset.id === approval.id) {
          status.textContent = "couldn’t confirm your choice. checking whether the request is still open.";
          delete node.dataset.id;
        }
      } finally {
        recheck();
      }
      return true;
    },
  }));
}
