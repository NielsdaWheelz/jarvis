import { driveRoute } from "./drive.js";

const uuid = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";
export const canonicalUuid = new RegExp("^" + uuid + "$");
const conversationRoute = new RegExp("^/(m|t)/(" + uuid + ")$");
const mailRoute = new RegExp("^/mail/(" + uuid + ")/(revision|draft)/(" + uuid + ")$");
const artifactRoute = /^\/artifacts\/([a-z0-9]+(?:-[a-z0-9]+)*)(?:\/([0-9a-f]{40}|[0-9a-f]{64}))?$/;
const sourceRoute = new RegExp("^/m/(" + uuid + ")/source/([1-9][0-9]*)$");
const memoryRoute = new RegExp("^/memory/(source_record|memory_log|record)/" + uuid + "(?:\\?event=true(?:&offset=[0-9]+)?)?$");
const tableRoute = new RegExp("^/m/(" + uuid + ")/table/([1-9][0-9]{0,9}(?:-[1-9][0-9]{0,9})?)/([0-9a-f]{64})$");
export function tablePath(message, lines, digest) {
  return `/m/${message}/table/${lines}/${digest}`;
}
export function address(path) {
  if (!path) return null;
  const url = new URL(path, location.origin);
  if (url.origin !== location.origin || url.username || url.password || url.href.includes("#")) return null;
  const literal = path.startsWith(location.origin) ? path.slice(location.origin.length) : path;
  if (memoryRoute.test(literal)) return { kind: "memory" };
  if (!url.search && !url.href.endsWith("?")) {
    const pathname = url.pathname;
    if (pathname === "/") return { kind: "home" };
    if (pathname === "/todos") return { kind: "todos" };
    if (literal === pathname) {
      if (pathname === "/artifacts") return { kind: "artifacts" };
      const view = artifactRoute.exec(pathname);
      if (view && view[1].length <= 64) return { kind: "view", slug: view[1], rev: view[2] };
      const source = sourceRoute.exec(pathname);
      if (source && Number.isSafeInteger(Number(source[2])))
        return { kind: "source", message: source[1], number: Number(source[2]) };
      const table = tableRoute.exec(pathname);
      if (table) return { kind: "table", message: table[1], lines: table[2], digest: table[3] };
    }
    const chat = conversationRoute.exec(pathname);
    if (chat) return { kind: chat[1] === "m" ? "message" : "todo", id: chat[2] };
    const mail = mailRoute.exec(pathname);
    if (mail) return { kind: "mail", message: mail[1], mode: mail[2], action: mail[3] };
  }
  return driveRoute(url.href);
}
