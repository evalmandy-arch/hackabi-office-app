import preset, { content } from 'frappe-ui/tailwind'
export default {
  presets: [preset],
  content: [...content, './index.html', './src/**/*.{vue,js,ts}'],
  theme: { extend: { colors: { office: { 950: '#101A2B', 900: '#17263B', 700: '#29445E', 100: '#EAF0F6', 50: '#F6F8FB' } } } },
  plugins: []
}
