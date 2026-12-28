/**
 * OpenDoc's Home ribbon, expressed in the shared Suite ribbon shell (0035).
 *
 * The control ids are the engine's own — nothing here owns a command. The
 * shared renderer draws Present's band (real rows of controls, group captions,
 * width-driven folding); this file only says which of Doc's controls belong in
 * which group and how a click reaches the original handler.
 */
import { installSuiteRibbon } from './suite_ribbon.mjs';

const L = (id, icon, label) => ({ kind: 'large', id, icon, label });
const S = (id, icon, label) => ({ kind: 'small', id, icon, label, text: true });
const I = (id, icon, label) => ({ kind: 'small', id, icon, label });
const C = (id, label, width, value, input = false) => ({ kind: 'combo', id, label, width, value, input });
const R = (...rows) => rows;

const FONT_NAME = (original) => (original?.title || '').replace(/^Font:\s*/, '');

const GROUPS = [
  { label: 'Undo', fold: 10, icon: 'arrow_undo', items: [
    R([I('undoBtn', null, 'Undo')], [I('redoBtn', null, 'Redo')]),
  ] },
  { label: 'Clipboard', fold: 6, icon: 'clipboard_paste', items: [
    L('pasteBtn', null, 'Paste'),
    R([S('cutBtn', null, 'Cut')], [S('copyBtn', null, 'Copy')], [S('formatPainter', null, 'Format painter')]),
  ] },
  { label: 'Styles', fold: 7, icon: 'text_edit_style', items: [
    L('stylesTrigger', 'text_edit_style', 'Paragraph style'),
    R([I('clearFormatting', null, 'Clear formatting')], [I('fontAdvancedBtn', null, 'Font')]),
  ] },
  { label: 'Font', fold: 9, icon: 'text_font', items: [
    R(
      [C('fontFamily', 'Font', 144, FONT_NAME), C('fontSize', 'Size', 64, (o) => o?.value || '', true), I('textColor', 'text_color', 'Text color'), I('highlight', 'highlight', 'Highlight color')],
      [I('bold', 'text_bold', 'Bold'), I('italic', 'text_italic', 'Italic'), I('underline', 'text_underline', 'Underline'), I('strike', 'text_strikethrough', 'Strikethrough'), I('subscript', null, 'Subscript'), I('superscript', null, 'Superscript'), I('changeCaseBtn', 'text_change_case', 'Change case'), I('underlineMenuBtn', 'text_underline', 'Underline style and color'), I('growFont', null, 'Increase font size'), I('shrinkFont', null, 'Decrease font size')],
    ),
  ] },
  { label: 'Paragraph', fold: 8, icon: 'text_align_left', items: [
    R(
      [I('bulletList', null, 'Bulleted list'), I('bulletListMenuBtn', null, 'Bullet style'), I('numberedList', null, 'Numbered list'), I('numberedListMenuBtn', null, 'Numbering format'), I('checkList', null, 'Checklist'), I('indentDec', null, 'Decrease indent'), I('indentInc', null, 'Increase indent'), I('spacingBtn', null, 'Line and paragraph spacing')],
      [I('alignStart', null, 'Align left'), I('alignCenter', null, 'Center'), I('alignEnd', null, 'Align right'), I('alignJustify', null, 'Justify'), I('restartList', null, 'Restart numbering at 1'), I('continueList', null, 'Continue previous numbering'), I('paraOptsBtn', null, 'Paragraph properties')],
    ),
  ] },
  { label: 'Insert', fold: 5, icon: 'shapes', items: [
    L('insertTableBtn', null, 'Insert table'),
    L('insertPictureBtn', 'image_add', 'Insert picture'),
    L('insertBreaksBtn', 'document_page_break', 'Insert page break'),
  ] },
  { label: 'Editing', fold: 4, icon: 'search', items: [
    R([S('findBtn', null, 'Find')], [S('replaceBtn', null, 'Replace')], [S('selectAllBtn', 'select_object', 'Select all')], [I('formattingMarksBtn', null, 'Formatting marks'), I('formattingMarksMenuBtn', null, 'Choose formatting marks')]),
  ] },
  { label: 'AI', fold: 3, icon: 'sparkle', items: [
    L('homeAiBtn', 'sparkle', 'Ask AI'),
  ] },
  { label: 'Design', fold: 2, icon: 'style_guide', items: [
    L('settingsBtn', 'settings', 'View options'),
    L('themeBtn', 'style_guide', 'Theme'),
  ] },
];

/** A synthesized control never owns a command: it forwards to the original. */
function dispatch(id, button) {
  // 'Select all' is a command, not a DOM control: run it through the engine's
  // host command gate (edit.selectAll is ungated in host_contract.mjs).
  if (id === 'selectAllBtn') {
    void window.opendoc?.execute?.('edit.selectAll');
    return;
  }
  // Theme lives inside Settings: open Settings, then focus the theme selector.
  if (id === 'themeBtn') {
    const settings = document.getElementById('settingsBtn');
    if (!settings || settings.disabled) return;
    settings.click();
    requestAnimationFrame(() => document.getElementById('themeSeg')?.querySelector('button')?.focus?.());
    return;
  }
  const original = document.getElementById(id);
  if (!original) {
    // A few controls are created when their panel is first opened. Say so
    // rather than painting a button that does nothing.
    button.title = 'Not available in this editor';
    return;
  }
  if (original.disabled) return;
  if (original.tagName === 'INPUT') {
    original.focus();
    original.select?.();
    return;
  }
  original.click();
}

export function installPresentHomeRibbon() {
  const panel = document.querySelector('#panelHome');
  if (!panel || panel.dataset.suiteRibbon === '1') return;
  for (const group of panel.querySelectorAll('.rgroup')) group.dataset.presentHidden = '1';
  installSuiteRibbon({ panel, groups: GROUPS, dispatch });
}
