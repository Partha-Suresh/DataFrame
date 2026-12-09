import fs from 'node:fs/promises';
import path from 'node:path';
import { FileBlob, PresentationFile } from 'file:///C:/Program%20Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1207-868-0_26.1207.868.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs';

const deck = await PresentationFile.importPptx(await FileBlob.load('coe1_review.pptx'));
if (deck.slides.items.length !== 16) throw new Error('Expected 16 slides');
const slide = deck.slides.items.at(-1);
for (const shape of [...slide.shapes.items]) {
  if (shape.position.top >= 285) shape.delete();
}
const title = slide.shapes.items.find(shape => shape.name === 'Google Shape;125;p4');
if (!title) throw new Error('Missing final slide title');
title.text = 'Application of Engineering Knowledge (contd.): News Agent Architecture';

const diagramPath = path.resolve('docs/news-agent-architecture.png');
slide.images.add({
  blob: new Uint8Array(await fs.readFile(diagramPath)),
  contentType: 'image/png',
  alt: 'Eraser architecture diagram: weekly GitHub Actions invokes a Codex LLM, which uses GNews and Tavily MCP tools to fetch India data-centre news; evidence checks feed a separate news TOPSIS ranking and dashboard.',
  fit: 'contain',
  position: { left: 550, top: 292, width: 1012, height: 852 },
});

await fs.mkdir('tmp', { recursive: true });
const out = 'tmp/coe1_review_eraser_candidate.pptx';
await (await PresentationFile.exportPptx(deck)).save(out);
const png = await deck.export({ slide, format: 'png', scale: 1 });
await fs.writeFile('tmp/news_slide_eraser.png', new Uint8Array(await png.arrayBuffer()));
console.log(JSON.stringify({ out, slideCount: deck.slides.items.length, remainingShapes: slide.shapes.items.length, image: 'tmp/news_slide_eraser.png' }));
