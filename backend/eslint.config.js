import js from '@eslint/js'
import globals from 'globals'

/**
 * Lint for the Node API.
 *
 * This exists because `api/routes/efterfragan.js` shipped a call to `one()`
 * that the module never imported. Every store in the routes is faked in the
 * unit tests, so nothing exercised the real module and the route's own catch
 * turned the ReferenceError into a silent 500. `no-undef` catches that class
 * everywhere, including the route files that `npm test` does not reach —
 * HTTP route tests are deliberately out of scope (issue #92).
 */
export default [
  js.configs.recommended,
  {
    files: ['api/**/*.js'],
    languageOptions: {
      ecmaVersion: 2023,
      sourceType: 'module',
      globals: {
        ...globals.node,
      },
    },
    rules: {
      // Unused function arguments are load-bearing here: `orphanFallback` is
      // part of the admin-sync request contract the Python ETL still sends,
      // and Express handlers take `(req, res)` whether or not both are read.
      // A leading underscore marks a binding that exists only to be dropped,
      // as when a test destructures one field away from a fixture.
      'no-unused-vars': [
        'error',
        { args: 'none', varsIgnorePattern: '^_', ignoreRestSiblings: true },
      ],
    },
  },
]
