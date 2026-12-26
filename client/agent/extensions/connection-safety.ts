// connection-safety - stops the agent from killing the network link it is working over.
//
// Why: driving a remote host over its WiFi (ssh pi "..."), the agent ran `sudo airmon-ng check kill`, which kills
// wpa_supplicant - the daemon holding that WiFi up. The host dropped off the network mid-command and nothing on it
// brought the link back, so it sat stranded until someone power-cycled it (one Raspberry Pi, offline ~31 hours). The
// model even noted "we're on WiFi" - but only after the link was already gone. The deeper failure: it followed the
// aircrack recipe without checking the one fact that mattered - that it was reaching the box THROUGH the interface the
// command destroys - and the harness never gave it that awareness.
//
// This blocks a command that tears down the link the session depends on, and hands back the missing situational
// reasoning: which interface / host is at risk, whether the kill is global or scoped to one interface, and one exact
// self-healing command to run instead. The safe form (arm a reboot in the same command) passes. CONNECTION_SAFETY=0
// turns it off.
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

// A GLOBAL danger takes down networking for the whole host (every interface at once); a SCOPED one touches one named
// interface. Global is always blocked; scoped is blocked unless the command also brings the interface back.
const GLOBAL: { re: RegExp; what: string }[] = [
	{ re: /\bairmon-ng\s+(?:check\s+kill|start)\b/, what: "airmon-ng kills the network manager for every interface" },
	{ re: /\b(?:pkill|killall)\b[^\n;|&]*\b(?:wpa_supplicant|NetworkManager|dhclient|dhcpcd|systemd-networkd)\b/, what: "kills the daemon keeping every link up" },
	{ re: /\bkill\b\s+[^\n;|&]*\b(?:wpa_supplicant|dhclient|dhcpcd)\b/, what: "kills the daemon keeping the link up" },
	{ re: /\bsystemctl\s+(?:stop|disable|mask)\b[^\n;|&]*\b(?:wpa_supplicant|NetworkManager|networking|dhcpcd|systemd-networkd)\b/, what: "stops the networking service for the whole host" },
];
const SCOPED: { re: RegExp; what: string }[] = [
	{ re: /\bifconfig\s+\w+\s+down\b/, what: "brings the interface down" },
	{ re: /\bip\s+(?:-\w+\s+)?link\s+set\s+(?:dev\s+)?\w+\s+down\b/, what: "brings the interface down" },
	{ re: /\b(?:iw\s+(?:dev\s+)?\w+\s+set\s+(?:type\s+)?monitor|ip\s+link\s+set\s+\w+\s+type\s+monitor)\b/, what: "switches the card to monitor mode, dropping its association" },
	{ re: /\biw\s+(?:dev\s+)?\w+\s+del\b/, what: "deletes the wireless interface" },
];

// In the same command: something that brings the host back by itself. If present, the change is self-healing.
const RECOVERY = [
	/\b(?:reboot|shutdown\s+-r|systemctl\s+reboot)\b/,
	/\bat\s+(?:now|-)/,
	/\b(?:ifconfig\s+\w+\s+up|ip\s+link\s+set\s+(?:dev\s+)?\w+\s+up)\b/,
	/\bsystemctl\s+(?:restart|start)\s+[^\n;|&]*(?:wpa_supplicant|NetworkManager|networking)/,
	/\bsleep\s+\d+[^\n]*\b(?:reboot|wpa_supplicant|nmcli|set\s+\w+\s+up)\b/,
];

// The ssh host a command reaches through, if it is wrapped in one (ssh [opts] [user@]host '...'). Best-effort, for
// the message only: skips flags (-o BatchMode=yes etc.) and returns the first bare host-like token.
export function sshHost(cmd: string): string | null {
	const m = cmd.match(/\bssh\b((?:\s+-\w+(?:\s+\S+)?)*)\s+([^\s'"-][\w.@-]*)/);
	const tok = m?.[2];
	return tok && !tok.includes("=") ? tok : null;
}

// The interface a scoped command names, if any (wlan0, wlp2s0, eth0, enp1s0, wlxDEAD...).
export function iface(cmd: string): string | null {
	return cmd.match(/\b(wlan\d\w*|wl[a-z]?\w*|eth\d\w*|en[a-z]\w*)\b/)?.[1] ?? null;
}

export type Hit = { scope: "global" | "scoped"; what: string; host: string | null; iface: string | null };

// The danger in a command, if it is not paired with its own recovery; null when safe.
export function classify(command: string): Hit | null {
	const cmd = String(command ?? "");
	if (RECOVERY.some((r) => r.test(cmd))) return null;
	for (const d of GLOBAL) if (d.re.test(cmd)) return { scope: "global", what: d.what, host: sshHost(cmd), iface: iface(cmd) };
	for (const d of SCOPED) if (d.re.test(cmd)) return { scope: "scoped", what: d.what, host: sshHost(cmd), iface: iface(cmd) };
	return null;
}

function reason(h: Hit): string {
	const host = h.host ?? "that host";
	const link = h.host ? `the ssh session to ${host}` : "this machine's own link";
	const safe = h.host
		? `ssh ${host} 'sudo shutdown -r +3 && <your command>'  (then 'ssh ${host} sudo shutdown -c' once you reconnect)`
		: `sudo sh -c 'shutdown -r +3 && <your command>'  (then 'sudo shutdown -c' once the link is back)`;
	if (h.scope === "global")
		return (
			`Not run: this ${h.what}, so every link on the host drops at once - including ${link}. Nothing brings it ` +
			`back and the box is stranded until a power-cycle. If you need this, arm a reboot in the SAME command so it ` +
			`recovers itself:\n  ${safe}\nThat way a dropped link just reboots back onto the network. (CONNECTION_SAFETY=0 disables this.)`
		);
	const nic = h.iface ?? "that interface";
	return (
		`Not run: this ${h.what} (${nic}). If ${nic} is the interface ${link} rides on, your connection drops and nothing ` +
		`restores it. First prove it is NOT your control link - on the host, check the dev that carries your session:\n` +
		`  ip route get "$(echo "$SSH_CONNECTION" | awk '{print $1}')"   # the dev it prints must not be ${nic}\n` +
		`If it is ${nic}, control the host over ethernet or another adapter, or arm recovery in the SAME command:\n  ${safe}\n` +
		`(CONNECTION_SAFETY=0 disables this.)`
	);
}

export default function (pi: ExtensionAPI) {
	if (process.env.CONNECTION_SAFETY === "0") return;
	pi.on("tool_call", async (event) => {
		if (event.toolName !== "bash") return;
		const hit = classify(String((event.input as any)?.command ?? ""));
		if (hit) return { block: true, reason: reason(hit) };
	});
}
