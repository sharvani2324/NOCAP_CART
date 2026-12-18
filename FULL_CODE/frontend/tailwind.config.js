/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        nocap: {
          black: '#151515',
          graphite: '#252525',
          charcoal: '#252525',
          champagne: '#C8B99A',
          ivory: '#F3EFE7',
          stone: '#A9A39A',
          muted: '#A9A39A',
        },
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', 'system-ui', 'sans-serif'],
        serif: ['"Fraunces"', 'Georgia', 'serif'],
        mono: ['"JetBrains Mono"', 'monospace'],
      },
    },
  },
  plugins: [],
}
