import fs from 'node:fs/promises';
import { FileBlob, PresentationFile } from 'file:///C:/Program%20Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1207-868-0_26.1207.868.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs';

const deck = await PresentationFile.importPptx(await FileBlob.load('tmp/coe1_review_eraser_candidate.pptx'));
if (deck.slides.items.length !== 16) throw new Error('Slide count changed');
const last=deck.slides.items[15];
if (!last.shapes.items.some(s=>String(s.text??'').includes('News Agent Architecture'))) throw new Error('Missing slide title');
if (last.shapes.items.some(s=>String(s.text??'').includes('Stage 0'))) throw new Error('Old architecture still present');
const img=await deck.export({slide:last,format:'png',scale:1});
await fs.writeFile('tmp/news_slide_eraser_reopened.png',new Uint8Array(await img.arrayBuffer()));
console.log(JSON.stringify({slides:deck.slides.items.length,images:last.images.items.length,shapes:last.shapes.items.length}));
