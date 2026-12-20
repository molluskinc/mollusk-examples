// Lint for the whole example (run from leaflet/: npm run lint does that).
"use strict";
const js = require("@eslint/js");
const globals = require("globals");

module.exports = [
  { ignores: ["**/node_modules/**", "python/**"] },
  js.configs.recommended,
  { files: ["node/**/*.js", "test/**/*.js"], languageOptions: { sourceType: "commonjs", globals: globals.node } },
  {
    files: ["public/**/*.js"],
    languageOptions: { sourceType: "script", globals: { ...globals.browser, L: "readonly", module: "writable" } },
  },
];
