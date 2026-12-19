/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: '#0B0B0D',
        ruby: '#A6102B',
        'ruby-deep': '#7A0B20',
        rec: '#FF1F3D',
        cream: '#F3E9DC',
        warm: '#FAF7F4',
        line: '#E7E2DD',
        muted: '#4B5563',
      },
    },
  },
  plugins: [],
};
