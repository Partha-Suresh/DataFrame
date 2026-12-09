import fs from 'node:fs/promises';
import { FileBlob, PresentationFile } from 'file:///C:/Program%20Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1207-868-0_26.1207.868.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs';
const presentation = await PresentationFile.importPptx(await FileBlob.load('coe1_review.pptx'));
console.log('slides', presentation.slides.items.length);
const last = presentation.slides.items.slice(-3);
for (const [offset, slide] of last.entries()) {
  console.log('SLIDE', presentation.slides.items.length - last.length + offset + 1);
  console.log(slide.shapes.items.map(s => ({name:s.name, text:String(s.text ?? '').slice(0,180),position:s.position})).filter(s=>s.text));
  const png=await presentation.export({slide,format:'png',scale:1});
  await fs.writeFile(`tmp/slide-${presentation.slides.items.length-last.length+offset+1}.png`,new Uint8Array(await png.arrayBuffer()));
}
