// (0.23.0, NØX's freeze report) a track that stands still while the page runs is started again at its place; and the
// mini player's setting is off unless chosen.
import test from "node:test";
import assert from "node:assert/strict";
import { Mixer } from "../app/audio.js";
import { hudSettings } from "../app/core.js";

globalThis.requestAnimationFrame = () => 0;
globalThis.cancelAnimationFrame = () => {};
const element = () => ({ currentTime: 0, duration: 200, volume: 0, paused: true, ended: false, readyState: 4, networkState: 1,
  src: "x", async play() { this.paused = false; }, pause() { this.paused = true; }, load() {}, removeAttribute() { this.src = ""; } });
const target = { key: "radio/1", id: "a", channel: "radio", ownership: "custom", match: null, loop: false, position: 0 };
async function playing() {
  const made = [];
  const errors = [];
  const mixer = new Mixer({ changed() {}, ended() {}, error: (t, why) => errors.push(why) },
    async () => { const a = element(); made.push(a); return a; }, () => null);
  await mixer.reconcile([target], { a: true }, 0);
  return { mixer, made, errors };
}

test("a moving track is never stuck", async () => {
  const { mixer, made } = await playing();
  for (let t = 0; t < 60000; t += 250) {
    made[0].currentTime += 0.25;
    assert.equal(mixer.stalled(t), null);
  }
});

test("six seconds in one place is stuck, said once per count; the place is told", async () => {
  const { mixer, made } = await playing();
  made[0].currentTime = 42;
  let first = null;
  for (let t = 0; t < 6500 && first === null; t += 250) if (mixer.stalled(t)) first = t;
  assert.equal(first, 6000);
  assert.equal(mixer.stalled(6250), null);
});

test("a PC that slept, a track that ended and nothing playing are not stuck", async () => {
  const { mixer, made } = await playing();
  mixer.stalled(0);
  mixer.stalled(2500);
  assert.equal(mixer.stalled(3600000), null);
  made[0].ended = true;
  for (let t = 3600000; t < 3620000; t += 250) assert.equal(mixer.stalled(t), null);
  mixer.stop();
  assert.equal(mixer.stalled(4000000), null);
});

test("started again: a fresh element at the same place, the stuck one silent, one at a time", async () => {
  const { mixer, made } = await playing();
  made[0].currentTime = 42;
  await mixer.restart({ a: true });
  assert.equal(made.length, 2);
  assert.equal(made[1].currentTime, 42);
  assert.deepEqual([made[0].paused, made[0].src, made[1].paused], [true, "", false]);
  assert.equal(mixer.decks().length, 1);
  await mixer.reconcile([target], { a: true }, 0);          // the ordinary rules go on with it
  assert.equal(made.length, 2);
});

test("the mini player is off unless chosen", () => {
  assert.equal(hudSettings({}).mini, false);
  assert.equal(hudSettings({ mini: "yes" }).mini, false);
  assert.equal(hudSettings({ mini: true }).mini, true);
});
