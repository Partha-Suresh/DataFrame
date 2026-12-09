import fs from 'node:fs/promises';
import { FileBlob, PresentationFile } from 'file:///C:/Program%20Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1207-868-0_26.1207.868.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs';

const deck = await PresentationFile.importPptx(await FileBlob.load('coe1_review.pptx'));
const originalCount = deck.slides.items.length;
const slide = deck.slides.items.at(-1).duplicate();
const replacements = new Map([
  ['Google Shape;125;p4', 'Application of Engineering Knowledge (contd.): News Agent Integration'],
  ['Stage 0 header', 'Weekly trigger'],
  ['Stage 0 body', 'GitHub Actions\nMonday 03:17 UTC\nManual dispatch'],
  ['Stage 1 header', 'Codex LLM agent'],
  ['Stage 1 body', 'Plans India searches\nCalls MCP tools\nExtracts JSON events'],
  ['Stage 2 header', 'MCP news tools'],
  ['Stage 2 body', 'GNews: headlines\nTavily: source pages\nPolicy + project news'],
  ['Stage 3 header', 'Evidence checks'],
  ['Stage 3 body', 'Map city to state\nValidate dates + URLs\nDeduplicate reports'],
  ['Stage 4 header', 'News momentum'],
  ['Stage 4 body', 'Impact: positive / negative\nStage + confidence weights\nRecent evidence matters more'],
  ['Stage 5 header', 'Ranking output'],
  ['Stage 5 body', 'Separate news TOPSIS\nOriginal rank retained\nChanges + source links'],
  ['Section header', 'Weekly news architecture: evidence updates a separate TOPSIS view'],
  ['Feature box', 'GitHub workflow\nWeekly schedule or manual run'],
  ['Preprocess box', 'Codex LLM\nMCP calls and structured events'],
  ['Model Random Forest (ML)', 'GNews MCP\nLatest articles'],
  ['Model XGBoost (ML)', 'Tavily MCP\nSearch + source text'],
  ['Model LightGBM (ML)', 'State mapping\nCity / town → state'],
  ['Model Deep MLP (DL)', 'Evidence analysis\nImpact + confidence'],
  ['Blend box', 'Ranking processor\n5% news criterion; 95% original'],
  ['Output box', 'Dashboard\nBoth ranks + explanations'],
]);

for (const [name, content] of replacements) {
  const shape = slide.shapes.items.find((item) => item.name === name);
  if (!shape) throw new Error(`Missing shape: ${name}`);
  shape.text = content;
}
if (deck.slides.items.length !== originalCount + 1) throw new Error('Slide duplication failed');
await fs.mkdir('tmp', { recursive: true });
const out = 'tmp/coe1_review_candidate.pptx';
const blob = await PresentationFile.exportPptx(deck);
await blob.save(out);
const png = await deck.export({ slide, format: 'png', scale: 1 });
await fs.writeFile('tmp/news_slide.png', new Uint8Array(await png.arrayBuffer()));
console.log(JSON.stringify({ originalCount, finalCount: deck.slides.items.length, out, image: 'tmp/news_slide.png' }));
