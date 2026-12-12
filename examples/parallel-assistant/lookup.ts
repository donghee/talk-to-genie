/**
 * Pi 일꾼(workers.py)의 도구. 찾아보기만 하고, 명령은 실행하지 못한다.
 *   web_search  bsk(browser-skill)로 Chrome 에서 DuckDuckGo 를 연다. 여는 곳은 검색 화면뿐이다
 *   web_fetch   로그인 없이 공개된 페이지만 읽는다. 로그인된 Chrome 을 쓰지 않고, 집 안 주소는 열지 않는다
 * read, grep, find, ls 는 시작한 폴더 안에서만 되고, .env 로 시작하는 파일은 보여 주지 않는다.
 */
import { execFile } from "node:child_process";
import { lookup } from "node:dns/promises";
import { realpathSync } from "node:fs";
import { BlockList, isIP } from "node:net";
import { homedir } from "node:os";
import { basename, resolve, sep } from "node:path";
import { Type } from "@earendil-works/pi-ai";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const text = (t: string) => ({ content: [{ type: "text" as const, text: t }], details: {} });
const bsk = (...args: string[]) => new Promise<string>((ok, no) =>
	execFile("bsk", args, { timeout: 30_000, maxBuffer: 8e6 }, (e, out, err) => (e ? no(new Error((err || e.message).trim().slice(0, 300))) : ok(out))));

/** 검색 화면의 글에서 제목, 주소, 날짜, 설명만 */
export function results(vom: string) {
	return vom.split(/\n\s*heading "/).slice(1).map((part) => {
		const title = part.slice(0, part.indexOf('"\n')), links = [...part.matchAll(/link "([^\n]*?)"(?: \[|$)/gm)].map((m) => m[1]);
		const url = links.find((l) => l !== title && /^[\w-]+(\.[\w-]+)+(\/\S*)?$/.test(l)), date = part.match(/StaticText "(\d{4}-\d\d-\d\d)T/)?.[1];
		const about = links.filter((l) => l !== title && l !== url).sort((a, b) => b.length - a.length)[0] ?? "";
		return url && `${title}\n  https://${url}${date ? `  (${date})` : ""}\n  ${about.slice(0, 400)}`;
	}).filter(Boolean).slice(0, 8).join("\n\n");
}

const inside = new BlockList();
for (const [net, bits] of [["0.0.0.0", 8], ["10.0.0.0", 8], ["100.64.0.0", 10], ["127.0.0.0", 8], ["169.254.0.0", 16], ["172.16.0.0", 12], ["192.168.0.0", 16], ["224.0.0.0", 3]] as const) inside.addSubnet(net, bits);
for (const [net, bits] of [["::", 127], ["fc00::", 7], ["fe80::", 10], ["ff00::", 8]] as const) inside.addSubnet(net, bits, "ipv6");
export async function open(url: URL) {
	if (!/^https?:$/.test(url.protocol)) throw new Error("http 와 https 만 연다");
	for (const { address } of await lookup(url.hostname.replace(/^\[|\]$/g, ""), { all: true })) {
		const ip = address.replace(/^::ffff:(?=\d+\.)/i, "");
		if (inside.check(ip, isIP(ip) === 6 ? "ipv6" : "ipv4")) throw new Error("공개된 주소가 아니다");
	}
}
export function readable(html: string) {
	const codes: Record<string, string> = { amp: "&", lt: "<", gt: ">", quot: '"', nbsp: " ", "#39": "'" };
	return html.replace(/<(script|style|noscript|svg|head)\b[\s\S]*?<\/\1>/gi, " ").replace(/<\/?(p|div|br|li|tr|h\d|section|article|table)\b[^>]*>/gi, "\n").replace(/<[^>]+>/g, " ")
		.replace(/&(amp|lt|gt|quot|nbsp|#39);/g, (_, c) => codes[c]).replace(/[ \t ]+/g, " ").replace(/\s*\n\s*/g, "\n").trim();
}

export default function (pi: ExtensionAPI) {
	pi.registerTool({
		name: "web_search", label: "Web search", description: "웹을 검색한다. 제목, 주소, 날짜, 설명을 여덟 개까지 준다. 자세한 내용은 web_fetch 로 연다.",
		parameters: Type.Object({ query: Type.String({ description: "검색할 말" }) }),
		async execute(id, { query }) {
			const scope = `lookup-${process.pid}-${id.replace(/\W/g, "").slice(-12)}`;
			try { return text(results(await bsk("open", `https://html.duckduckgo.com/html/?q=${encodeURIComponent(query)}`, "--scope", scope)) || "찾은 것이 없다"); }
			finally { await bsk("close", "--scope", scope).catch(() => {}); }
		},
	});
	pi.registerTool({
		name: "web_fetch", label: "Web fetch", description: "공개된 웹 페이지의 글을 읽는다. 로그인이 필요한 페이지는 못 읽는다.",
		parameters: Type.Object({ url: Type.String({ description: "http(s) 주소" }) }),
		async execute(_id, params, signal) {
			let url = new URL(params.url), r: Response;
			const stop = AbortSignal.any([AbortSignal.timeout(20_000), ...(signal ? [signal] : [])]);
			for (let hops = 0; ; hops++) {
				await open(url);      // 옮겨 간 곳도 다시 본다
				r = await fetch(url, { redirect: "manual", signal: stop, headers: { "User-Agent": "Mozilla/5.0 (compatible; parallel-assistant)", "Accept-Language": "ko,en;q=0.8" } });
				const to = r.headers.get("location");
				if (r.status < 300 || r.status > 399 || !to) break;
				if (hops > 4) throw new Error("너무 많이 옮겨 간다");
				url = new URL(to, url);
			}
			const type = r.headers.get("content-type") ?? "";
			if (!/text|json|xml/.test(type)) throw new Error(`글이 아니다: ${type}`);
			let body = ""; const dec = new TextDecoder(type.match(/charset=["']?([\w-]+)/i)?.[1] ?? "utf-8");
			for await (const b of r.body ?? []) { body += dec.decode(b, { stream: true }); if (body.length > 3e6) break; }
			return text(`${url} (${r.status})\n\n${(/html/.test(type) ? readable(body) : body).slice(0, 20_000)}`);
		},
	});
	pi.on("tool_call", (event, ctx) => {
		if (!["read", "grep", "find", "ls"].includes(event.toolName)) return;
		const input = event.input as { path?: string }, root = realpathSync(ctx.cwd);
		try {
			const path = realpathSync(resolve(root, (input.path ?? ".").replace(/^@/, "").replace(/^~(?=\/|$)/, homedir())));
			if (path !== root && !path.startsWith(root + sep)) return { block: true, reason: "이 폴더 밖은 읽을 수 없다" };
			if (basename(path).startsWith(".env")) return { block: true, reason: ".env 는 읽을 수 없다" };
			input.path = path;      // 확인한 그 파일을 연다
		} catch { return { block: true, reason: "그런 파일이 없다" }; }
	});
	pi.on("tool_result", (event) => {
		if (event.toolName !== "grep") return;
		return { content: event.content.map((c) => (c.type === "text" ? { ...c, text: c.text.split("\n").filter((l) => !/(^|\/)\.env[^/\s]*?[:-]\s?\d/.test(l)).join("\n") } : c)) };
	});
}
