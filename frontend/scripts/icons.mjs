// public/icon.svg → PNG 아이콘들. 실행: ./scripts/icons.sh (Playwright 컨테이너 안에서 Chromium으로 그린다)
// - icon-192.png, icon-512.png: 설치 아이콘
// - icon-maskable-512.png: 안드로이드가 원·둥근 사각형으로 잘라도 그림이 안 잘리게 80% 크기로 가운데 배치
// - apple-touch-icon.png (180): 아이폰 홈 화면
import { chromium } from "@playwright/test";
import { readFileSync } from "node:fs";

const svg = readFileSync("public/icon.svg", "utf8");
const bg = 'linear-gradient(135deg,#1fd0a6,#3fb6ec)';
const page = await (await chromium.launch()).newPage();

async function render(file, size, scale = 1) {
  const inner = Math.round(size * scale);
  await page.setViewportSize({ width: size, height: size });
  await page.setContent(
    `<body style="margin:0;width:${size}px;height:${size}px;background:${bg};display:flex;align-items:center;justify-content:center">` +
      `<div style="width:${inner}px;height:${inner}px">${svg.replace("<svg ", `<svg width="${inner}" height="${inner}" `)}</div></body>`,
  );
  await page.screenshot({ path: `public/${file}`, omitBackground: false });
  console.log("wrote", file);
}

await render("icon-192.png", 192);
await render("icon-512.png", 512);
await render("icon-maskable-512.png", 512, 0.8);
await render("apple-touch-icon.png", 180);
process.exit(0);
