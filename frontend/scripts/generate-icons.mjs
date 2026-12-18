import { mkdir, readFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import sharp from "sharp";

const scriptDirectory = dirname(fileURLToPath(import.meta.url));
const projectDirectory = dirname(scriptDirectory);
const phosphorDirectory = join(
  projectDirectory,
  "node_modules",
  "@phosphor-icons",
  "core",
  "assets",
);
const outputDirectory = join(projectDirectory, "src", "static", "icons");

/**
 * 只生成代码实际用到的 name/tone 组合。
 * 新增图标用法时在这里登记；`tests/icon.test.ts` 会扫描静态引用，漏登记会直接失败。
 * `user` / `storefront` 目前只作为 legacy alias 的目标保留默认 navy。
 */
const iconTones = {
  "arrow-right": ["muted", "navy", "primary", "white"],
  "bell-simple": ["navy", "primary"],
  buildings: ["danger", "muted", "navy", "primary", "white"],
  car: ["danger", "muted", "primary", "white"],
  "caret-down": ["muted", "navy", "primary", "white"],
  "chart-bar": ["danger", "muted", "primary", "success"],
  "check-circle": ["danger", "muted", "navy", "primary", "success", "white"],
  "chat-circle-text": ["primary"],
  copy: ["primary", "warning"],
  "crown-simple": ["muted", "navy", "white"],
  "download-simple": ["navy"],
  "file-xls": ["muted", "navy", "primary", "white"],
  "gear-six": ["danger", "muted", "navy", "primary", "white"],
  hourglass: ["muted", "primary"],
  "identification-card": ["primary", "white"],
  "lock-simple": ["danger", "muted", "navy", "primary", "success", "white"],
  "magnifying-glass": ["muted"],
  "map-pin": ["muted", "navy", "primary", "white"],
  plus: ["danger", "muted", "navy", "primary", "white"],
  "shield-check": ["muted", "primary"],
  "sign-out": ["danger"],
  storefront: ["navy"],
  "trend-up": ["danger", "muted", "navy", "primary", "white"],
  "upload-simple": ["navy", "white"],
  user: ["navy"],
  "user-circle-gear": ["muted"],
  users: ["danger", "muted", "primary"],
  "warning-circle": ["muted", "navy", "primary", "white"],
  "x-circle": ["danger", "muted", "navy", "primary", "white"],
};

const featureChipIconNames = [
  "person-simple-walk",
  "person-simple",
  "paw-print",
  "wheelchair",
  "house-simple",
  "car-simple",
];

const tones = {
  danger: "#b42318",
  muted: "#64748b",
  navy: "#14213d",
  primary: "#1d4ed8",
  success: "#16794c",
  warning: "#ff8c00",
  white: "#f8fafc",
};

const tabBarTones = {
  inactive: "#8b8782",
  active: "#b94834",
};

const tabBarIconNames = ["buildings", "storefront", "car", "chart-bar", "user"];

async function renderIcon(name, tone, color) {
  const source = await readFile(join(phosphorDirectory, "regular", `${name}.svg`), "utf8");
  const colored = source.replaceAll("currentColor", color);
  await sharp(Buffer.from(colored))
    .resize(96, 96, { fit: "contain" })
    .png({ compressionLevel: 9, palette: true })
    .toFile(join(outputDirectory, `${name}-${tone}.png`));
}

async function renderTabIcon(name, selected) {
  const style = selected ? "fill" : "regular";
  const fileName = selected ? `${name}-fill.svg` : `${name}.svg`;
  const color = selected ? tabBarTones.active : tabBarTones.inactive;
  const source = await readFile(join(phosphorDirectory, style, fileName), "utf8");
  const colored = source.replaceAll("currentColor", color);
  await sharp(Buffer.from(colored))
    .resize(81, 81, { fit: "contain" })
    // 微信原生 tabBar 对索引色（palette）PNG 的透明通道兼容性不稳定，
    // 使用标准 RGBA PNG，避免文字可见但图标加载为空。
    .ensureAlpha()
    .png({ compressionLevel: 9, palette: false })
    .toFile(join(outputDirectory, `tab-${name}${selected ? "-selected" : ""}.png`));
}

await mkdir(outputDirectory, { recursive: true });
await Promise.all(
  Object.entries(iconTones).flatMap(([name, nameTones]) =>
    nameTones.map((tone) => renderIcon(name, tone, tones[tone])),
  ),
);
await Promise.all(
  featureChipIconNames.map((name) => renderIcon(name, "navy", tones.navy)),
);
await Promise.all(
  tabBarIconNames.flatMap((name) => [
    renderTabIcon(name, false),
    renderTabIcon(name, true),
  ]),
);

const iconCount = Object.values(iconTones).reduce((total, nameTones) => total + nameTones.length, 0);
console.log(
  `Generated ${iconCount + featureChipIconNames.length + tabBarIconNames.length * 2} icon assets.`,
);
