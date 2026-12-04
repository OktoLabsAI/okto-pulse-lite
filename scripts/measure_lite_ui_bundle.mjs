/** Measure application modules and completed asset bytes from the normal Vite production build. */
import {execFileSync} from 'node:child_process'
import {createHash} from 'node:crypto'
import {existsSync, readFileSync, writeFileSync} from 'node:fs'
import {createRequire} from 'node:module'
import {dirname, isAbsolute, join, relative, resolve, sep} from 'node:path'
import {pathToFileURL} from 'node:url'

const [edition, projectArg, outputArg, embeddedArg] = process.argv.slice(2)
if (!['community', 'lite'].includes(edition) || !projectArg || !outputArg) {
  throw new Error('Usage: node scripts/measure_lite_ui_bundle.mjs <community|lite> PROJECT REPORT [EMBEDDED_FRONTEND]')
}
const reportPath = resolve(outputArg)
const embeddedDirectory = embeddedArg ? resolve(embeddedArg) : null
const project = resolve(projectArg)
const frontend = resolve(project, 'frontend')
const src = resolve(frontend, 'src')
const json = (file) => JSON.parse(readFileSync(file, 'utf-8'))
const git = (...args) => execFileSync('git', ['-C', project, ...args], {encoding: 'utf8'}).trim()
const hash = (content) => createHash('sha256').update(content).digest('hex')
const require = createRequire(join(frontend, 'package.json'))
const installedVite = require.resolve('vite/package.json')
const {build} = await import(pathToFileURL(join(dirname(installedVite), 'dist/node/index.js')).href)
const trackedFiles = new Set(git('ls-files', '--', 'frontend/src').split('\n'))
const frontendStatus = () => git('status', '--porcelain', '--', 'frontend', 'pyproject.toml')
const preBuild = frontendStatus()
if (preBuild) throw new Error(`Uncommitted frontend files in ${edition}: ${preBuild}`)
const identity = git('rev-parse', 'HEAD')
const modules = {}
const assets = {}
const generatedModules = {}
const importers = {}
const rollupModules = new Set()
const chunkRoots = {}
const normalized = (s) => s.split(sep).join('/')
function source(id) {
  if (!id.startsWith(src.replaceAll('\\', '/') + '/') && !id.startsWith(src + sep)) return null
  const local = relative(project, id.split('?')[0])
  if (isAbsolute(local) || local.startsWith('..')) throw new Error(`Invalid module location: ${id}`)
  return normalized(local)
}

process.env.VITE_AUTH_MODE = 'local'
process.env.VITE_BASE_PATH = '/'
process.chdir(frontend)

const result = await build({
  root: frontend, mode: 'production', configFile: join(frontend, 'vite.config.ts'), logLevel: 'warn',
  build: {write: false, emptyOutDir: false, reportCompressedSize: false},
  plugins: [{
    name: 'pulse-inventory-output',
    enforce: 'post',
    apply: 'build',
    generateBundle(_options, bundle) {
      for (const id of this.getModuleIds()) {
        const path = source(id)
        if (path === null) continue
        rollupModules.add(path)
        const metadata = this.getModuleInfo(id)
        const paths = [...(metadata?.importers ?? []), ...(metadata?.dynamicImporters ?? [])].map(source)
        importers[path] = [...new Set([...(importers[path] ?? []), ...paths.filter(Boolean)])].sort()
      }
      for (const [name, output] of Object.entries(bundle)) {
        if (output.type !== 'chunk') continue
        if (output.isEntry || output.isDynamicEntry) chunkRoots[name] = {
          entry: output.isEntry, dynamic: output.isDynamicEntry,
          facade: output.facadeModuleId === null ? null : source(output.facadeModuleId),
        }
        for (const [id, emitted] of Object.entries(output.modules)) {
          const path = source(id)
          if (path === null) continue
          if (!trackedFiles.has(path)) {
            if (edition !== 'lite' || path !== 'frontend/src/components/architecture/mermaid-preview.generated.js') {
              throw new Error('Untracked application module: ' + path)
            }
            generatedModules[path] = hash(readFileSync(join(project, path)))
          }
          const saved = modules[path] ??= []
          saved.push({
            chunk: name, renderedLength: emitted.renderedLength,
            renderedExports: [...emitted.renderedExports].sort(),
          })
        }
      }
    },
  }],
})
const outputs = Array.isArray(result) ? result : [result]
for (const item of outputs.flatMap(({output}) => output)) {
  const bytes = Buffer.from(item.type === 'chunk' ? item.code : item.source)
  assets[item.fileName] = {sha256: hash(bytes), bytes: bytes.length}
}
if (!rollupModules.has('frontend/src/main.tsx') || !modules['frontend/src/main.tsx']) {
  throw new Error('SPA root is absent from the observed production output')
}
if (frontendStatus() !== preBuild || git('rev-parse', 'HEAD') !== identity) {
  throw new Error('Build source changed during the measurement')
}
const preserved = embeddedDirectory ? Object.fromEntries(Object.entries(assets).map(([name, observed]) => {
  const local = join(embeddedDirectory, name)
  const actual = existsSync(local) ? hash(readFileSync(local)) : null
  return [name, {matches: actual === observed.sha256, embedded_sha256: actual}]
})) : null
const ordered = (dict) => Object.fromEntries(Object.entries(dict).sort(([first], [second]) => first.localeCompare(second, 'en')))
const results = {
  edition, commit: identity, entry: 'frontend/src/main.tsx', vite: json(installedVite).version,
  node: process.versions.node, auth_mode: 'local', base: '/', build: 'Vite production build with write=false',
  config_blob: git('rev-parse', 'HEAD:frontend/vite.config.ts'),
  lock_blob: git('rev-parse', 'HEAD:frontend/package-lock.json'),
  pyproject_blob: git('rev-parse', 'HEAD:pyproject.toml'),
  loaded: [...rollupModules].sort(), modules: ordered(modules), chunk_roots: ordered(chunkRoots), importers: ordered(importers),
  assets: ordered(assets), generated_modules: ordered(generatedModules), ...(preserved ? {embedded: ordered(preserved)} : {}),
}
writeFileSync(reportPath, JSON.stringify(results, null, 2) + '\n')
console.log(JSON.stringify({edition, loaded: rollupModules.size, emitted: Object.keys(modules).length,
  withRenderedCode: Object.values(modules).filter(rows => rows.some(row => row.renderedLength > 0)).length,
  emittedAssets: Object.keys(assets).length,
  embeddedMatches: preserved && Object.values(preserved).filter(item => item.matches).length,
  assetsWithoutByteMatch: preserved && Object.values(preserved).filter(item => !item.matches).length,
}))
