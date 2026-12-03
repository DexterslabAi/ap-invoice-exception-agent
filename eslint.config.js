const js = require("@eslint/js");
const globals = require("globals");

module.exports = [
  { ignores: ["docs/vendor/**", "docs/sample-data.js", "node_modules/**"] },
  js.configs.recommended,
  {
    files: ["docs/**/*.js"],
    languageOptions: { ecmaVersion: 2023, sourceType: "script", globals: { ...globals.browser, XLSX: "readonly" } },
  },
  {
    files: ["tests/ui/**/*.js", "eslint.config.js", "lighthouserc.js"],
    languageOptions: { ecmaVersion: 2023, sourceType: "commonjs", globals: { ...globals.node, APApp: "readonly", APEngine: "readonly", XLSX: "readonly", location: "readonly", document: "readonly", window: "readonly", axe: "readonly" } },
  },
];
