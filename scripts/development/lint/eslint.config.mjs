import parser from "@typescript-eslint/parser";
import hooks from "eslint-plugin-react-hooks";

export default [{
  files: ["**/*.{ts,tsx,mjs}"],
  languageOptions: {parser, parserOptions: {ecmaFeatures: {jsx: true}}},
  plugins: {"react-hooks": hooks},
  rules: {
    "react-hooks/rules-of-hooks": "error",
    "no-dupe-keys": "error",
    "no-unsafe-finally": "error",
    "no-fallthrough": "error",
    "no-unreachable": "error",
    "no-constant-binary-expression": "error",
    "no-async-promise-executor": "error",
    "no-self-assign": "error",
    "no-debugger": "error"
  }
}];
