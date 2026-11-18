// SPDX-License-Identifier: Apache-2.0
// The assistant's view of a deck, and its write paths.
//
// READ. A slide's text lives in the shape tree inside the render worker, so
// every read is a worker request: `text_length` then `text_slice` per text
// body, exactly the pair the find bar and the format commands use.
//
// WRITE. `insert_shape` creates a shape but cannot fill it — its bridge
// signature is `(index, kind, x, y, cx, cy)` — so a text box is created and then
// filled, as `insertSymbol` in `editor.insert.js` does. The one thing that file
// does not have to solve is finding the new shape's TEXT PART: it relies on
// `selection.selectNode` plus `selection.refresh`, and that list can lag a
// mutation by one read (measured: `refresh` answered with the shapes as they
// were before the insert, so the selection came back empty and a correct insert
// was reported as a failure). This adapter therefore reads the part the way
// `boxes()` does — `text_hit` at the shape's centre — and VERIFIES the write by
// reading the text back, so success is decided by the document, not by a
// highlight that may still be a frame behind.
//
// NOTHING IS DESTRUCTIVE WITHOUT A CHOICE. An answer offers "Insert" always; it
// offers "Replace" only when a text body is selected and the person asks for
// it. That is OpenDoc's card rule (nothing reaches the file until a button is
// pressed) applied to a deck, where the engine has no tracked changes.
import { request, state } from "../editor.core.js";
import * as selection from "../editor.selection.js";
import * as slides from "../editor.slides.js";

/** A text body's text, or "" when it has none or the worker refuses. */
async function bodyText(shape) {
  try {
    const length = await request({ op: "text", fn: "text_length", args: [shape.part, shape.node] }, { priority: 7 });
    const n = Number(length?.value ?? 0);
    if (!n) return "";
    const slice = await request({ op: "text", fn: "text_slice", args: [shape.part, shape.node, 0, n] }, { priority: 7 });
    return String(slice?.value ?? "");
  } catch {
    return "";
  }
}

/** The text bodies on the current slide, selected ones first, each once. */
function textBodies() {
  let shapes = [];
  try {
    shapes = Array.isArray(selection.allShapes()) ? selection.allShapes() : [];
  } catch {
    shapes = [];
  }
  const withText = shapes.filter((shape) => shape && shape.part != null);
  let selected = [];
  try {
    selected = selection.selectedShapes().filter((shape) => shape && shape.part != null);
  } catch {
    selected = [];
  }
  const seen = new Set();
  return [...selected, ...withText].filter((shape) => {
    const key = `${shape.part}:${shape.node}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

/** The selected text body, or null. */
function selectedBody() {
  try {
    const list = selection.selectedShapes().filter((shape) => shape && shape.part != null);
    return list[0] ?? null;
  } catch {
    return null;
  }
}

/** What the model is told about the deck. */
async function context() {
  const deck = state.deck;
  if (!deck) return { title: "The open file is a presentation with no slide open.", body: "" };
  const slide = state.current + 1;
  const bodies = textBodies().slice(0, 40);
  const lines = [];
  for (const shape of bodies) {
    const text = (await bodyText(shape)).trim();
    if (text) lines.push(text);
  }
  const body = [
    `Slide ${slide} of ${deck.count}.`,
    lines.length ? `Text on this slide:\n${lines.join("\n---\n")}` : "This slide has no text yet.",
  ].join("\n\n");
  return { title: `The open file is a presentation: slide ${slide} of ${deck.count}.`, body };
}

/** The box `insert_shape` used for a new text box, in the deck's EMU. */
function newTextBox(deck) {
  return [deck.width * 0.12, deck.height * 0.3, deck.width * 0.76, deck.height * 0.34].map(Math.round);
}

/**
 * The text part of `node` on `index`, from the engine's own hit test at the
 * shape's centre — the same call `boxes()` makes to fill in `part`.
 */
async function partOf(index, node, box) {
  const [x, y, cx, cy] = box;
  const probes = [[x + cx / 2, y + cy / 2], [x + 1, y + 1]];
  for (const [px, py] of probes) {
    try {
      const hit = await request(
        { op: "text", fn: "text_hit", args: [index, Math.round(px), Math.round(py)] },
        { priority: 9 },
      );
      const value = Array.isArray(hit?.value) ? hit.value : null;
      if (value && value.length >= 2 && value[1] === node) return value[0];
    } catch {
      /* try the next probe */
    }
  }
  return null;
}

/**
 * Writes `body` into an existing text body as ONE undo step.
 *
 * `text_replace_all` is the engine's own whole-body write — Outline View edits
 * a title or a body through it for exactly that reason ("one undo step",
 * `editor.views.js`). A `text_delete` followed by a `text_insert` would take
 * two, and undoing an accepted answer would leave the body empty instead of
 * restoring what was there.
 */
async function fill(part, node, body) {
  const done = await request({ op: "text", fn: "text_replace_all", args: [part, node, body] }, { priority: 9 });
  if (done?.undo) selection.noteUndoState(done.undo);
  return bodyText({ part, node });
}

/** True when `text` is what the body now holds (the write is verified, not assumed). */
function landed(expected, actual) {
  return String(actual ?? "").replace(/\r\n?/g, "\n").trimEnd() === String(expected).replace(/\r\n?/g, "\n").trimEnd();
}

/** A new text box holding `body`, the deck equivalent of a paste. */
async function build(body) {
  const index = state.current;
  const deck = state.deck;
  const box = newTextBox(deck);
  const built = await request({ op: "build", fn: "insert_shape", args: [index, 0, ...box] }, { priority: 9 });
  if (built?.undo) selection.noteUndoState(built.undo);
  const node = built?.value;
  if (node == null) return { ok: false, message: "The engine did not create a text box." };

  const part = await partOf(index, node, box);
  if (part == null) {
    return { ok: false, message: "The new text box has no text body to write into." };
  }

  const written = await fill(part, node, body);
  selection.selectNode(node);
  await slides.redrawSlide(index);
  if (!landed(body, written)) {
    return { ok: false, message: "The text did not land in the new text box." };
  }
  return { ok: true, message: `Added a text box on slide ${index + 1}.` };
}

/** `body` replaces the selected text box's text; `message` says what happened. */
async function replaceSelected(shape, body, message = "Replaced the selected text box.") {
  const written = await fill(shape.part, shape.node, body);
  await slides.redrawSlide(state.current);
  if (!landed(body, written)) {
    return { ok: false, message: "The text did not land in the selected text box." };
  }
  return { ok: true, message };
}

/**
 * Adds `text`, without touching anything the person already wrote: a selected
 * text box gets it as a new paragraph, otherwise a new text box is built.
 */
async function insert(text) {
  const body = String(text ?? "").replace(/\r\n?/g, "\n").trimEnd();
  if (!body) return { ok: false, message: "Nothing to insert." };
  if (state.reading) return { ok: false, message: "The deck is in reading view." };
  if (!state.deck) return { ok: false, message: "No slide is open." };

  try {
    const shape = selectedBody();
    if (shape) {
      const existing = await bodyText(shape);
      const joined = existing.trim() ? `${existing.replace(/\s+$/, "")}\n${body}` : body;
      return await replaceSelected(shape, joined, "Added to the selected text box.");
    }
    return await build(body);
  } catch (error) {
    return { ok: false, message: String(error?.message ?? error) };
  }
}

/** Replaces the selected text box outright. Only offered when one is selected. */
async function replace(text) {
  const body = String(text ?? "").replace(/\r\n?/g, "\n").trimEnd();
  if (!body) return { ok: false, message: "Nothing to insert." };
  if (state.reading) return { ok: false, message: "The deck is in reading view." };
  if (!state.deck) return { ok: false, message: "No slide is open." };
  const shape = selectedBody();
  if (!shape) return { ok: false, message: "Select a text box first." };
  try {
    return await replaceSelected(shape, body);
  } catch (error) {
    return { ok: false, message: String(error?.message ?? error) };
  }
}

export const adapter = {
  appName: "OpenPresent",
  insertFormat: "Give plain text for one text box, one idea per line; a blank line starts a new paragraph.",
  context,
  insert,
  replace,
  canReplace: () => !!selectedBody() && !state.reading,
  canEdit: () => !state.reading,
};
