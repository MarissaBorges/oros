import assert from "node:assert/strict";
import test from "node:test";
import { mountLuminousOrb } from "../../frontend/js/luminous-orb.js";

test("immersion keeps dashboard drawing density at a larger size", () => {
  const previous = {
    document: globalThis.document,
    window: globalThis.window,
    getComputedStyle: globalThis.getComputedStyle,
    cancelAnimationFrame: globalThis.cancelAnimationFrame,
  };
  const transforms = [];
  const canvas = {
    clientWidth: 729,
    clientHeight: 729,
    style: {},
    setAttribute() {},
    addEventListener() {},
    getContext() { return { setTransform(...args) { transforms.push(args); } }; },
    remove() {},
  };
  const frame = { style: {}, insertBefore(child) { child.parentElement = this; } };
  const svg = { style: {}, parentNode: frame, getAttribute() { return null; } };
  globalThis.document = {
    hidden: true,
    documentElement: {},
    createElement() { return canvas; },
    addEventListener() {},
    removeEventListener() {},
  };
  globalThis.window = { devicePixelRatio: 1, addEventListener() {}, removeEventListener() {} };
  globalThis.getComputedStyle = () => ({ position: "relative", getPropertyValue() { return ""; } });
  globalThis.cancelAnimationFrame = () => {};

  try {
    const core = mountLuminousOrb(svg, { densityReferenceSize: 276 * 1.5 });
    assert.equal(canvas.width, 729);
    assert.equal(canvas.height, 729);
    assert.equal(transforms.at(-1)[0], 729 / 414);
    core.destroy();
  } finally {
    Object.assign(globalThis, previous);
  }
});
