import {copyFile} from "node:fs/promises"
for (const [source,name] of [
  ["node_modules/react/umd/react.production.min.js","react.js"],
  ["node_modules/react-dom/umd/react-dom.production.min.js","react-dom.js"],
  ["src/index.html","index.html"],["src/studio.css","studio.css"]
]) await copyFile(source,"dist/"+name)
