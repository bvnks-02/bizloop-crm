/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        brand: { DEFAULT: '#7C3AED', dark: '#6D28D9' },
        amber: { DEFAULT: '#F59E0B', 50: '#FFFBEB', 300: '#FCD34D', 700: '#B45309', 900: '#78350F' },
        midnight: '#0F1026',
        ink: {
          50: '#F4F4F6', 100: '#EBEBEF', 200: '#D9D9E0', 300: '#B9B9C6', 400: '#8E8EA0', 500: '#6B6B7E',
          600: '#4F4F60', 700: '#3A3A48', 800: '#26262F', 900: '#1F2028', 950: '#15161D',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        display: ['"Space Grotesk"', 'Inter', 'system-ui', 'sans-serif'],
      },
    },
  },
  plugins: [],
};
