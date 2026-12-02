// Run in the old, quiesced browser tab. This script is never served by Jarvis.
(() => {
  const oldCommands = "jarvis-work-commands";
  const oldDraft = "jarvis.home.draft";
  const commands = "jarvis-habit-checks";
  const draft = "jarvis.home.plain-draft";
  const read = (key) => JSON.parse(sessionStorage.getItem(key) ?? "null");
  const uuid = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/;

  function validCheck(item, check) {
    const day = check.date;
    return uuid.test(item) && uuid.test(check.command_id) &&
      Object.keys(check).length === 4 && typeof check.checked === "boolean" &&
      /^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(day) && !day.startsWith("0000") &&
      Number.isFinite(Date.parse(day)) && new Date(day).toISOString().slice(0, 10) === day;
  }

  window.todoViewerCutover = {
    inspect() {
      return { commands: read(oldCommands) ?? [], draft: read(oldDraft) };
    },

    async stage({ retiredReceipts = {}, held, reviewedWords, originals = [] }) {
      const old = this.inspect();
      const habitChecks = old.commands.filter(([, value]) => value.operation === "set_check");
      for (const [item, value] of old.commands) {
        if (value.operation === "set_check") {
          if (!validCheck(item, value)) throw new Error("invalid old habit check " + value.command_id);
        } else if (!["confirmed", "refused", "not_entered"].includes(retiredReceipts[value.command_id])) {
          throw new Error("unresolved work command " + value.command_id);
        }
      }

      let plain = null;
      if (old.draft) {
        const { text, id, ref, files, uncertain } = old.draft;
        if (uncertain && (held?.id !== id || !["accepted", "not_entered"].includes(held.status)))
          throw new Error("unresolved submission " + id);
        if (!uncertain || held.status !== "accepted") {
          if ((ref || uncertain) && typeof reviewedWords !== "string")
            throw new Error("review the words and describe the intended subject in plain chat");
          const verified = [];
          for (const original of originals) {
            const bytes = new Uint8Array(await crypto.subtle.digest("SHA-256", await original.arrayBuffer()));
            const hash = Array.from(bytes, byte => byte.toString(16).padStart(2, "0")).join("");
            verified.push([original.size, hash]);
          }
          if (files.some(file => !verified.some(([size, hash]) => size === file.size && hash === file.sha256)))
            throw new Error("save and verify the exact draft files before reloading");
          plain = { id: null, text: reviewedWords ?? text, files, uncertain: false };
        }
      }

      if (JSON.stringify(this.inspect()) !== JSON.stringify(old))
        throw new Error("old viewer state changed during review");
      const next = [[commands, JSON.stringify(habitChecks)], [draft, JSON.stringify(plain)]];
      for (const [key, value] of next) {
        const current = sessionStorage.getItem(key);
        if (current !== null && current !== value)
          throw new Error("current viewer state already exists");
      }
      for (const [key, value] of next) sessionStorage.setItem(key, value);
    },
  };
})();
