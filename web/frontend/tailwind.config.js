export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  corePlugins: { preflight: false },
  theme: { extend: { colors: { brand: { 50: '#f1f8f4', 100: '#dcefe3', 500: '#6fae8a', 600: '#559a73', 700: '#437c5c' }, sky: { 50: '#f0f7fc', 100: '#dcecf8' } } } },
}
