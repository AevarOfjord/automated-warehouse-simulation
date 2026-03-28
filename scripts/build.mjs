import { mkdirSync, rmSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const { build } = await import('esbuild');

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const distDir = path.join(repoRoot, 'dist');
const assetsDir = path.join(distDir, 'assets');

rmSync(distDir, { recursive: true, force: true });
mkdirSync(assetsDir, { recursive: true });

const result = await build({
  absWorkingDir: repoRoot,
  entryPoints: ['src/main.jsx'],
  outdir: assetsDir,
  bundle: true,
  splitting: true,
  format: 'esm',
  platform: 'browser',
  target: ['es2020'],
  minify: true,
  sourcemap: false,
  metafile: true,
  entryNames: '[name]-[hash]',
  chunkNames: '[name]-[hash]',
  assetNames: '[name]-[hash]',
  external: ['react', 'react-dom', 'react-dom/client', 'recharts'],
  loader: {
    '.jsx': 'jsx',
  },
  define: {
    'process.env.NODE_ENV': '"production"',
  },
});

const outputs = Object.entries(result.metafile.outputs);
const jsEntry = outputs.find(([, meta]) => meta.entryPoint === 'src/main.jsx' && meta.exports)?.[0];
const cssEntry = outputs.find(([file]) => file.endsWith('.css'))?.[0];

if (!jsEntry) {
  throw new Error('Could not find bundled JavaScript entry for src/main.jsx');
}

const jsPath = path.relative(distDir, path.join(repoRoot, jsEntry)).replaceAll(path.sep, '/');
const cssPath = cssEntry
  ? path.relative(distDir, path.join(repoRoot, cssEntry)).replaceAll(path.sep, '/')
  : null;

const html = `<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Automated Warehouse</title>
    <script type="importmap">
      {
        "imports": {
          "react": "https://esm.sh/react@18.3.1",
          "react-dom": "https://esm.sh/react-dom@18.3.1",
          "react-dom/client": "https://esm.sh/react-dom@18.3.1/client",
          "recharts": "https://esm.sh/recharts@2.15.4?external=react,react-dom"
        }
      }
    </script>
    ${cssPath ? `<link rel="stylesheet" href="./${cssPath}" />` : ''}
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="./${jsPath}"></script>
  </body>
</html>
`;

writeFileSync(path.join(distDir, 'index.html'), html);
console.log('Frontend build completed.');
