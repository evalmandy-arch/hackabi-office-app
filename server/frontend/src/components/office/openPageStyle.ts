/**
 * Shared File ▸ Open styling for the engine frames.
 *
 * The rail rules are injected into Writer, Present and Sheets so the left
 * navigation reads the same in all three: Present's 40px pitch and aligned
 * icon/label row, with a vivid blue accent instead of the engine colours.
 * Nothing here changes behaviour; it only restyles the buttons the engines
 * already own.
 */
export const OPEN_BLUE = '#1e40af'
export const RAIL_STYLE_ID = 'suite-file-rail-style'

export const RAIL_STYLE = `
:root {
  --suite-open-blue: ${OPEN_BLUE};
  --suite-open-blue-strong: #1e3a8a;
}
/* The rail keeps Present's filled-column pigmentation, but in the vivid
   Suite blue. The current row is the solid accent. */
.rb-rail,
.file-page-inner {
  background: var(--suite-open-blue-strong);
  color: #ffffff;
}
.rb-rail-item,
.file-page-inner .file-page-item {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 0.75rem;
  box-sizing: border-box;
  min-height: 2.5rem;
  padding: 0 0.875rem;
  border: 0;
  border-radius: 0.375rem;
  background: transparent;
  color: #ffffff;
  font: inherit;
  font-size: 0.875rem;
  font-weight: 600;
  line-height: 1.2;
  text-align: left;
}
.rb-rail-item .rb-ico,
.file-page-inner .file-page-item .rb-ico,
.file-page-inner .file-page-item .ms {
  flex: none;
  width: 1.25rem;
  height: 1.25rem;
  font-size: 1.25rem;
  color: inherit;
}
.rb-rail-item:hover,
.file-page-inner .file-page-item:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.14);
}
.rb-rail-item.is-on,
.rb-rail-item[aria-current="page"],
.file-page-inner .file-page-item[aria-current="true"] {
  background: var(--suite-open-blue);
  color: #ffffff;
}
.rb-rail-item:focus-visible,
.file-page-inner .file-page-item:focus-visible {
  outline: 2px solid #ffffff;
  outline-offset: -2px;
}
`
