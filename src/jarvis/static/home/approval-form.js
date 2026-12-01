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

function workspaceApprovalCard(approval, request, recheck, feedback) {
  const card = approvalForm({
    label: "google approval",
    prompt: approval.prompt,
    note: "google · " + approval.product + " · " + approval.account + " · " + approval.operation,
    choices: approval.choices,
    async answer(choice) {
      let message;
      try {
        const response = await request("/api/workspace/approvals/" + encodeURIComponent(approval.id), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ choice }),
          signal: AbortSignal.timeout(6000),
        });
        if (response.status === 204) message = "choice queued.";
        else if (response.status === 409) message = "this request has closed. checking approvals.";
        else throw new Error("approval unavailable");
      } catch {
        message = "couldn’t confirm your choice. checking whether the request is still open.";
        card.dataset.recheck = "";
      }
      if (card.isConnected) {
        feedback.textContent = message;
        recheck();
      }
      return true;
    },
  });
  card.dataset.id = approval.id;
  return card;
}

export function renderWorkspaceApprovals(node, approvals, request, recheck) {
  if (approvals === null) {
    node.replaceChildren();
    node.hidden = true;
    return;
  }
  let feedback = node.querySelector(".workspace-approval-status");
  if (!feedback) {
    feedback = el("p", undefined, "workspace-approval-status");
    feedback.setAttribute("role", "status");
    node.prepend(feedback);
  }
  const previous = new Map([...node.querySelectorAll(".approval-form")].map(card => [card.dataset.id, card]));
  let before = feedback;
  for (const approval of approvals) {
    let card = previous.get(approval.id);
    previous.delete(approval.id);
    if (card?.hasAttribute("data-recheck")) {
      card.remove();
      card = null;
    }
    card ??= workspaceApprovalCard(approval, request, recheck, feedback);
    if (before.nextElementSibling !== card) before.after(card);
    before = card;
  }
  for (const card of previous.values()) card.remove();
  node.hidden = !approvals.length && !feedback.textContent;
}
