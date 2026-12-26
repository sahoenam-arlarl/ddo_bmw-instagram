// 사용법: node scripts/cutout.mjs posts/<날짜>/photos/사진.jpg ...
// 사진에서 차만 골라 옆에 <사진이름>.mask.png(차는 흰색, 배경은 검은색)로 저장한다.
// 한 번만 준비: npm install --no-save @imgly/background-removal-node@1.4.5
import { readFileSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { segmentForeground } from "@imgly/background-removal-node";

for (const photo of process.argv.slice(2)) {
  const cut = await segmentForeground(new Blob([readFileSync(photo)], { type: "image/jpeg" }), { model: "medium", output: { format: "image/png" } });
  const out = photo.replace(/\.jpe?g$/i, ".mask.png");
  writeFileSync(out, Buffer.from(await cut.arrayBuffer()));
  // 투명도로 나온 결과를 흑백 그림으로 바꾼다
  execFileSync("python3", ["-c", "import sys;from PIL import Image;p=sys.argv[1];Image.open(p).convert('RGBA').getchannel('A').save(p)", out]);
  console.log(out);
}
