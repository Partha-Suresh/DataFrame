import sharp from 'file:///C:/Program%20Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1207-868-0_26.1207.868.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules/sharp/dist/index.mjs';
await sharp('docs/news-agent-architecture.svg', { density: 288 })
  .png()
  .toFile('docs/news-agent-architecture.png');
console.log(await sharp('docs/news-agent-architecture.png').metadata());
