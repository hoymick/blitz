// Render Blitz brand rasters from brand/*.svg with Playwright (run: node scripts/brand_assets.js).
// Writes blitz/static/{apple-touch-icon.png, icon-512.png, icon-16/32/48.png, og-image.png} and
// editors/vscode/icon.png (128 px). favicon.ico is assembled by scripts/brand_ico.py.
const path = require("path");
const fs = require("fs");
const { chromium } = require(process.env.PLAYWRIGHT || "/Users/user/.nvm/versions/node/v24.12.0/lib/node_modules/playwright");
const ROOT = path.resolve(__dirname, "..");
const fav = fs.readFileSync(path.join(ROOT, "brand", "favicon.svg"), "utf8");
const logo = fs.readFileSync(path.join(ROOT, "brand", "logo.svg"), "utf8");
(async () => {
  const b = await chromium.launch();
  const icon = async (size, out) => {
    const p = await b.newPage({ viewport: { width: size, height: size } });
    await p.setContent(`<html><body style="margin:0;background:transparent">${fav.replace("<svg ", `<svg width="${size}" height="${size}" `)}</body></html>`);
    await p.screenshot({ path: out, omitBackground: true, clip: { x: 0, y: 0, width: size, height: size } });
    await p.close();
  };
  const S = path.join(ROOT, "blitz", "static");
  for (const [s, f] of [[180, "apple-touch-icon.png"], [512, "icon-512.png"], [16, "icon-16.png"], [32, "icon-32.png"], [48, "icon-48.png"]]) await icon(s, path.join(S, f));
  await icon(128, path.join(ROOT, "editors", "vscode", "icon.png"));
  // og:image 1200x630: logo + the headline
  const p = await b.newPage({ viewport: { width: 1200, height: 630 } });
  await p.setContent(`<html><head><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@600;700;800&display=swap"></head>
    <body style="margin:0;width:1200px;height:630px;background:#FFFFFF;font-family:Inter,'Segoe UI',Helvetica,Arial,sans-serif;display:flex;flex-direction:column;justify-content:center;padding:0 88px;box-sizing:border-box;border-top:14px solid #FF5B1F">
      <div style="height:72px">${logo.replace("<svg ", '<svg height="72" ')}</div>
      <div style="margin-top:44px;font-size:56px;line-height:1.1;font-weight:700;letter-spacing:-0.03em;color:#0F172A">Your agent says the tests pass.<br>Blitz checks whether they'd<br>catch a bug.</div>
      <div style="margin-top:28px;font-size:26px;color:#475569">Mutation testing that writes the missing tests and proves each one works.</div>
    </body></html>`, { waitUntil: "networkidle" });
  await p.screenshot({ path: path.join(S, "og-image.png") });
  await b.close();
  console.log("rasters written");
})();
