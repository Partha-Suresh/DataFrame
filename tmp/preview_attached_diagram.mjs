import sharp from 'file:///C:/Program%20Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1207-868-0_26.1207.868.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/sharp/dist/index.mjs';
const source='C:/Users/nitin/AppData/Local/Temp/codex-clipboard-018fc49d-554b-40ec-bd9d-0d50bdf9c19c.png';
const metadata=await sharp(source).metadata();
await sharp(source).flatten({background:'#ffffff'}).png().toFile('tmp/attached_diagram_on_white.png');
console.log(JSON.stringify({width:metadata.width,height:metadata.height,channels:metadata.channels,hasAlpha:metadata.hasAlpha}));
