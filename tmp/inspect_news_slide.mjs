import { FileBlob, PresentationFile } from 'file:///C:/Program%20Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1207-868-0_26.1207.868.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs';
const deck=await PresentationFile.importPptx(await FileBlob.load('coe1_review.pptx'));
const slide=deck.slides.items.at(-1);
console.log('slide count',deck.slides.items.length);
console.log(JSON.stringify(slide.shapes.items.map(s=>({name:s.name,position:s.position,text:String(s.text??'').slice(0,70)})),null,2));
console.log(deck.help({search:'shape.delete|slide.shapes.deleteAll',maxChars:5000}).ndjson);
