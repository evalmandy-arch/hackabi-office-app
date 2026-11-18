// SPDX-License-Identifier: Apache-2.0
// The assistant's view of a spreadsheet, and its one write path.
//
// READ. The engine keeps the grid in WebAssembly, so there is no document
// object to walk: `session_cell_input` is the formula bar's own read — the text
// the person would see if they selected the cell — and `session_sheet_names`
// names the tabs. Two windows are read, the selection and the top-left corner,
// because that is what a question about "this sheet" is nearly always about.
//
// WRITE. `session_paste_tsv` is the clipboard's own write: filled cells, one row
// per line, one cell per tab, formulas live. Using it rather than a per-cell
// setter means the write behaves exactly as a paste, including its recalculation
// and its single undo step. `draw()` is the repaint the clipboard calls too.
import { draw, state, wasm } from "../editor.core.js";

const COL_LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";

/** The A1 name of a cell. Pure. */
export function a1(row, col) {
  let name = "";
  let n = col + 1;
  while (n > 0) {
    const rem = (n - 1) % 26;
    name = COL_LETTERS[rem] + name;
    n = Math.floor((n - 1) / 26);
  }
  return `${name}${row + 1}`;
}

/** One cell's input text, or "" — never throws on an empty cell. */
function cellInput(sheet, row, col) {
  try {
    return String(wasm.session_cell_input(sheet, row, col) ?? "");
  } catch {
    return "";
  }
}

/** The sheet names, in tab order, or a fallback for the active one. */
function sheetNames() {
  try {
    const list = JSON.parse(wasm.session_sheet_names());
    return Array.isArray(list) ? list.map(String) : [];
  } catch {
    return [];
  }
}

/** Whether the active sheet is protected against edits. */
function protectedSheet() {
  try {
    // `session_sheet_protected()` takes no argument and returns one flag per
    // sheet as a JSON array — `editor.sheets.js` reads it the same way. Passing
    // the sheet index here (as the per-sheet getters do) would compare against
    // an ignored argument and report every sheet protected.
    const flags = JSON.parse(wasm.session_sheet_protected());
    return Array.isArray(flags) ? !!flags[state.sheet] : false;
  } catch {
    return false;
  }
}

/** A window of the grid as `ADDRESS=value` lines, empties omitted. */
function window(rows, cols) {
  const sheet = state.sheet;
  const lines = [];
  for (let r = rows.r0; r <= rows.r1; r += 1) {
    const parts = [];
    for (let c = cols.c0; c <= cols.c1; c += 1) {
      const text = cellInput(sheet, r, c);
      if (!text) continue;
      parts.push(`${a1(r, c)}=${text.replace(/\s*\n\s*/g, " ⏎ ")}`);
    }
    if (parts.length) lines.push(parts.join("   "));
  }
  return lines;
}

/** The selection's bounding box, clamped so one ask cannot walk a whole sheet. */
function selectionBox() {
  const { sel, anchor } = state;
  const r0 = Math.max(0, Math.min(sel.row, anchor.row));
  const r1 = Math.max(0, Math.max(sel.row, anchor.row));
  const c0 = Math.max(0, Math.min(sel.col, anchor.col));
  const c1 = Math.max(0, Math.max(sel.col, anchor.col));
  return { r0, r1: Math.min(r1, r0 + 59), c0, c1: Math.min(c1, c0 + 19) };
}

/** What the model is told about the file. */
function context() {
  const names = sheetNames();
  const active = names[state.sheet] ?? `Sheet${state.sheet + 1}`;
  const box = selectionBox();
  const selection = a1(box.r0, box.c0) === a1(box.r1, box.c1)
    ? a1(box.r0, box.c0)
    : `${a1(box.r0, box.c0)}:${a1(box.r1, box.c1)}`;

  const selected = window(box, box);
  const corner = window({ r0: 0, r1: 19 }, { c0: 0, c1: 7 })
    .filter((line) => !selected.some((s) => s.slice(0, s.indexOf("=")) === line.slice(0, line.indexOf("="))));

  const body = [
    `Workbook: "${active}" is the active sheet${names.length > 1 ? ` (${names.join(", ")})` : ""}.`,
    `Selection: ${selection}.`,
    selected.length ? `Cells in the selection:\n${selected.join("\n")}` : "The selection is empty.",
    corner.length ? `Cells in the top-left corner:\n${corner.join("\n")}` : "",
  ]
    .filter(Boolean)
    .join("\n\n");

  return { title: `The open file is a spreadsheet: sheet "${active}", selection ${selection}.`, body };
}

/** A markdown table the model wrote, as the TSV a paste expects, or null. */
function pipeTable(text) {
  const lines = text.split("\n").map((line) => line.trim()).filter(Boolean);
  if (lines.length < 2) return null;
  if (!lines.every((line) => line.startsWith("|") && line.endsWith("|"))) return null;
  const rows = lines
    .map((line) => line.slice(1, -1).split("|").map((cell) => cell.trim()))
    // A markdown rule row (`|---|---|`) is not data.
    .filter((cells) => !cells.every((cell) => /^:?-{2,}:?$/.test(cell)));
  return rows.length ? rows.map((cells) => cells.join("\t")).join("\n") : null;
}

/** Writes `text` at the anchor cell, as a paste would. */
function insert(text) {
  const clean = String(text ?? "").replace(/\r\n?/g, "\n").trimEnd();
  if (!clean) return Promise.resolve({ ok: false, message: "Nothing to insert." });
  if (protectedSheet()) return Promise.resolve({ ok: false, message: "This sheet is protected." });
  const tsv = pipeTable(clean) ?? clean;
  const at = a1(state.sel.row, state.sel.col);
  try {
    wasm.session_paste_tsv(state.sheet, state.sel.row, state.sel.col, tsv);
    draw();
  } catch (error) {
    return Promise.resolve({ ok: false, message: String(error?.message ?? error) });
  }
  return Promise.resolve({ ok: true, message: `Written at ${at}.` });
}

export const adapter = {
  appName: "OpenCalc",
  insertFormat: "Give a tab-separated table (one row per line, cells separated by tabs) or a single value; a formula starts with =.",
  context,
  insert,
  canEdit: () => !protectedSheet(),
};
