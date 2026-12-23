module.exports = {
  root: true,
  env: {
    browser: true,
    es2022: true,
  },
  parserOptions: {
    ecmaVersion: 2022,
    sourceType: 'module',
    ecmaFeatures: {
      jsx: true,
    },
  },
  plugins: ['react', 'react-hooks'],
  settings: {
    react: {
      version: 'detect',
    },
  },
  rules: {
    'no-undef': 'error',
    'react/jsx-no-undef': 'error',
    'react/jsx-uses-vars': 'error',
  },
  ignorePatterns: [
    'dist/',
    'dist.next/',
    'dist.prev/',
    'node_modules/',
    'coverage/',
    'src/pages/mockups/QsseFncRaLabMockupPage.jsx',
    'public/',
  ],
  overrides: [
    {
      files: ['**/*.test.js', '**/*.test.mjs', '**/*.mjs', 'vite.config.js', 'tailwind.config.js', 'postcss.config.js', '.eslintrc.cjs'],
      env: {
        node: true,
      },
    },
  ],
}
