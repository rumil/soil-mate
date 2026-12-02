// Bundles the cards (with Lit) into the one script the integration serves (D-078).
import { build } from "esbuild";

await build({
  entryPoints: ["src/index.ts"],
  bundle: true,
  format: "esm",
  target: "es2022",
  minify: true,
  legalComments: "eof",
  outfile: "../custom_components/soil_mate/frontend/soil-mate-cards.js",
  banner: { js: "// Soil Mate cards. Source: cards/ in https://github.com/rumil/soil-mate (MIT)." },
  logLevel: "info",
});
