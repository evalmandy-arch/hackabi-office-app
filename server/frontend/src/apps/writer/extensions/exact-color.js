// The editor keeps text colour as a name from a fixed palette and renders it as
// `color: var(--prose-color-blue)`. Word does not work that way: every run carries an
// arbitrary hex. On the way in, the palette extension snaps that hex to the nearest
// name -- and a dark navy (#376091) is nearest to "gray", which the palette treats as
// "no colour", so imported headings came out black.
//
// This replaces that extension with one that understands both forms. A palette name
// still renders as the CSS variable, so the toolbar and light/dark mode keep working;
// anything else is kept exactly as Word wrote it.
import { Extension } from '@tiptap/core'

export const NAMED_TEXT_COLORS = {
  black: '#000000',
  red: '#dc2626',
  blue: '#1579D0',
  green: '#16a34a',
  yellow: '#ca8a04',
  orange: '#ea580c',
  purple: '#9333ea',
  pink: '#db2777',
  gray: '#6b7280',
  indigo: '#4f46e5',
  teal: '#0d9488',
  cyan: '#06b6d4',
}

// A declaration of `color` only: `background-color` must not be mistaken for it.
const COLOR_DECLARATION = /(?:^|;)\s*color\s*:\s*([^;]+)/i

const asHex = (value) => {
  const hex = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(value)
  if (hex) {
    const digits = hex[1].toLowerCase()
    return digits.length === 3
      ? `#${digits.split('').map((digit) => digit + digit).join('')}`
      : `#${digits}`
  }
  const rgb = /^rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)/i.exec(value)
  if (rgb) {
    return (
      '#' +
      [1, 2, 3]
        .map((index) => Number(rgb[index]).toString(16).padStart(2, '0'))
        .join('')
    )
  }
  return null
}

const paletteName = (value) =>
  value && NAMED_TEXT_COLORS[value] ? value : null

export const ExactColor = Extension.create({
  name: 'exactColor',

  addOptions() {
    return { types: ['textStyle'] }
  },

  addGlobalAttributes() {
    return [
      {
        types: this.options.types,
        attributes: {
          color: {
            default: null,
            parseHTML: (element) => {
              const style = element.getAttribute('style')
              const value = style && COLOR_DECLARATION.exec(style)?.[1]?.trim()
              if (!value) return null
              const variable = /^var\(--prose-color-([a-z]+)\)$/i.exec(value)
              if (variable) return variable[1].toLowerCase()
              return asHex(value)
            },
            renderHTML: (attributes) => {
              if (!attributes.color) return {}
              return {
                style: paletteName(attributes.color)
                  ? `color: var(--prose-color-${attributes.color})`
                  : `color: ${attributes.color}`,
              }
            },
          },
        },
      },
    ]
  },

  addCommands() {
    return {
      setColorByName:
        (colorName) =>
        ({ chain }) => {
          if (!paletteName(colorName)) {
            console.warn(`Color "${colorName}" is not a palette colour`)
            return false
          }
          return chain().setMark('textStyle', { color: colorName }).focus().run()
        },
      unsetColor:
        () =>
        ({ chain }) =>
          chain()
            .setMark('textStyle', { color: null })
            .removeEmptyTextStyle()
            .run(),
    }
  },
})
