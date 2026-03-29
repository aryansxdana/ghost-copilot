/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ['./src/renderer/**/*.{ts,tsx,html}'],
  theme: {
    extend: {
      colors: {
        ghost: {
          bg:      '#0f0f14',
          surface: '#1a1a24',
          border:  'rgba(255,255,255,0.08)',
          text:    '#e2e8f0',
          muted:   '#94a3b8',
          accent:  '#6366f1',
          success: '#22c55e',
          warn:    '#f59e0b',
        },
      },
      borderRadius: { xl: '12px', '2xl': '16px' },
      backdropBlur: { ghost: '12px' },
    },
  },
  plugins: [],
}
