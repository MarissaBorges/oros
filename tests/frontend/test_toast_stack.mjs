import assert from "node:assert/strict";
import test from "node:test";
import { OrosShell } from "../../frontend/js/shell.js";

test("toast stack keeps five cards and expands only the newest", () => {
  let nextId = 0;
  const stack = {
    children: [],
    setAttribute() {},
    appendChild(card) { card.parent = this; this.children.push(card); },
    get firstElementChild() { return this.children[0]; },
  };
  globalThis.document = {
    createElement() {
      const card = {
        id: ++nextId,
        dataset: {},
        style: { height: "", setProperty() {} },
        setAttribute() {},
        insertAdjacentHTML() {},
        querySelector() { return null; },
        remove() {
          if (this.parent) this.parent.children.splice(this.parent.children.indexOf(this), 1);
          this.parent = null;
        },
      };
      return card;
    },
  };
  const shell = Object.create(OrosShell.prototype);
  shell.store = {
    state: { prefs: { reducedMotion: true, notifStyle: "cosmic-pill" }, focus: { running: false } },
    pushNotification() {},
  };
  shell.currentRoute = "tasks";
  shell.elToastStack = stack;

  for (let i = 1; i <= 6; i++) shell.notifyUser({ title: `Notificação ${i}` });

  assert.deepEqual(stack.children.map((card) => card.id), [2, 3, 4, 5, 6]);
  assert.deepEqual(stack.children.map((card) => card.dataset.toastState), ["compact", "compact", "compact", "compact", "expanded"]);

  stack.children.at(-1)._toastDismiss(false);
  assert.equal(stack.children.at(-1).dataset.toastState, "expanded");
  for (const card of [...stack.children]) card._toastDismiss(false);
});
