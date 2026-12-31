// (0.23.0) A headless Chrome run of the real player page against the real host: the row of controls, the mini player's
// requests and controls, the EP on Radio, two games on one PC, and a track that gets stuck. This script plays the game's
// part. No game, no Windows, nobody listening. Start a host with an EMPTY data folder first:
//   python server.py --port 8765 --no-open --game-port 8766 --data <an empty folder>
// then:  node tests/browser-check-0230.mjs        (VANASYNC_CHROME, VANASYNC_SHOTS as in browser-check-0190.mjs)
import dgram from "node:dgram";
import { chromium } from "playwright";
const url = process.env.VANASYNC_URL || "http://127.0.0.1:8765/", port = Number(process.env.VANASYNC_GAME_PORT || 8766);
const games = [dgram.createSocket("udp4"), dgram.createSocket("udp4")], replies = [{}, {}];
games.forEach((g, i) => g.on("message", data => { replies[i] = JSON.parse(data); }));
let states = [{ front: true }, null], seq = 1, ask = null;
const timer = setInterval(() => states.forEach((state, i) => state && games[i].send(JSON.stringify({ v: 1, engaged: false,
  cutscene: false, members: 1, alliance: false, zone: 100, threat: false, battle: false, addon: "0.9.0", ...state,
  ...(i === 0 && ask ? { req: ask } : {}) }), port, "127.0.0.1")), 200);
const request = async name => { ask = [++seq, name]; await wait(900); ask = null; };
const browser = await chromium.launch({ executablePath: process.env.VANASYNC_CHROME || "/usr/bin/google-chrome", headless: true,
  args: ["--autoplay-policy=no-user-gesture-required", "--no-sandbox"] });
const page = await (await browser.newContext({ viewport: { width: 440, height: 900 } })).newPage();
const errors = [];
page.on("pageerror", e => errors.push(e.message));
page.on("response", r => { if (r.status() >= 400) errors.push(r.status() + " " + new URL(r.url()).pathname); });
await page.addInitScript(() => { const Real = window.Audio; window.__a = [];
  window.Audio = function (...a) { const el = new Real(...a); window.__a.push(el); return el; }; window.Audio.prototype = Real.prototype; });
const wait = ms => page.waitForTimeout(ms);
const playing = () => page.evaluate(() => window.__a.filter(a => a.src && !a.paused && a.volume > 0.01).map(a => [a.src.split("/").pop(), a.currentTime]));
let bad = 0;
const check = (name, ok, detail) => { if (!ok) bad++; console.log(ok ? "PASS" : "FAIL", name, ok ? "" : JSON.stringify(detail)); };
const snap = async name => { if (process.env.VANASYNC_SHOTS) await page.screenshot({ path: process.env.VANASYNC_SHOTS + "/" + name + ".png" }); };
const bar = () => page.evaluate(() => Object.fromEntries(["t-prev", "t-play", "t-next", "t-mute"].map(id => [id,
  document.getElementById(id).getAttribute("aria-disabled") !== "true" && !document.getElementById(id).disabled])
  .concat([["note", document.getElementById("t-note").textContent], ["play", document.getElementById("t-play").getAttribute("aria-label")],
    ["percent", document.getElementById("t-percent").textContent], ["title", document.getElementById("track").textContent]])));

await page.goto(url + "?live&win=0123abcd"); await wait(2500);
if (await page.evaluate(() => document.getElementById("enable").offsetParent !== null)) await page.click("#enable");
await page.selectOption("#theme", "musicbox").catch(() => {});
check("the page names its icon", await page.evaluate(() => document.querySelector('link[rel="icon"]').getAttribute("href")) === "/favicon.ico");
let b = await bar();
check("Game Sync: nothing to press, and it says why", !b["t-prev"] && !b["t-play"] && !b["t-next"] && b["t-mute"] && b.note.includes("follows the game"), b);
await wait(1200);
check("the icon hears the same", replies[0].hud?.caps?.listen === "game" && !replies[0].hud.caps.toggle && replies[0].hud.caps.volume, replies[0].hud?.caps);
await snap("gamesync");

await page.click('[data-listen="radio"]'); await wait(700);
if ((await bar()).play === "Play") await page.click("#t-play");
await wait(1800);
const ep = await page.evaluate(async () => { const l = await (await fetch("/api/library")).json();
  return Object.entries(l.tracks).filter(([, t]) => t.set === "A010").map(([id]) => id); });
let now = await playing();
check("Radio plays a song of the EP", ep.length === 5 && now.length === 1 && ep.includes(now[0][0]), [ep, now]);
b = await bar();
check("Radio: Pause and Next, the title shown", b["t-play"] && b.play === "Pause" && b["t-next"] && b.title.length > 1, b);
await snap("radio");
const first = now[0]?.[0];
await page.click("#t-next"); await wait(1800);
now = await playing();
check("Next: one other song", now.length === 1 && now[0][0] !== first, now);
b = await bar();
check("Previous means something now", b["t-prev"], b);
await page.click("#t-prev"); await wait(1800);
now = await playing();
check("Previous: the song before", now.length === 1 && now[0][0] === first, now);
await page.click("#t-play"); await wait(1500);
check("Pause", (await playing()).length === 0 && (await bar()).play === "Play", await bar());
await page.click("#t-play"); await wait(1500);
check("Play goes on", (await playing()).length === 1);
const level = (await bar()).percent;
await page.click("#t-mute"); await wait(500);
check("Mute", (await bar()).percent === "0%", await bar());
await page.click("#t-mute"); await wait(500);
check("Mute again: the level from before", (await bar()).percent === level, [level, await bar()]);

await request("next@radio"); await wait(900);
now = await playing();
check("the mini player's Next", now.length === 1 && now[0][0] !== first, now);
const kept = now[0]?.[0];
await request("next@playlist"); await wait(900);
check("a request for another mode does nothing", (await playing())[0]?.[0] === kept);
await request("vol:31@radio");
check("the mini player's volume", (await bar()).percent === "31%", await bar());
check("Radio has no Previous there", replies[0].hud?.caps?.prev === false && replies[0].hud?.caps?.next === true, replies[0].hud?.caps);

// the other character fights in a second game window: this one's music does not move
states[1] = { engaged: true, battle: true, threat: true }; await wait(1500);
check("a second game in the background changes nothing", await page.evaluate(() => document.getElementById("phase").textContent) === "Exploration");
states = [{}, { engaged: true, battle: true, threat: true, front: true }]; await wait(1000);
check("the game in front is followed", await page.evaluate(() => document.getElementById("phase").textContent) === "Combat",
  await page.evaluate(() => document.getElementById("phase").textContent));
states = [{ front: true }, null]; await wait(6500);

// a track that stands still while the page runs
const stuckAt = await page.evaluate(() => { const a = window.__a.find(a => a.src && !a.paused); const at = a.currentTime;
  Object.defineProperty(a, "currentTime", { get: () => at, configurable: true }); window.__stuck = a; return at; });
await wait(8500);
now = await playing();
check("a stuck track is started again once, at its place, and the stuck one is silent", now.length === 1 && now[0][1] >= stuckAt
  && now[0][1] < stuckAt + 9 && await page.evaluate(() => !window.__stuck.src || window.__stuck.paused), [stuckAt, now]);
check("still VanaSync's music", replies[0].own === true, replies[0]);
await page.keyboard.press("Tab");
check("no errors on the page", errors.length === 0, errors);
for (const theme of ["crystal", "nox", "vsr", "musicbox"]) { await page.click(`.skin[data-skin="${theme}"]`); await wait(400); await snap("look-" + theme); }
clearInterval(timer); games.forEach(g => g.close()); await browser.close();
console.log(bad ? bad + " FAILED" : "all pass");
process.exit(bad ? 1 : 0);
