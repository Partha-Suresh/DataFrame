import fs from 'node:fs/promises';
import { FileBlob, PresentationFile } from 'file:///C:/Program%20Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1207-868-0_26.1207.868.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs';

const deck = await PresentationFile.importPptx(await FileBlob.load('tmp/coe1_review_candidate.pptx'));
if (deck.slides.items.length !== 16) throw new Error(`Expected 16 slides, got ${deck.slides.items.length}`);
const original = deck.slides.items[14];
const added = deck.slides.items[15];
const content = (slide) => slide.shapes.items.map((shape) => String(shape.text ?? '')).join('\n');
if (!content(original).includes('System Architecture')) throw new Error('Original closing slide was modified');
const text = content(added);
for (const term of ['News Agent Integration', 'GitHub Actions', 'Codex LLM', 'GNews MCP', 'Tavily MCP', 'TOPSIS', '5% news criterion']) {
  if (!text.includes(term)) throw new Error(`Missing final-slide content: ${term}`);
}
const png = await deck.export({ slide: added, format: 'png', scale: 1 });
await fs.writeFile('tmp/news_slide_reimported.png', new Uint8Array(await png.arrayBuffer()));
console.log('Validated 16 slides; original closing slide intact; news architecture content and reimported render present.');
